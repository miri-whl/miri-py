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
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
)
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry
from ..json_types import JsonObject
from ..scoring import score, section_scores
from ..timestamps import utc_stamp

# The two precisions moved beside `ReportOutcome.from_outcome`, which
# rounds with them; re-exported because `reporting.report` is where
# callers have always spelled them.
from .lint_report import DENSITY_PRECISION as DENSITY_PRECISION
from .lint_report import EARNED_PRECISION as EARNED_PRECISION
from .lint_report import (
    LintReport,
    ReportArtifact,
    ReportChecklist,
    ReportComparison,
    ReportLinter,
    ReportOutcome,
    ReportScores,
    ReportSection,
    RunRecord,
    SubstanceMetrics,
)
from .triage import failed_ids, first_move


def _core_conforming(must_failures: list[str]) -> bool:
    """Whether the artifact meets the Miri Core profile.

    Core is the checklist's named 14-check subset (001-005, 013, 018-023,
    033, 040; the checklist prose says "15-check set" — the enumeration
    wins, discrepancy flagged upstream). Core-conforming applies the same
    resolved MUST semantics as full conformance: a failed MUST in the
    subset breaks the claim; a forfeited (skipped) one does not, and
    `_core_undetermined` counts those.

    Args:
        must_failures: IDs of all failing MUST checks (full corpus).

    Returns:
        True when no Core-subset MUST check failed.
    """
    policy = get_policy()
    return not any(policy.is_core(check_id) for check_id in must_failures)


def _core_undetermined(unassessed_musts: list[str]) -> int:
    """How many Core MUSTs this run left unassessed.

    The standard calls a package Core-conforming when it PASSES every
    MUST in the subset, so `core_conforming` is that claim only when this
    is zero.

    Args:
        unassessed_musts: IDs of all forfeited MUST checks (full corpus).

    Returns:
        How many of them are in the Core subset.
    """
    policy = get_policy()
    return sum(policy.is_core(check_id) for check_id in unassessed_musts)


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


def build_lint_report(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    artifact_name: str | None = None,
    artifact_version: str | None = None,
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
        artifact_name: Name of the linted artifact; the artifact's own
            when None.
        artifact_version: Version of the linted artifact; the
            artifact's own when None.
        purl: Package URL of the artifact; the artifact's own when None.
        profile: Health profile to score under.
        method: Declared health method; baseline when None.
        artifact: The wheel's own description, when the caller read it.
            A caller holding one passes it alone. A name, version or purl
            given above overrides the artifact's own, so a caller that
            has only the identity, such as `build_report`, still names
            the artifact.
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
    identity = {
        field: value
        for field, value in (
            ("name", artifact_name),
            ("version", artifact_version),
            ("purl", purl),
        )
        if value is not None
    }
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
        # The caller may hand over the wheel's own description; an
        # identity argument, where given, overrides it, since
        # `build_report` is published API and its callers pass them.
        artifact=(artifact or ReportArtifact()).model_copy(update=identity),
        checklist=ReportChecklist.from_provenance(registry.provenance, result),
        # Declared rather than omitted: an absent `uses_model` cannot be
        # told apart from a judge that never considered the question.
        # Nothing this engine runs calls a model, and
        # `tests/unit/test_no_model_sdk.py` fails the build if one is
        # imported.
        linter=ReportLinter(
            name=LINTER_NAME, version=_linter_version(), uses_model=False
        ),
        generated_at=utc_stamp(),
        run=record,
        comparison=None
        if compare_to is None
        else ReportComparison.from_earlier(compare_to, substance, record),
        scores=ReportScores.from_result(
            result,
            substance,
            core_conforming=_core_conforming(conformance.must_failures),
            core_undetermined=_core_undetermined(conformance.undetermined),
        ),
        sections=[
            ReportSection.from_section(section)
            for section in section_scores(outcomes, registry)
        ],
        outcomes=[
            ReportOutcome.from_outcome(outcome, registry.get(outcome.check_id))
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
