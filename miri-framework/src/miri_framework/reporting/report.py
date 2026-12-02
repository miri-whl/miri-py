"""Standard-conformant lint report builder (lint-report-v1).

Emits the cross-language report format drafted for the standard: per-check
outcomes with graded violations, both scores with the health score's scoring
declaration (no naked scores), and the provenance that makes the numbers
reproducible (checklist version + pinned checks commit).

Population rules per the count-normalization response: ``population`` appears
only when the outcome carries one (standard-defined ``population_unit``
denominators; never invented), and ``violation_density`` is derived, never an
input to any score.
"""

from __future__ import annotations

from importlib import metadata
from typing import Final

from ..config import current
from ..constants import (
    CHECK_DOCS_BASE_URL,
    CHECK_DOCS_PAGE_SUFFIX,
    CONFORMANCE_PROFILE_FULL,
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
)
from ..engine.findings import CheckOutcome, OutcomeStatus, ScoreDisposition
from ..engine.models import CheckDefinition
from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry
from ..json_types import JsonObject
from ..scoring import score, section_scores
from ..timestamps import utc_stamp
from .lint_report import (
    ConformanceDetail,
    HealthDetail,
    LintReport,
    ReportArtifact,
    ReportChecklist,
    ReportComparison,
    ReportLinter,
    ReportOutcome,
    ReportScores,
    ReportSection,
    ReportViolation,
    RowDelta,
    RunRecord,
    SubstanceMetrics,
    WireStatus,
)
from .triage import failed_ids, first_move

# Violation density is published to four decimal places.
DENSITY_PRECISION: Final[int] = 4

# Per-check earned weight, to the places the committee's own worked
# examples carry. The column therefore sums to `scores.earned` within
# rounding rather than exactly: the score is summed before rounding,
# and a fixture comparing the two wants a tolerance, not equality.
EARNED_PRECISION: Final[int] = 4


def _core_conforming(must_failures: list[str]) -> bool:
    """Whether the artifact meets the Miri Core profile.

    Core is the checklist's named 14-check subset (001-005, 013, 018-023,
    033, 040; the checklist prose says "15-check set" — the enumeration
    wins, discrepancy flagged upstream). Core-conforming applies the same
    resolved MUST semantics as full conformance: a failed MUST in the
    subset breaks the claim; a forfeited (skipped) one does not.

    Args:
        must_failures: IDs of all failing MUST checks (full corpus).

    Returns:
        True when no Core-subset MUST check failed.
    """
    core_profile = get_policy().core_profile
    return not any(check_id in core_profile for check_id in must_failures)


# An INTEGER string, matching the CLI and Discovery envelopes. The
# ecosystem pins `schema_version` as `^[0-9]+$`: a dotted spelling
# invites a consumer to range-compare a field whose only conformant
# read is exact equality.
REPORT_VERSION: Final[str] = "1"
VERSION_UNKNOWN: Final[str] = "unknown"
LINTER_NAME: Final[str] = "miri-py"
TARGET_PYTHON_WHEEL: Final[str] = "python-wheel"


def _linter_version() -> str:
    """The scoring product's version, for report provenance.

    The engine does not know which product wraps it; the configured
    product distribution names the wheel whose version stamps the
    report ("scored by miri-py 0.2.0"), resolved from installed
    metadata the same way `miri_py._version` always did.

    Returns:
        The version, or the standard unknown marker on an uninstalled
        checkout.
    """
    try:
        return metadata.version(current().product_distribution)
    except metadata.PackageNotFoundError:
        return VERSION_UNKNOWN


def docs_url_for(check_id: str) -> str:
    """Deep-explanation page URL for a check, by the docs-site convention.

    Prefer :func:`docs_url_of` wherever a definition is in hand — every
    vendored definition ships its own canonical URL. This constructor is
    the last-resort fallback only.

    The site serves pages under the check's id verbatim
    (``…/checks/<family>/<CHECK-ID>.html``); the earlier lower-cased
    spelling 404s, which is why constructing links is a last resort at
    all.

    Args:
        check_id: A stable committee check id, upper-cased.

    Returns:
        The check's page URL under the MIRI docs site.
    """
    return f"{CHECK_DOCS_BASE_URL}{check_id}{CHECK_DOCS_PAGE_SUFFIX}"


def docs_url_of(definition: CheckDefinition) -> str:
    """The canonical page URL a check definition declares.

    Args:
        definition: The vendored check definition.

    Returns:
        The definition's own ``urls.html`` — the standard's canonical
        location — then its ``urls.definition`` (the YAML on GitHub), and
        only then the constructed convention, for a definition predating
        the urls block.
    """
    urls = definition.urls
    if urls:
        if urls.html:
            return urls.html
        if urls.definition:
            return urls.definition
    return docs_url_for(definition.id)


