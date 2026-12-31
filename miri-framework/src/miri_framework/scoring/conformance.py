"""The Conformance score: does the artifact conform, and how completely?

The checklist's additive model: the sum of the weights of passing checks,
as a percentage of the weight that was assessed. Any failing MUST check
makes the wheel non-conforming with the reported score capped at 74;
conditional checks whose trigger is absent are excluded; checks skipped
for want of a capability forfeit their weight, and a forfeited MUST
leaves the verdict undetermined. Re-exported from `miri_framework.scoring`,
which is the import path callers use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from ..constants import (
    BRONZE_THRESHOLD,
    GOLD_THRESHOLD,
    MAX_CONFORMANCE,
    MUST_FAILURE_SCORE_CAP,
    NO_CONFORMANCE,
    SILVER_THRESHOLD,
)
from ..engine.findings import CheckOutcome
from ..engine.models import CheckDefinition
from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry


class GradeBand(str, Enum):
    """Checklist grade bands for the conformance score."""

    GOLD = "gold"
    SILVER = "silver"
    BRONZE = "bronze"
    NON_CONFORMING = "non-conforming"
    # 0.5.0. A MUST that was FORFEITED — the obligation applied and went
    # unassessed — leaves the artifact neither known to conform nor
    # known to fail. This is NOT non-conformance, and an EXCLUDED MUST
    # never produces it: that obligation did not exist here.
    UNDETERMINED = "undetermined"


class Verdict(Enum):
    """What a run concluded about an artifact, in three states.

    A boolean cannot carry this. `is_conforming` is false both for an
    artifact that FAILED a MUST and for one whose MUSTs nobody assessed,
    and those are opposite claims — the first is a finding, the second
    is its absence. The CLI and the shipped example each spelled the
    three answers out as literals, which is two vocabularies for one
    decision.

    Attributes:
        label: How the verdict is named in output.
        detail: The clause that explains it, when it needs one.
    """

    CONFORMING = ("CONFORMING", "")
    NON_CONFORMING = ("NON-CONFORMING", "MUST failed")
    UNDETERMINED = ("UNDETERMINED", "MUST not assessed")

    def __init__(self, label: str, detail: str) -> None:
        """Attach the verdict's label and explanatory clause.

        Args:
            label: How the verdict is named in output.
            detail: The clause that explains it.
        """
        self.label = label
        self.detail = detail

    @classmethod
    def of(
        cls, *, failed_musts: int, unassessed_musts: int, is_conforming: bool
    ) -> Verdict:
        """The verdict these three facts imply.

        A classmethod rather than a method on either score model,
        because there are two: the internal `ConformanceScore` and the
        published `ConformanceDetail`. One rule, called from both, is
        the only arrangement where they cannot disagree.

        Args:
            failed_musts: How many MUST checks failed.
            unassessed_musts: How many MUST checks were forfeited.
            is_conforming: Whether the score cleared the Bronze
                threshold with nothing outstanding.

        Returns:
            NON_CONFORMING where a MUST failed, which takes precedence:
            an artifact known to fail is not made unknown by a separate
            obligation going unassessed. UNDETERMINED where a MUST went
            unassessed. CONFORMING otherwise.
        """
        if failed_musts:
            return cls.NON_CONFORMING
        if unassessed_musts:
            return cls.UNDETERMINED
        return cls.CONFORMING if is_conforming else cls.NON_CONFORMING

    def describe(self, count: int) -> str:
        """This verdict, with the count of checks behind it.

        Args:
            count: How many checks produced it — failed MUSTs for
                NON_CONFORMING, unassessed ones for UNDETERMINED.

        Returns:
            The label alone when the verdict needs no explanation, and
            otherwise the label with the count and its clause.
        """
        # A count of zero explains nothing. NON_CONFORMING is reached
        # two ways — a failed MUST, or a score below Bronze with none —
        # and the second produced "NON-CONFORMING — 0 MUST failed",
        # which names a cause that is not the cause.
        if not self.detail or not count:
            return self.label
        return f"{self.label} — {count} {self.detail}"


class ConformanceScore(BaseModel):
    """The checklist's additive conformance result.

    Since 0.5.0 the score is a percentage of the weight that was
    *assessed*, not a total out of a fixed 100. Two scores of 75 used to
    mean different things — an artifact with nothing to deprecate
    collected that whole category for free — and comparing them is the
    one thing a score exists to allow.

    Attributes:
        score: Percentage of applicable weight earned, capped at 74 when
            a MUST check failed. Bounded 0-100.
        earned: Summed weight of the checks that passed.
        effective_denominator: Summed weight of the checks that applied
            and could be evaluated. Gated checks are in neither sum.
        is_conforming: False on any MUST failure or score below Bronze.
        band: Gold / Silver / Bronze / non-conforming / undetermined.
        must_failures: IDs of failed MUST checks.
        excluded: IDs whose condition did not apply — a statement of
            SCOPE. Nothing about them is unknown.
        forfeited: IDs the linter could not evaluate for want of a
            capability — a statement of IGNORANCE. The obligation
            applied and went unchecked.
        undetermined: IDs of forfeited MUST checks. A subset of
            `forfeited`: a forfeited SHOULD costs coverage, not
            conformance.
        gold_withheld_by: IDs of the checks that kept a wheel scoring 90
            or more at Silver. Empty for every other wheel.
    """

    model_config = ConfigDict(frozen=True)

    score: int = Field(ge=0, le=MAX_CONFORMANCE)
    earned: float
    effective_denominator: float

    @field_serializer("earned", "effective_denominator")
    def _integral_as_int(self, value: float) -> float | int:
        """48.0 prints as 48 — tier fractions appear only when real.

        Args:
            value: The share-weighted sum.

        Returns:
            int when integral, else the float."""
        return int(value) if float(value).is_integer() else value

    is_conforming: bool
    band: GradeBand
    must_failures: list[str]
    excluded: list[str] = Field(default_factory=list)
    forfeited: list[str] = Field(default_factory=list)
    undetermined: list[str] = Field(default_factory=list)
    gold_withheld_by: list[str] = Field(default_factory=list)

    def verdict(self) -> Verdict:
        """What this score concludes about the artifact.

        Returns:
            NON_CONFORMING where a MUST failed, which takes precedence:
            an artifact known to fail is not made unknown by a separate
            obligation going unassessed. UNDETERMINED where a MUST was
            forfeited. CONFORMING otherwise.
        """
        return Verdict.of(
            failed_musts=len(self.must_failures),
            unassessed_musts=len(self.undetermined),
            is_conforming=self.is_conforming,
        )

    def verdict_count(self) -> int:
        """How many checks produced this verdict.

        Returns:
            The number of failed MUSTs, or of unassessed ones, whichever
            the verdict rests on; zero when it rests on neither.
        """
        if self.must_failures:
            return len(self.must_failures)
        return len(self.undetermined)

    @property
    def raw_score(self) -> int:
        """The uncapped percentage, before any MUST failure caps it.

        Returns:
            Earned over applicable as a percentage, or 0 when nothing
            was applicable.
        """
        if self.effective_denominator == 0:
            return 0
        return round(self.earned * MAX_CONFORMANCE / self.effective_denominator)

    @property
    def capped(self) -> bool:
        """Whether the reported score was capped by a MUST failure.

        Returns:
            True when score differs from the uncapped percentage.
        """
        return self.score != self.raw_score


def _band_for(
    score: int, *, failed_must: bool, undetermined: bool, gold_unmet: bool
) -> GradeBand:
    """Grade band from a conformance score.

    Three states, in precedence order. A failed MUST is non-conformance
    and wins: an artifact KNOWN to fail is not made unknown by a
    separate obligation going unassessed. A forfeited MUST then yields
    `undetermined` — neither known to conform nor known to fail, and
    explicitly not non-conformance. Only then does the score decide.

    Args:
        score: The reported (possibly capped) conformance score.
        failed_must: Whether any MUST check failed.
        undetermined: Whether any MUST check was forfeited.
        gold_unmet: Whether a check Gold requires applied and did not
            pass, which caps the band at Silver.

    Returns:
        The band.
    """
    if failed_must:
        return GradeBand.NON_CONFORMING
    if undetermined:
        return GradeBand.UNDETERMINED
    if score < BRONZE_THRESHOLD:
        return GradeBand.NON_CONFORMING
    if score >= GOLD_THRESHOLD:
        return GradeBand.SILVER if gold_unmet else GradeBand.GOLD
    if score >= SILVER_THRESHOLD:
        return GradeBand.SILVER
    return GradeBand.BRONZE


@dataclass
class _ConformanceTally:
    """The running sums `conformance_score` builds.

    The loop that filled these was four levels deep, branching on a
    definition's `scoring` and an outcome's `status` and `skip_reason`
    in one expression. Each rule is a sentence about one check now.

    Attributes:
        earned: Summed weight of the checks that passed.
        applicable: Summed weight of the checks that were assessed.
        must_failures: MUST checks that failed, gates included.
        excluded: Checks whose condition did not apply.
        forfeited: Checks a missing capability left unassessed.
        undetermined: The MUST subset of `forfeited`.
        gold_requires: The checks the policy makes Gold depend on.
        gold_unmet: Those of them that applied and did not pass.
    """

    earned: float = 0.0
    applicable: float = 0.0
    must_failures: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    forfeited: list[str] = field(default_factory=list)
    undetermined: list[str] = field(default_factory=list)
    gold_requires: frozenset[str] = frozenset()
    gold_unmet: list[str] = field(default_factory=list)

    def record(self, definition: CheckDefinition, outcome: CheckOutcome) -> None:
        """Add one active check's outcome to the tally.

        Args:
            definition: The check, supplying weight, level and scoring.
            outcome: What it reported.
        """
        if outcome.is_failed() and definition.is_must:
            self.must_failures.append(outcome.check_id)
        if outcome.check_id in self.gold_requires and not (
            outcome.is_passed() or outcome.is_excluded()
        ):
            self.gold_unmet.append(outcome.check_id)

        # A gate is a precondition, not a measurement. It is in neither
        # sum: failing one is non-conformance, which `must_failures`
        # already carries, and weighting it too would count one fact
        # twice.
        if definition.gates:
            return

        if outcome.is_excluded():
            self.excluded.append(outcome.check_id)
            return
        if outcome.is_forfeited():
            self.forfeited.append(outcome.check_id)
            if definition.is_must:
                self.undetermined.append(outcome.check_id)
            return

        self.applicable += outcome.assessable_weight(definition.weight)
        self.earned += outcome.earned_weight(definition.weight)

    def score(self) -> int:
        """The percentage to report.

        Returns:
            Earned over applicable weight, capped when a MUST failed.
            Zero when nothing was applicable.
        """
        if not self.applicable:
            return NO_CONFORMANCE
        raw = round(self.earned * MAX_CONFORMANCE / self.applicable)
        return min(raw, MUST_FAILURE_SCORE_CAP) if self.must_failures else raw

    def is_conforming(self) -> bool:
        """Whether the artifact is known to conform.

        Non-conforming two ways per the checklist: any failing MUST
        check, or a score below the Bronze threshold. A forfeited MUST
        was an obligation and went unassessed, so the artifact is not
        KNOWN to conform, and reporting True would report it as met,
        which the checklist forbids. It is equally not known to fail:
        `undetermined` is not non-conformance, and the band carries that
        distinction where a boolean cannot. See `_band_for`.

        Returns:
            True when every MUST passed and the score reaches Bronze.
        """
        if self.must_failures or self.undetermined:
            return False
        return self.score() >= BRONZE_THRESHOLD

    def result(self) -> ConformanceScore:
        """The conformance score these sums come to.

        Returns:
            The score, with weights rounded and ids sorted.
        """
        score = self.score()
        band = _band_for(
            score,
            failed_must=bool(self.must_failures),
            undetermined=bool(self.undetermined),
            gold_unmet=bool(self.gold_unmet),
        )
        withheld = band is GradeBand.SILVER and score >= GOLD_THRESHOLD
        return ConformanceScore(
            score=score,
            earned=round(self.earned, 2),
            effective_denominator=round(self.applicable, 2),
            is_conforming=self.is_conforming(),
            band=band,
            must_failures=sorted(self.must_failures),
            excluded=sorted(self.excluded),
            forfeited=sorted(self.forfeited),
            undetermined=sorted(self.undetermined),
            gold_withheld_by=sorted(self.gold_unmet) if withheld else [],
        )


def conformance_score(
    outcomes: list[CheckOutcome], registry: CheckRegistry
) -> ConformanceScore:
    """Compute the checklist's conformance score over a full set of outcomes.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions supplying weights and levels.

    Returns:
        The additive conformance result with MUST gating applied.
    """
    tally = _ConformanceTally(gold_requires=get_policy().gold_requires)
    for outcome in outcomes:
        definition = registry.get(outcome.check_id)
        if definition.is_active:
            tally.record(definition, outcome)

    return tally.result()
