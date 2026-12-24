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

from pydantic import (
    Field,
    SerializeAsAny,
    field_serializer,
)

from ..engine.findings import OutcomeStatus, SkipReason
from ..scoring import AnnexParameters, GradeBand, Verdict

# Re-exported, not merely imported. This module crossed the ~700-line
# cap, so its base and its coverage-lens models moved out — but every
# consumer spells them `reporting.lint_report.<Name>`, and one of those
# consumers is the compatibility shim at
# `miri_py.features.score.engine.lint_report`. Re-exporting keeps both paths
# resolving, which is the whole point of splitting this way.
from .report_model import ReportModel as ReportModel
from .substance_models import LayoutNode as LayoutNode
from .substance_models import SubstanceDocument as SubstanceDocument
from .substance_models import SubstanceMetrics as SubstanceMetrics
from .substance_models import WheelLayout as WheelLayout

# A section that has no points available is drawn full rather than
# empty: nothing was asked of it, so nothing is missing.
FULL_PERCENT: Final[float] = 100.0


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
    summary: str = ""
    author: str = ""
    license: str = ""
    requires_python: str = ""
    homepage: str = ""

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


class ReportLinter(ReportModel):
    """What produced the report.

    Attributes:
        name: The linter's name.
        version: Its version.
    """

    name: str = ""
    version: str = ""


class ConformanceDetail(ReportModel):
    """The conformance score, in full.

    Attributes:
        score: The capped score. An `int`, matching
            `ConformanceScore.score` — annotating it `float` publishes
            `79.0` where the schema and every prior report said `79`.
        raw_score: Before the MUST-failure cap; an `int` for the same
            reason.
        is_conforming: Whether it conforms.
        band: Gold, Silver, Bronze or none.
        must_failures: The MUST checks that failed.
        excluded: The checks whose condition did not apply.
        forfeited: The checks that could not be evaluated.
        undetermined: The forfeited MUST checks — the subset of
            `forfeited` that leaves conformance unknown.
        earned: Summed weight of the checks that passed.
        effective_denominator: Summed weight of the checks assessed.
    """

    score: int = 0
    raw_score: int = 0
    is_conforming: bool = False
    band: str = ""
    must_failures: list[str] = Field(default_factory=list)
    excluded: list[str] = Field(default_factory=list)
    forfeited: list[str] = Field(default_factory=list)
    undetermined: list[str] = Field(default_factory=list)
    earned: float = 0
    effective_denominator: float = 0

    @field_serializer("earned", "effective_denominator")
    def _integral_as_int(self, value: float) -> float | int:
        """48.0 prints as 48: tier fractions appear only when real.

        Args:
            value: The share-weighted sum.

        Returns:
            An int when integral, else the float.
        """
        return int(value) if float(value).is_integer() else value

    def verdict(self) -> Verdict:
        """What this report concludes about the artifact.

        The same rule the scorer applied, called rather than restated —
        a reader of the published document reaches the same three-state
        answer without re-deriving it from three fields.

        Returns:
            The verdict.
        """
        return Verdict.of(
            failed_musts=len(self.must_failures),
            unassessed_musts=len(self.undetermined),
            is_conforming=self.is_conforming,
        )

    def verdict_count(self) -> int:
        """How many checks the verdict rests on.

        Returns:
            The number of failed MUSTs, or of unassessed ones, whichever
            the verdict rests on; zero when it rests on neither.
        """
        if self.must_failures:
            return len(self.must_failures)
        return len(self.undetermined)


class HealthDetail(ReportModel):
    """The health score, in full.

    Attributes:
        score: The score.
        method: Which scoring method produced it.
        profile: Which profile it ran under.
        violation_count: How many violations it weighed.
        parameters: The method's settings, omitted when it declares none.
            The same `SerializeAsAny[AnnexParameters]` the source
            carries, for the same reason: pydantic serialises by the
            declared type, so plain `AnnexParameters` would drop every
            subclass field and publish an empty object.
    """

    score: float = 0.0
    method: str = ""
    profile: str = ""
    violation_count: int = 0
    # Declared `JsonObject | None` here while `HealthScore`
    # carries the model, and `build_report` passes that model straight
    # across — so any method that declares parameters raised a
    # ValidationError while building the report. Three of the four
    # `--method` values `miri score --help` advertises did exactly
    # that: only `weighted_linear` worked, because it declares none.
    parameters: SerializeAsAny[AnnexParameters] | None = None