def _report_outcome(
    outcome: CheckOutcome, definition: CheckDefinition
) -> ReportOutcome:
    """One outcome as the report carries it.

    Optional fields stay None so `exclude_none` omits them, which is
    what the `if` guards around each `entry[...] = ...` did.

    Args:
        outcome: The check outcome.
        definition: The check, supplying the integer weight that turns a
            tier share into the weight it actually contributes.

    Returns:
        The report entry.
    """
    violations = len(outcome.violations) if outcome.violations else None
    density = outcome.violation_density if outcome.population is not None else None
    # What this check actually contributes to the conformance numerator,
    # which is not the same as its earned tier share: the scorer credits
    # a tiered check only when it PASSES, and a gate or a skip is in
    # neither sum. Publishing the contribution rather than the share is
    # what lets a reader add the column up and get `scores.earned`.
    scored = (
        outcome.disposition() is ScoreDisposition.SCORED
        and outcome.status is OutcomeStatus.PASSED
        and not definition.gates
    )
    earned = round(definition.weight * outcome.earned_share, EARNED_PRECISION)

    return ReportOutcome(
        id=outcome.check_id,
        check_id=outcome.check_id,
        status=WireStatus.of(outcome.status),
        skip_reason=outcome.skip_reason,
        blocker=outcome.blocker or None,
        forfeited=True if outcome.disposition() is ScoreDisposition.FORFEITED else None,
        tier_earned=outcome.tier_earned.value if outcome.tier_earned else None,
        tiers_unassessable=[tier.value for tier in outcome.tiers_unassessable] or None,
        evidence=outcome.evidence or None,
        earned=earned if scored else None,
        violations=violations,
        violation_detail=[
            ReportViolation.model_validate(detail)
            for detail in outcome.violation_details()
        ]
        if outcome.violations
        else None,
        population=outcome.population,
        violation_density=round(density, DENSITY_PRECISION)
        if density is not None
        else None,
    )


def _comparison(
    earlier: LintReport | None,
    substance: SubstanceMetrics | None,
    record: RunRecord,
) -> ReportComparison | None:
    """What moved since an earlier report of the same package.

    Args:
        earlier: The prior report, when the caller supplied one.
        substance: This run's coverage lenses.
        record: This run's capabilities.

    Returns:
        The movement, or None when nothing was given to compare
        against. Rows are reported by score change; a row carrying no
        score on either side is not movement and is left out.
    """
    if earlier is None:
        return None
    now = {row.name: row for row in (substance.documents if substance else [])}
    before = {
        row.name: row
        for row in (
            earlier.scores.substance.documents if earlier.scores.substance else []
        )
    }
    rows: list[RowDelta] = []
    for name, row in now.items():
        prior = before.get(name)
        if prior is None or prior.score == row.score:
            continue
        if prior.score is None and row.score is None:
            continue
        rows.append(
            RowDelta(
                name=name,
                before=-1.0 if prior.score is None else prior.score,
                after=-1.0 if row.score is None else row.score,
            )
        )
    owed_now = {name for name, row in now.items() if row.fix}
    owed_before = {name for name, row in before.items() if row.fix}
    return ReportComparison(
        against=earlier.generated_at,
        against_run=earlier.run,
        # Capability drift makes the numbers incomparable: a run with
        # execution assesses checks the other forfeited. Say so rather
        # than presenting a delta that reads as progress.
        comparable=(
            earlier.run.execution == record.execution
            and earlier.run.network == record.network
        ),
        conformance_before=earlier.scores.conformance,
        denominator_before=earlier.scores.effective_denominator,
        rows=sorted(rows, key=lambda item: item.before - item.after),
        cleared=sorted(owed_before - owed_now),
        newly_owed=sorted(owed_now - owed_before),
    )


