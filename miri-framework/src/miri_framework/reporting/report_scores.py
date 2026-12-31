"""The score half of a lint-report-v1 document: both scores and the sections.

Split from `lint_report` when the `from_*` constructors below took it past
the ~700-line cap. Each model here is a copy of one the scorer already
built (`ConformanceScore`, `HealthScore`, `TwoScoreResult`,
`SectionScore`), and the copy is written once, as a `from_<source>`
classmethod on the model, rather than field by field at the call that
builds the report.

`lint_report` re-exports every name here, so each existing dotted path,
and the shim at `miri_py.features.score.engine.lint_report`, keeps
resolving.
"""

from __future__ import annotations

from typing import Final

from pydantic import Field, SerializeAsAny, field_serializer

from ..constants import CONFORMANCE_PROFILE_FULL
from ..scoring import (
    AnnexParameters,
    ConformanceScore,
    GradeBand,
    HealthScore,
    TwoScoreResult,
    Verdict,
)
from ..sections import SectionScore
from .report_model import ReportModel
from .substance_models import SubstanceMetrics

# A section that has no points available is drawn full rather than
# empty: nothing was asked of it, so nothing is missing.
FULL_PERCENT: Final[float] = 100.0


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
        gold_withheld_by: The checks that kept a wheel scoring 90 or more
            at Silver.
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
    gold_withheld_by: list[str] = Field(default_factory=list)
    earned: float = 0
    effective_denominator: float = 0

    @classmethod
    def from_conformance(cls, conformance: ConformanceScore) -> ConformanceDetail:
        """The conformance score as the report publishes it.

        Args:
            conformance: The scorer's conformance result.

        Returns:
            The detail block, with the band spelled as its value and each
            id list copied.
        """
        return cls(
            score=conformance.score,
            raw_score=conformance.raw_score,
            is_conforming=conformance.is_conforming,
            band=conformance.band.value,
            must_failures=list(conformance.must_failures),
            excluded=list(conformance.excluded),
            forfeited=list(conformance.forfeited),
            undetermined=list(conformance.undetermined),
            gold_withheld_by=list(conformance.gold_withheld_by),
            earned=conformance.earned,
            effective_denominator=conformance.effective_denominator,
        )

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

    def gold_note(self) -> str:
        """Why a score in the Gold range is graded Silver.

        Returns:
            One clause naming the checks, or an empty string when no
            check withheld Gold.
        """
        if not self.gold_withheld_by:
            return ""
        return f"Silver: Gold also needs {', '.join(self.gold_withheld_by)} to pass"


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

    @classmethod
    def from_health(cls, health: HealthScore) -> HealthDetail:
        """The health score as the report publishes it.

        Args:
            health: The scorer's health result.

        Returns:
            The detail block, carrying the method's parameters model
            unchanged.
        """
        return cls(
            score=health.score,
            method=health.method,
            profile=health.profile,
            violation_count=health.violation_count,
            parameters=health.parameters,
        )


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
        core_conforming: Whether no Core MUST failed.
        core_undetermined: How many Core MUSTs went unassessed. The
            package is Core-conforming in the standard's sense only when
            this is 0 and `core_conforming` is true.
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
    core_undetermined: int = 0
    conformance_detail: ConformanceDetail = Field(default_factory=ConformanceDetail)
    health_detail: HealthDetail = Field(default_factory=HealthDetail)

    @classmethod
    def from_result(
        cls,
        result: TwoScoreResult,
        substance: SubstanceMetrics | None,
        *,
        core_conforming: bool,
        core_undetermined: int = 0,
    ) -> ReportScores:
        """Both scores, flattened, with their full blocks alongside.

        Args:
            result: The scorer's two-score result.
            substance: The coverage lenses, when measured.
            core_conforming: Whether no Core MUST failed. The caller
                decides it, because the Core subset comes from the
                policy and this model only carries the answer.
            core_undetermined: How many Core MUSTs went unassessed,
                counted by the caller for the same reason.

        Returns:
            The scores block, under the full conformance profile.
        """
        conformance = result.conformance
        return cls(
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
            core_conforming=core_conforming,
            core_undetermined=core_undetermined,
            conformance_detail=ConformanceDetail.from_conformance(conformance),
            health_detail=HealthDetail.from_health(result.health),
        )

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

    @classmethod
    def from_section(cls, section: SectionScore) -> ReportSection:
        """One category's score as the report publishes it.

        Args:
            section: The scorer's section result.

        Returns:
            The section entry. `excluded` is not copied: the report's
            section entry has never carried it.
        """
        return cls(
            category=section.category,
            earned=section.earned,
            possible=section.possible,
            passed=section.passed,
            failed=section.failed,
            skipped=section.skipped,
        )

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
