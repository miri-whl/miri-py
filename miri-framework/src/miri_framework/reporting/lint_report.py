"""The lint-report-v1 document, as a model rather than a nested dict.

`build_report` assembled this out of dict literals five levels deep and
returned `dict[str, Any]`, and the two consumers — `score_cmd` and
`pdf_report` — read it back through forty-one `["key"]` and `.get("key")`
chains. Every field it carries already came from a typed model
(`ConformanceScore`, `HealthScore`, `SectionScore`, `CheckOutcome`); the
dict was only the shape they were flattened into.

`build_report` still returns that dict, because it is the published API
and `examples/quickstart.py` — which ships in `usage-patterns.json` —
calls it. `build_lint_report` returns the model, and `to_wire` produces
the same document. The wire form is what the schema pins, so the
optional keys stay optional: `purl`, `skip_reason`, `violations`,
`population` and `parameters` are omitted rather than published as null,
which is what the `if` guards around each of them did.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import Field, field_serializer

from ..constants import CHECK_DOCS_BASE_URL
from ..engine.findings import CheckOutcome, OutcomeStatus, ScoreDisposition, SkipReason
from ..engine.models import CheckDefinition, CheckProvenance
from ..naming import escape_name
from ..scoring import TwoScoreResult

# Re-exported, not merely imported. This module crossed the ~700-line
# cap, so its base, its coverage-lens models and its score models moved
# out — but every
# consumer spells them `reporting.lint_report.<Name>`, and one of those
# consumers is the compatibility shim at
# `miri_py.features.score.engine.lint_report`. Re-exporting keeps both paths
# resolving, which is the whole point of splitting this way.
from .report_model import ReportModel as ReportModel
from .report_scores import FULL_PERCENT as FULL_PERCENT
from .report_scores import ConformanceDetail as ConformanceDetail
from .report_scores import HealthDetail as HealthDetail
from .report_scores import ReportScores as ReportScores
from .report_scores import ReportSection as ReportSection
from .substance_models import LayoutNode as LayoutNode
from .substance_models import RowDelta as RowDelta
from .substance_models import SubstanceDocument as SubstanceDocument
from .substance_models import SubstanceMetrics as SubstanceMetrics
from .substance_models import WheelLayout as WheelLayout

# Violation density is published to four decimal places.
DENSITY_PRECISION: Final[int] = 4

# Per-check earned weight, to the places the committee's own worked
# examples carry. The column therefore sums to `scores.earned` within
# rounding rather than exactly: the score is summed before rounding,
# and a fixture comparing the two wants a tolerance, not equality.
EARNED_PRECISION: Final[int] = 4


class WireStatus(StrEnum):
    """What lint-report-v1 calls each outcome status.

    Three values, held in `report._STATUS_WIRE` as a bare `dict` keyed
    by the internal spelling, and compared against as string literals in
    `pdf_report`.
    """

    PASS = "pass"  # noqa: S105 — a wire status, not a credential
    FAIL = "fail"
    SKIPPED = "skipped"

    @classmethod
    def of(cls, status: OutcomeStatus) -> WireStatus:
        """The wire spelling of an internal outcome status.

        `report._STATUS_WIRE` held this as a dict keyed by the internal
        string, so a fourth `OutcomeStatus` would have raised `KeyError`
        at report time. A case per member makes it fail to type-check
        here instead: mypy reports the missing return.

        Args:
            status: The outcome's status.

        Returns:
            What lint-report-v1 calls it.
        """
        match status:
            case OutcomeStatus.PASSED:
                return cls.PASS
            case OutcomeStatus.FAILED:
                return cls.FAIL
            case OutcomeStatus.SKIPPED:
                return cls.SKIPPED


class ReportArtifact(ReportModel):
    """What was linted.

    The report named the artifact and said nothing about it, so a reader
    meeting the package for the first time had forty check results and
    no idea what they were about. Every field below is the wheel's own
    METADATA, quoted rather than derived — a report about a package
    should be able to say what the package claims to be.

    Attributes:
        name: The distribution name.
        import_name: The main import package the wheel ships — what
            example code must spell, since distribution names carry
            hyphens Python identifiers cannot.
        version: Its version.
        purl: Its package URL, omitted when not known.
        sha256: Lowercase hex SHA-256 of the exact bytes scored, as
            lint-report-v1 names it (0.10.0). A version string does not
            identify a file; this does. Omitted when the report was
            built without the wheel in hand.
        filename: The wheel's file name as distributed, beside the
            digest rather than instead of it: the name is what a person
            recognizes, the digest is what pins the bytes.
        summary: The one-line `Summary` header.
        author: The `Author` header.
        license: `License-Expression` (core metadata 2.4) or `License`.
        requires_python: The `Requires-Python` specifier.
        homepage: `Home-page`, or the first recognised `Project-URL`.
    """

    name: str = ""
    import_name: str = ""
    version: str = ""
    purl: str | None = None
    sha256: str | None = None
    filename: str | None = None
    summary: str = ""
    author: str = ""
    license: str = ""
    requires_python: str = ""
    homepage: str = ""

    def trimmed(self) -> ReportArtifact:
        """The same artifact, its identity without stray whitespace.

        Returns:
            A copy whose names, version and purl can go into other text.
        """
        return self.model_copy(
            update={
                "name": self.name.strip(),
                "import_name": self.import_name.strip(),
                "version": self.version.strip(),
                "purl": (self.purl or "").strip() or None,
            }
        )

    def module_name(self) -> str:
        """The name example code must import.

        A hyphenated distribution name is not a Python identifier.
        Substituting one into `except example_sdk.Error:` shipped a
        SyntaxError as our own prescribed fix.

        Returns:
            The import package, or the distribution name spelled as one
            when the wheel's import package isn't known.
        """
        return self.import_name or escape_name(self.name).lower()

    def pure_wheel(self) -> str:
        """The filename of this release as a pure Python wheel.

        Returns:
            The filename, in the spelling an installer accepts.
        """
        return f"{escape_name(self.name)}-{self.version}-py3-none-any.whl"

    def file_stem(self) -> str:
        """The name a report about this artifact is saved under.

        Returns:
            The distribution name and version, without a suffix.
        """
        return f"{self.name}-{self.version}"

    def has_description(self) -> bool:
        """Whether the wheel declares anything worth showing.

        Returns:
            True when any descriptive field is populated. A wheel that
            declares none gets no block rather than an empty one.
        """
        return bool(
            self.summary
            or self.author
            or self.license
            or self.requires_python
            or self.homepage
        )


class ReportChecklist(ReportModel):
    """Which checklist the run was scored against.

    Attributes:
        standard_version: The MIRI Standard release these checks come
            from. Distinct from `checklist_version`: the standard is at
            0.4.0 while the Python checklist inside it stamps
            0.2-draft, and only the second was published — so a report
            named a version without saying which one it was.
        checklist_version: The checklist's version.
        checks_commit_sha: The upstream commit the definitions came from.
        content_sha256: The hash of those definitions.
        docs_base_url: Where each check is documented.
    """

    standard_version: str = ""
    checklist_version: str = ""
    checks_commit_sha: str = ""
    content_sha256: str = ""
    docs_base_url: str = ""

    @classmethod
    def from_provenance(
        cls, provenance: CheckProvenance, result: TwoScoreResult
    ) -> ReportChecklist:
        """The checklist a run was scored against, from both its sources.

        Args:
            provenance: The vendored definitions' provenance, which names
                the standard release and hashes the definitions.
            result: The scorer's result, which stamps the checklist
                version and the commit it scored against.

        Returns:
            The checklist block, pointing at the standard's check pages.
        """
        return cls(
            standard_version=provenance.standard_version,
            checklist_version=result.checklist_version,
            checks_commit_sha=result.checks_commit_sha,
            content_sha256=provenance.content_sha256,
            docs_base_url=CHECK_DOCS_BASE_URL,
        )


class ReportLinter(ReportModel):
    """What produced the report, and how it judged.

    lint-report-v1 keeps `linter` open, and names neither of the last
    two fields yet. They sit here, under the names the draft proposal
    gives them, until the standard settles on its own.

    Attributes:
        name: The linter's name.
        version: Its version.
        uses_model: Whether a model's output decided any outcome. The
            builder declares False, because a judge that calls no model
            should say so rather than leave a reader to guess. None
            only on a report read back from before the field existed,
            where nobody said.
        elapsed_ms: Wall-clock milliseconds from the moment the judge
            began work on the wheel, after any confirmation, to the
            moment the report's content was final. Informative only: it
            differs between machines and between runs, so nothing that
            compares two reports should read it. Omitted when the
            caller did not time the run.
    """

    name: str = ""
    version: str = ""
    uses_model: bool | None = None
    elapsed_ms: int | None = None


class ReportViolation(ReportModel):
    """One violation, as the report publishes it.

    `Violation.detail()` produces exactly this — `location` an absent
    key rather than null when unknown, and `check_id` deliberately
    omitted because the outcome that nests it already carries one.

    Attributes:
        severity: How bad it is.
        message: What it says.
        location: Where, when known.
    """

    severity: str = ""
    message: str = ""
    location: str | None = None


class ReportOutcome(ReportModel):
    """One check's outcome, as the report publishes it.

    The schema's spellings are `id`, `status` in {pass, fail, skipped},
    and `violations` as an integer count; the rich violation objects
    ride along as `violation_detail`. `check_id` is a compat extra for
    early consumers.

    Attributes:
        id: The check's id.
        check_id: The same, under the older name.
        status: pass, fail or skipped. The readers compared this
            against bare strings, one of which (`"fail"`) sat two
            lines from a `WireStatus.FAIL` comparison doing the
            same job. Required, and deliberately: every default
            available is a lie about a check that did not report
            one, and `pass` is the dangerous lie.
        skip_reason: Why it did not run, omitted when it did.
        violations: How many, omitted when none.
        violation_detail: The violations themselves, omitted when
            none. Typed, because `pdf_report` reads `.message` off
            each one for the detail column.
        population: What the check measured against, when it measured.
        violation_density: Violations per unit of population.
    """

    id: str = ""
    check_id: str = ""
    status: WireStatus
    skip_reason: SkipReason | None = None
    #: Required by the schema with `skip_reason: not_implemented`: what
    #: the LINTER lacks for this check, so an uncovered check reads as a
    #: work item rather than a fog. Absent for every other outcome,
    #: which are all statements about the artifact.
    blocker: str | None = None
    #: Whether this outcome's weight left BOTH sides of the ratio. The
    #: schema requires it only alongside `not_implemented`, but it is
    #: true of every capability forfeit too, and a reader should not have
    #: to know the skip-reason taxonomy to see that weight was lost —
    #: `condition_not_applicable` is the one skip that keeps its weight.
    #: Omitted rather than published as false where nothing was lost.
    forfeited: bool | None = None
    #: check-v3: how far up the tier ladder the artifact got; absent
    #: for non-tiered checks.
    tier_earned: str | None = None
    #: 0.7.3: tiers this run could not judge, and so dropped from the
    #: ladder before renormalizing. Present whenever one dropped, and
    #: required then: without it `tier_earned` T1 at full weight is
    #: indistinguishable from T1 on a ladder that stopped at T1.
    tiers_unassessable: list[str] | None = None
    #: 0.7.3: the weight this check contributes to `scores.earned`, in
    #: weight units rather than as a share — so the column sums to the
    #: numerator. Absent where the check is in neither sum (a gate, a
    #: skip) or earned nothing, which is also how a fixture tells a
    #: partial-weight tier from a full one without knowing our shares.
    earned: float | None = None
    #: 0.8.3: what a PASS established, where the bare verdict does not
    #: say enough to act on. MIRI-PY-015 reported the same `pass`/`T1`
    #: whether 3 of 74 examples ran or all 74 did, and this is the
    #: channel a producer's gate script reads (miri-py #50). Absent
    #: unless the check had something to add.
    evidence: str | None = None

    @field_serializer("earned")
    def _integral_earned(self, value: float | None) -> float | int | None:
        """Print a whole earned weight bare, as `scores.earned` does.

        A tiered check that earned all of its weight should read `5`
        beside a run total of `58`, not `5.0` beside `58` — the column is
        meant to be added up by eye.

        Args:
            value: The earned weight, absent where the check is in
                neither sum.

        Returns:
            An int when integral, else the float, else None.
        """
        if value is None:
            return None
        return int(value) if float(value).is_integer() else value

    violations: int | None = None
    violation_detail: list[ReportViolation] | None = None
    population: int | None = None
    violation_density: float | None = None

    @classmethod
    def from_outcome(
        cls, outcome: CheckOutcome, definition: CheckDefinition
    ) -> ReportOutcome:
        """One outcome as the report carries it.

        Optional fields stay None so `exclude_none` omits them, which is
        what the `if` guards around each `entry[...] = ...` did.

        Args:
            outcome: The check outcome.
            definition: The check, supplying the integer weight that turns
                a tier share into the weight it actually contributes.

        Returns:
            The report entry.
        """
        violations = len(outcome.violations) if outcome.violations else None
        density = outcome.violation_density if outcome.population is not None else None
        # What this check actually contributes to the conformance
        # numerator, which is not the same as its earned tier share: the
        # scorer credits a tiered check only when it PASSES, and a gate or
        # a skip is in neither sum. Publishing the contribution rather
        # than the share is what lets a reader add the column up and get
        # `scores.earned`.
        scored = (
            outcome.disposition() is ScoreDisposition.SCORED
            and outcome.is_passed()
            and not definition.gates
        )
        earned = round(definition.weight * outcome.earned_share, EARNED_PRECISION)
        forfeited = outcome.disposition() is ScoreDisposition.FORFEITED
        return cls(
            id=outcome.check_id,
            check_id=outcome.check_id,
            status=WireStatus.of(outcome.status),
            skip_reason=outcome.skip_reason,
            blocker=outcome.blocker or None,
            forfeited=True if forfeited else None,
            tier_earned=outcome.tier_earned.value if outcome.tier_earned else None,
            tiers_unassessable=[tier.value for tier in outcome.tiers_unassessable]
            or None,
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

    def is_failed(self) -> bool:
        """Whether the check found violations.

        Returns:
            True for a failure.
        """
        return self.status is WireStatus.FAIL

    def is_skipped(self) -> bool:
        """Whether the check did not run; `skip_reason` says why.

        Returns:
            True for a skip.
        """
        return self.status is WireStatus.SKIPPED


class RunRecord(ReportModel):
    """What this particular run was able to see.

    Two reports of the same wheel can differ enormously and look
    identical in provenance: one run with execution enabled assesses
    checks the other forfeits, and the scores are not comparable. A
    delta between reports is only honest when both sides declare their
    capabilities, so this rides every report and every comparison.

    Attributes:
        execution: Examples and probes were actually run.
        network: Checks needing the network were assessed.
        previous_releases: How many prior wheels the freshness checks
            had to compare against.
        profile: The health-scoring profile.
        method: The health-scoring method.
    """

    execution: bool = False
    network: bool = False
    previous_releases: int = 0
    profile: str = ""
    method: str = ""

    def comparable_with(self, other: RunRecord) -> bool:
        """Whether two runs could assess the same checks.

        Args:
            other: The other run.

        Returns:
            True when both ran, or neither ran, with execution and with
            the network.
        """
        return self.execution == other.execution and self.network == other.network

    def describe(self) -> str:
        """The capability line a reader needs to compare two reports.

        Returns:
            A one-line summary naming what was enabled.
        """
        enabled = [
            name
            for name, on in (
                ("--execute", self.execution),
                ("--network", self.network),
            )
            if on
        ]
        if self.previous_releases:
            enabled.append(f"--previous-release x{self.previous_releases}")
        return ", ".join(enabled) if enabled else "offline defaults, nothing executed"


class ReportComparison(ReportModel):
    """What moved since a previous report of the same package.

    A report with no memory cannot answer the only question an
    iterating maintainer has: did the change help? This carries the
    answer, and the capability lines of both runs so the reader can see
    whether the two are comparable at all.

    Attributes:
        against: When the earlier report was generated.
        against_run: What that run could see.
        comparable: Whether both runs had the same capabilities.
        conformance_before: Earlier conformance percentage.
        denominator_before: Earlier assessed weight.
        rows: Substance rows whose score moved.
        cleared: Rows that no longer owe a fix.
        newly_owed: Rows that did not owe one before.
    """

    against: str = ""
    against_run: RunRecord = Field(default_factory=RunRecord)
    comparable: bool = True
    conformance_before: int = 0
    denominator_before: float = 0.0
    rows: list[RowDelta] = Field(default_factory=list)
    cleared: list[str] = Field(default_factory=list)
    newly_owed: list[str] = Field(default_factory=list)

    def moved_anything(self) -> bool:
        """Whether any row moved, was cleared or became owed.

        Returns:
            True when there is a movement to list.
        """
        return bool(self.rows or self.cleared or self.newly_owed)

    @classmethod
    def from_earlier(
        cls,
        earlier: LintReport,
        substance: SubstanceMetrics | None,
        record: RunRecord,
    ) -> ReportComparison:
        """What moved between an earlier report and this run.

        Args:
            earlier: The prior report of the same package.
            substance: This run's coverage lenses.
            record: This run's capabilities.

        Returns:
            The movement. Rows are reported by score change; a row
            carrying no score on either side is not movement and is left
            out.
        """
        now = {row.name: row for row in (substance.documents if substance else [])}
        before = {
            row.name: row
            for row in (
                earlier.scores.substance.documents if earlier.scores.substance else []
            )
        }
        rows = [
            RowDelta.between(before[name], row)
            for name, row in now.items()
            if name in before and before[name].score != row.score
        ]
        owed_now = {name for name, row in now.items() if row.owes_a_fix()}
        owed_before = {name for name, row in before.items() if row.owes_a_fix()}
        return cls(
            against=earlier.generated_at,
            against_run=earlier.run,
            # Capability drift makes the numbers incomparable: a run with
            # execution assesses checks the other forfeited. Say so rather
            # than presenting a delta that reads as progress.
            comparable=earlier.run.comparable_with(record),
            conformance_before=earlier.scores.conformance,
            denominator_before=earlier.scores.effective_denominator,
            rows=sorted(rows, key=RowDelta.gain, reverse=True),
            cleared=sorted(owed_before - owed_now),
            newly_owed=sorted(owed_now - owed_before),
        )


class FirstMoveGroup(ReportModel):
    """One root cause, what it clears, and how to clear it.

    The fix copy rides the group so the terminal, the JSON and the PDF
    read the same answer. It used to be looked up and localized per
    renderer, which is why only the renderer that did it — the PDF —
    had any.

    Attributes:
        root: The check to fix first.
        name: Its name.
        clears: The cascade children that re-evaluate once it passes.
        suggested_fix: The one-line fix, localized to this artifact.
        steps: The concrete remediation steps, localized. Every step,
            because they are alternatives for different situations:
            MIRI-PY-020's first step declares the public PyPI index and
            its second is the private case, so publishing one would
            assert a channel that is not this artifact's.
    """

    root: str = ""
    name: str = ""
    clears: list[str] = Field(default_factory=list)
    suggested_fix: str = ""
    steps: list[str] = Field(default_factory=list)


class FirstMove(ReportModel):
    """The root-cause triage banner.

    Attributes:
        total: How many MUST checks failed.
        groups: The root causes, most-clearing first.
        command: The one command that regenerates the missing metadata
            artifacts, or empty when no root is one of them.
        layout_note: The step BEFORE the command when teaching content
            ships somewhere pip installs detached — generating metadata
            only helps once the content is where agents can read it.
    """

    total: int = 0
    groups: list[FirstMoveGroup] = Field(default_factory=list)
    command: str = ""
    layout_note: str = ""


class LintReport(ReportModel):
    """A lint-report-v1 document.

    Attributes:
        schema_version: The standard's spelling for the machine envelope.
        target: What kind of artifact was linted.
        must_failures: Top-level mirror; non-empty means non-conforming.
        artifact: What was linted.
        checklist: Which checklist it was scored against.
        linter: What produced the report.
        generated_at: When.
        scores: Both scores.
        sections: Per-category contributions.
        outcomes: One entry per active check.
        run: What this run was able to see.
        comparison: Movement since an earlier report, when one was given.
        warnings: Conditions worth acting on that are not findings about
            the artifact.
    """

    schema_version: str = ""
    target: str = ""
    must_failures: list[str] = Field(default_factory=list)
    artifact: ReportArtifact = Field(default_factory=ReportArtifact)
    checklist: ReportChecklist = Field(default_factory=ReportChecklist)
    linter: ReportLinter = Field(default_factory=ReportLinter)
    generated_at: str = ""
    scores: ReportScores = Field(default_factory=ReportScores)
    sections: list[ReportSection] = Field(default_factory=list)
    outcomes: list[ReportOutcome] = Field(default_factory=list)
    run: RunRecord = Field(default_factory=RunRecord)
    #: 0.8.4: run conditions that are not check findings — a
    #: `--previous-release` that is not older than the target, for one.
    #: These went to stderr only, and a gate script reading the report
    #: behaved as though there were none (miri-py #51, third round).
    #: Absent rather than empty when there is nothing to say.
    warnings: list[str] | None = None
    comparison: ReportComparison | None = None
    #: 0.11.2: the root-cause triage, which reached the PDF only.
    #: Same reason `warnings` was added one release earlier: the
    #: remedy existed and a machine reading the report behaved as
    #: though there were none. Absent rather than empty when the
    #: artifact has no MUST failures.
    first_move: FirstMove | None = None

    def timed(self, elapsed_ms: int) -> LintReport:
        """This report, stamped with how long the run that built it took.

        The builder cannot time the run: the caller decides where the
        run begins (after any confirmation) and attaches conditions of
        its own after the builder returns, so the caller stops the clock.

        Args:
            elapsed_ms: The run's wall-clock milliseconds.

        Returns:
            A copy whose `linter.elapsed_ms` carries the time.
        """
        linter = self.linter.model_copy(update={"elapsed_ms": elapsed_ms})
        return self.model_copy(update={"linter": linter})