class ReportScores(ReportModel):
    """Both scores, flattened as lint-report-v1 wants them.

    The rich breakdowns ride along as `*_detail` extras, which the
    schema explicitly tolerates.

    Attributes:
        conformance: The conformance score, an `int` like the detail.
        earned: The numerator — summed earned weight, fractional when a
            tiered check contributed part of its weight.
        effective_denominator: The weight the score was computed over.
        excluded: How many checks left the ratio as not applicable.
        forfeited: How many left it unassessed.
        undetermined: How many of those forfeits were MUST checks.
        health: The health score, a `float`.
        grade: The conformance band.
        profile: The conformance profile.
        is_conforming: Whether the artifact conforms.
        core_conforming: Whether the core profile conforms.
        conformance_detail: The conformance score in full.
        health_detail: The health score in full.
    """

    conformance: int = 0
    # Required since 0.5.0, and required together: the number alone is
    # not interpretable, because 80 out of 100 and 80 out of 58 are
    # different claims. `excluded` and `forfeited` are the same
    # arithmetic and different claims, so the schema makes carrying both
    # counts a MUST rather than letting a reader see one total.
    effective_denominator: float = 0
    #: The numerator, added at standard 0.7.3. Without it a reader
    #: cannot recompute the percentage: the score is rounded once and
    #: the denominator is integral, so a tiered check's fractional
    #: contribution is invisible. Carrying the rounded score and an
    #: integer denominator and calling that reproducible was the gap.
    earned: float = 0
    excluded: int = 0
    forfeited: int = 0
    undetermined: int = 0
    health: float = 0.0
    #: Coverage lenses beside the score - absent when unmeasured.
    substance: SubstanceMetrics | None = None

    @field_serializer("earned", "effective_denominator")
    def _integral_denominator(self, value: float) -> float | int:
        """Mirror the detail block: integral denominators print bare.

        Args:
            value: The share-weighted denominator.

        Returns:
            An int when integral, else the float.
        """
        return int(value) if float(value).is_integer() else value

    grade: str = ""
    profile: str = ""
    is_conforming: bool = False
    core_conforming: bool = False
    conformance_detail: ConformanceDetail = Field(default_factory=ConformanceDetail)
    health_detail: HealthDetail = Field(default_factory=HealthDetail)

    def is_undetermined(self) -> bool:
        """Whether the verdict is UNDETERMINED.

        A gate compared `grade` with the band's value as a string, which
        holds only while both sides are spelled the same.

        Returns:
            True when unassessed MUST checks decide the verdict.
        """
        return self.grade == GradeBand.UNDETERMINED.value

    def must_failures(self) -> list[str]:
        """The MUST checks that failed, which is what fails a run by default.

        Returns:
            Their ids, in the detail's order.
        """
        return list(self.conformance_detail.must_failures)

    def unassessed_musts(self) -> int:
        """How many MUST checks this run could not assess.

        Returns:
            The count of forfeited MUSTs.
        """
        return len(self.conformance_detail.undetermined)

    def falls_below(self, floor: float) -> bool:
        """Whether the Conformance score is under a floor.

        Args:
            floor: The lowest acceptable score.

        Returns:
            True when the score is strictly lower.
        """
        return self.conformance < floor


class ReportSection(ReportModel):
    """One checklist category's contribution.

    Attributes:
        category: The category name.
        earned: Points earned.
        possible: Points available.
        passed: Checks counted at full weight.
        failed: Checks that failed.
        skipped: Checks that forfeited.
    """

    category: str = ""
    earned: float = 0
    possible: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0

    @property
    def percent(self) -> float:
        """The share of this section's points that were earned.

        A plain property rather than a `computed_field`: the wire
        document is pinned by the schema, and a computed field would
        publish this key into it.

        Returns:
            0-100, and 100 for a section with nothing to earn.
        """
        if self.possible == 0:
            return FULL_PERCENT
        return FULL_PERCENT * self.earned / self.possible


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


class RowDelta(ReportModel):
    """One substance row's movement between two runs.

    Attributes:
        name: The row.
        before: Its score then, -1 when the row carried none.
        after: Its score now, -1 when it carries none.
    """

    name: str = ""
    before: float = -1.0
    after: float = -1.0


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