def build_lint_report(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    artifact_name: str,
    artifact_version: str,
    purl: str | None = None,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str | None = None,
    artifact: ReportArtifact | None = None,
    substance: SubstanceMetrics | None = None,
    run: RunRecord | None = None,
    compare_to: LintReport | None = None,
) -> LintReport:
    """Build the lint-report-v1 document as a model.

    `build_report` returns the same thing as a dict, because that is the
    published API. Everything inside this package that reads a report
    should take the model. Neither is reachable from `examples/`: both
    resolve the policy, which loads the registry from a configured
    product's definitions on disk, so reporting is documented in
    `docs/booting_a_product.md` rather than demonstrated by an example
    the execution contract could not run.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and provenance.
        artifact_name: Name of the linted artifact.
        artifact_version: Version of the linted artifact.
        purl: Package URL of the artifact, when known.
        profile: Health profile to score under.
        method: Declared health method; baseline when None.
        artifact: The wheel's own description, when the caller read it.
            Its name, version and purl are overwritten by the arguments
            above, which stay authoritative.
        substance: The coverage lenses, when measured.
        run: What this run could see — the capabilities two reports
            must share before their numbers may be compared.
        compare_to: An earlier report of the same package. The movement
            between them rides the result so an iterating maintainer
            can read whether the change helped without diffing PDFs.

    Returns:
        The report.
    """
    result = score(outcomes, registry, profile, method or HEALTH_METHOD_WEIGHTED_LINEAR)
    conformance = result.conformance
    record = (run or RunRecord()).model_copy(
        update={"profile": profile, "method": method or HEALTH_METHOD_WEIGHTED_LINEAR}
    )

    report = LintReport(
        # schema_version is the standard's spelling; the
        # schema requires nothing else — no duplicate report_version.
        schema_version=REPORT_VERSION,
        target=TARGET_PYTHON_WHEEL,
        # Top-level mirror per lint-report-v1: non-empty means
        # non-conforming.
        must_failures=list(conformance.must_failures),
        # The caller may hand over the wheel's own description; the
        # name and version arguments stay authoritative either way,
        # since `build_report` is published API and callers pass them.
        artifact=(artifact or ReportArtifact()).model_copy(
            update={
                "name": artifact_name,
                "version": artifact_version,
                "purl": purl,
            }
        ),
        checklist=ReportChecklist(
            standard_version=registry.provenance.standard_version,
            checklist_version=result.checklist_version,
            checks_commit_sha=result.checks_commit_sha,
            content_sha256=registry.provenance.content_sha256,
            docs_base_url=CHECK_DOCS_BASE_URL,
        ),
        linter=ReportLinter(name=LINTER_NAME, version=_linter_version()),
        generated_at=utc_stamp(),
        run=record,
        comparison=_comparison(compare_to, substance, record),
        scores=ReportScores(
            substance=substance,
            conformance=conformance.score,
            earned=conformance.earned,
            effective_denominator=conformance.effective_denominator,
            excluded=len(conformance.excluded),
            forfeited=len(conformance.forfeited),
            undetermined=len(conformance.undetermined),
            health=result.health.score,
            grade=conformance.band.value,
            profile=CONFORMANCE_PROFILE_FULL,
            is_conforming=conformance.is_conforming,
            core_conforming=_core_conforming(conformance.must_failures),
            conformance_detail=ConformanceDetail(
                score=conformance.score,
                raw_score=conformance.raw_score,
                is_conforming=conformance.is_conforming,
                band=conformance.band.value,
                must_failures=list(conformance.must_failures),
                excluded=list(conformance.excluded),
                forfeited=list(conformance.forfeited),
                undetermined=list(conformance.undetermined),
                earned=conformance.earned,
                effective_denominator=conformance.effective_denominator,
            ),
            health_detail=HealthDetail(
                score=result.health.score,
                method=result.health.method,
                profile=result.health.profile,
                violation_count=result.health.violation_count,
                parameters=result.health.parameters,
            ),
        ),
        sections=[
            ReportSection(
                category=section.category,
                earned=section.earned,
                possible=section.possible,
                passed=section.passed,
                failed=section.failed,
                skipped=section.skipped,
            )
            for section in section_scores(outcomes, registry)
        ],
        outcomes=[
            _report_outcome(outcome, registry.get(outcome.check_id))
            for outcome in outcomes
        ],
    )
    # Attached after construction because the triage reads the finished
    # report. Done here rather than in each renderer so every channel —
    # terminal, JSON, PDF, HTML — reads one answer; the PDF computing
    # its own was how the terminal came to have none.
    return report.model_copy(
        update={"first_move": first_move(report, registry, failed_ids(report))}
    )


def build_report(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    artifact_name: str,
    artifact_version: str,
    purl: str | None = None,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str | None = None,
) -> JsonObject:
    """Build a lint-report-v1 document from a full set of check outcomes.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and provenance.
        artifact_name: Name of the linted artifact.
        artifact_version: Version of the linted artifact.
        purl: Package URL of the artifact, when known.
        profile: Health profile to score under.
        method: Declared health method; baseline when None.

    Returns:
        A dict conforming to the lint-report-v1.json draft schema.
    """
    return build_lint_report(
        outcomes, registry, artifact_name, artifact_version, purl, profile, method
    ).as_document()
