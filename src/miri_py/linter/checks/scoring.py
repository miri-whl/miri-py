"""The two-score engine: Conformance and Health.

Two numbers answering two different questions, per the accepted scoring-model
proposal and the maintainers' response:

- **Conformance** ("does it conform, and how completely?"): the checklist's
  additive model, unchanged — sum of the weights of passing checks; any failing
  MUST check makes the wheel non-conforming with the reported score capped at
  74; conditional checks whose trigger is absent score full weight; checks
  skipped for other reasons forfeit their weight (reported).
- **Health** ("how bad is what's wrong?"): baseline weighted-linear deduction
  over graded violations, ``max(0, 100 − Σ(weight(severity) × count))``, with
  standard-assigned severities and a versioned named profile. No naked
  scores: a health score always carries its method and profile.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny

from .constants import (
    BRONZE_THRESHOLD,
    DEFAULT_HEALTH_PROFILE,
    GOLD_THRESHOLD,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_RISK_WEIGHTED,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
    MAX_CONFORMANCE,
    MUST_FAILURE_SCORE_CAP,
    NO_CONFORMANCE,
    SILVER_THRESHOLD,
)
from .findings import CheckOutcome, OutcomeStatus
from .models import Severity
from .registry import CheckRegistry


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
    """

    model_config = ConfigDict(frozen=True)

    score: int = Field(ge=0, le=MAX_CONFORMANCE)
    earned: int
    effective_denominator: int
    is_conforming: bool
    band: GradeBand
    must_failures: list[str]
    excluded: list[str] = Field(default_factory=list)
    forfeited: list[str] = Field(default_factory=list)
    undetermined: list[str] = Field(default_factory=list)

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


# A health score runs from 0 to this.
MAX_HEALTH: Final[float] = 100.0

# The exponents the two annex methods raise numeric severity to.
SQUARE: Final[int] = 2
CUBE: Final[int] = 3

# The most any one severity may contribute under tiered penalty.
DEFAULT_CAPS: Final[dict[Severity, float]] = {
    Severity.LOW: 5.0,
    Severity.MINOR: 10.0,
    Severity.MEDIUM: 25.0,
    Severity.HIGH: 40.0,
    Severity.CRITICAL: 60.0,
}


class AnnexParameters(BaseModel):
    """The formula inputs one annex health method declares.

    Carried as a bare `dict` on the result and written as dict literals
    in the constants module, so the three shapes — which have no field
    in common — were indistinguishable to a reader and to a type
    checker, and every use was a string subscript.

    Nothing is declared here: what an annex method takes is exactly what
    varies between them, so the fields live on the subclasses.
    """

    model_config = ConfigDict(frozen=True)


class ExponentialDecayParameters(AnnexParameters):
    """Inputs to the exponential-decay annex method.

    Attributes:
        sensitivity_factor: How sharply the score decays with weighted
            violations. Larger is steeper.
    """

    sensitivity_factor: float = Field(default=0.05, gt=0.0)


class TieredPenaltyParameters(AnnexParameters):
    """Inputs to the tiered-penalty annex method.

    Attributes:
        escalation_factor: The ratio each further violation of one
            severity costs over the previous.
        caps: The most any single severity may contribute, by severity.
            Keyed by `Severity` rather than by the bare strings the
            literal used; the five names were written out by hand in
            five places (`_SEVERITY_NUMERIC`, three health profiles and
            this map) and agree today.
    """

    escalation_factor: float = Field(default=1.2, ge=1.0)
    caps: dict[Severity, float] = Field(default_factory=lambda: dict(DEFAULT_CAPS))

    def cap_for(self, severity: Severity) -> float:
        """The most this severity may contribute.

        Args:
            severity: The severity being capped.

        Returns:
            Its cap, or 0.0 when the map declares none — a severity with
            no cap contributes nothing rather than an unbounded penalty.
        """
        return self.caps.get(severity, 0.0)


class RiskWeightedParameters(AnnexParameters):
    """Inputs to the risk-weighted annex method.

    Attributes:
        risk_threshold: The risk at which the score is halved.
        frequency_weight: How much repeat violations count.
    """

    risk_threshold: float = Field(default=100.0, gt=0.0)
    frequency_weight: float = Field(default=1.0, ge=0.0)


# What each annex method declares when the caller names no parameters.
# `weighted_linear` is absent on purpose: the baseline takes none, and
# its result publishes `parameters` as null.
DEFAULT_ANNEX: Final[dict[str, AnnexParameters]] = {
    HEALTH_METHOD_EXPONENTIAL_DECAY: ExponentialDecayParameters(),
    HEALTH_METHOD_TIERED_PENALTY: TieredPenaltyParameters(),
    HEALTH_METHOD_RISK_WEIGHTED: RiskWeightedParameters(),
}


class HealthScore(BaseModel):
    """Baseline severity-graded health result, never naked.

    Attributes:
        score: max(0, 100 − Σ(weight(severity) × count)), rounded to 2dp.
        method: The scoring method identifier (weighted_linear baseline).
        profile: The versioned severity-weight profile (e.g. balanced@1).
        violation_count: Total violations across all outcomes.
        parameters: The annex method's formula inputs, so no annex score
            travels without them. None for the baseline, which declares
            none. `SerializeAsAny` because the value is one of the
            subclasses above and pydantic serialises by the declared
            type — as plain `AnnexParameters` every field would be
            dropped, publishing an empty object.
    """

    model_config = ConfigDict(frozen=True)

    score: float
    method: str
    profile: str
    violation_count: int
    parameters: SerializeAsAny[AnnexParameters] | None = None


class TwoScoreResult(BaseModel):
    """Both scores plus the provenance a conforming report must declare.

    Attributes:
        conformance: The checklist's additive result.
        health: The severity-graded result with its scoring declaration.
        checklist_version: Checklist version the wheel was scored against.
        checks_commit_sha: Pinned upstream commit of the consumed checks.
    """

    model_config = ConfigDict(frozen=True)

    conformance: ConformanceScore
    health: HealthScore
    checklist_version: str
    checks_commit_sha: str


class SectionScore(BaseModel):
    """One checklist category's contribution to the conformance score.

    Report data for the "how did each section do?" view: earned versus
    possible conformance points per category, under exactly the same
    counting rules as the conformance score (so section earned values always
    sum to the raw conformance score, and possible values sum to 100).

    Attributes:
        category: The checklist category name (canonical).
        earned: Conformance points earned by this category's checks.
        possible: Sum of the category's active check weights.
        passed: Number of checks counted at full weight.
        failed: Number of failed checks.
        skipped: Number of skipped checks that forfeited their weight.
    """

    model_config = ConfigDict(frozen=True)

    category: str
    earned: int
    possible: int
    passed: int
    failed: int
    skipped: int


@dataclass
class _CategoryTally:
    """One category's running totals while `section_scores` walks.

    Was a five-key `dict[str, int]` built from a literal, incremented by
    string key at four sites, and finally splatted into `SectionScore`
    with `**` — so the dict's keys had to match the model's field names
    exactly, with nothing checking that they did.

    Attributes:
        earned: Conformance points earned.
        possible: Points that were available.
        passed: Checks counted at full weight.
        failed: Checks that failed.
        skipped: Checks that forfeited their weight.
    """

    earned: int = 0
    possible: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0

    def record(self, weight: int, outcome: CheckOutcome) -> None:
        """Add one check's outcome to the tally.

        Args:
            weight: The check's conformance weight.
            outcome: What it reported.
        """
        self.possible += weight

        if outcome.counts_full_weight:
            self.earned += weight
            self.passed += 1
        elif outcome.status is OutcomeStatus.FAILED:
            self.failed += 1
        elif outcome.status is OutcomeStatus.SKIPPED:
            self.skipped += 1

    def scored(self, category: str) -> SectionScore:
        """This tally as the report publishes it.

        Args:
            category: The category the tally is for.

        Returns:
            Its section score.
        """
        return SectionScore(
            category=category,
            earned=self.earned,
            possible=self.possible,
            passed=self.passed,
            failed=self.failed,
            skipped=self.skipped,
        )


def section_scores(
    outcomes: list[CheckOutcome], registry: CheckRegistry
) -> list[SectionScore]:
    """Aggregate conformance points per checklist category.

    Categories appear in checklist order (the order of the active
    definitions). A conditional check whose trigger is absent counts as
    passed at full weight here, mirroring :func:`conformance_score`.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions supplying categories and weights.

    Returns:
        One entry per category, in checklist order.
    """
    by_id = {outcome.check_id: outcome for outcome in outcomes}
    order: list[str] = []
    tallies: dict[str, _CategoryTally] = {}

    for definition in registry.active():
        outcome = by_id.get(definition.id)
        if outcome is None:
            continue
        if definition.category not in tallies:
            order.append(definition.category)
            tallies[definition.category] = _CategoryTally()
        tallies[definition.category].record(definition.weight, outcome)

    return [tallies[category].scored(category) for category in order]


def _band_for(score: int, *, failed_must: bool, undetermined: bool) -> GradeBand:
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
        return GradeBand.GOLD
    if score >= SILVER_THRESHOLD:
        return GradeBand.SILVER
    return GradeBand.BRONZE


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
    earned = 0
    applicable = 0
    must_failures: list[str] = []
    excluded: list[str] = []
    forfeited: list[str] = []
    undetermined: list[str] = []

    for outcome in outcomes:
        definition = registry.get(outcome.check_id)
        if not definition.is_active:
            continue

        # A gate is a precondition, not a measurement. It is in neither
        # sum: failing one is non-conformance, which `must_failures`
        # already carries, and weighting it as well would count the same
        # fact twice.
        if definition.gates:
            if outcome.status is OutcomeStatus.FAILED:
                must_failures.append(outcome.check_id)
            continue

        if outcome.status is OutcomeStatus.SKIPPED and outcome.skip_reason:
            # Exclusion and forfeit are the same arithmetic and different
            # claims: both leave the numerator and the denominator, so
            # neither moves the score. An exclusion says the obligation
            # did not exist here; a forfeit says it existed and went
            # unchecked. Reported separately because 90 of 90 with ten
            # excluded is fully known, and 90 of 90 with ten forfeited
            # has ten points nobody looked at.
            if outcome.skip_reason.forfeits_weight:
                forfeited.append(outcome.check_id)
                if definition.is_must:
                    undetermined.append(outcome.check_id)
            else:
                excluded.append(outcome.check_id)
            continue

        applicable += definition.weight
        if outcome.status is OutcomeStatus.PASSED:
            earned += definition.weight
        elif outcome.status is OutcomeStatus.FAILED and definition.is_must:
            must_failures.append(outcome.check_id)

    raw = round(earned * MAX_CONFORMANCE / applicable) if applicable else NO_CONFORMANCE
    reported = min(raw, MUST_FAILURE_SCORE_CAP) if must_failures else raw
    # Non-conforming two ways per the checklist: any failing MUST check,
    # or a score below the Bronze threshold. A forfeited MUST is neither
    # — see `_band_for`.
    # A forfeited MUST was an obligation and went unassessed, so the
    # artifact is not KNOWN to conform — reporting `is_conforming: true`
    # would report it as met, which the checklist forbids. It is equally
    # not known to fail: `undetermined` is not non-conformance, and the
    # band carries that distinction where a boolean cannot.
    is_conforming = (
        not must_failures and not undetermined and reported >= BRONZE_THRESHOLD
    )
    return ConformanceScore(
        score=reported,
        earned=earned,
        effective_denominator=applicable,
        is_conforming=is_conforming,
        band=_band_for(
            reported,
            failed_must=bool(must_failures),
            undetermined=bool(undetermined),
        ),
        must_failures=sorted(must_failures),
        excluded=sorted(excluded),
        forfeited=sorted(forfeited),
        undetermined=sorted(undetermined),
    )


def _annex(method: str) -> AnnexParameters | None:
    """The parameters an annex health method declares.

    Args:
        method: The health method name.

    Returns:
        Its typed parameters, or None for `weighted_linear`, which
        declares none and publishes null.
    """
    return DEFAULT_ANNEX.get(method)


def _severity_counts(outcomes: list[CheckOutcome]) -> dict[str, int]:
    """Violation counts per severity name across all outcomes.

    Args:
        outcomes: Outcomes whose violations are counted raw.

    Returns:
        Mapping of severity name to count (absent severities omitted).
    """
    counts: dict[str, int] = {}
    for outcome in outcomes:
        for name, count in outcome.severity_counts().items():
            counts[name] = counts.get(name, 0) + count
    return counts


_SEVERITY_NUMERIC: Final[dict[str, int]] = {
    "LOW": 1,
    "MINOR": 2,
    "MEDIUM": 3,
    "HIGH": 4,
    "CRITICAL": 5,
}


def _method_score(
    method: str,
    counts: dict[str, int],
    weights: dict[str, float],
    parameters: AnnexParameters | None,
) -> float:
    """The health value one method computes from graded counts.

    Each branch read its inputs by string subscript out of a bare dict,
    so a misspelled key was a KeyError at scoring time rather than an
    error where the parameters are declared.

    Args:
        method: The health method to apply.
        counts: Violations per severity name.
        weights: The profile's weight per severity name.
        parameters: The method's declared inputs, None for the baseline.

    Returns:
        The score, before rounding.
    """
    if method == HEALTH_METHOD_WEIGHTED_LINEAR:
        penalty = sum(weights[name] * count for name, count in counts.items())
        return max(0.0, MAX_HEALTH - penalty)

    if isinstance(parameters, ExponentialDecayParameters):
        weighted = sum(
            (_SEVERITY_NUMERIC[name] ** SQUARE) * count
            for name, count in counts.items()
        )
        return MAX_HEALTH * math.exp(-parameters.sensitivity_factor * weighted)

    if isinstance(parameters, TieredPenaltyParameters):
        penalty = 0.0
        for name, count in counts.items():
            tier = sum(
                weights[name] * (parameters.escalation_factor**step)
                for step in range(count)
            )
            penalty += min(tier, parameters.cap_for(Severity(name)))
        return max(0.0, MAX_HEALTH - penalty)

    if isinstance(parameters, RiskWeightedParameters):
        risk: float = sum(
            (_SEVERITY_NUMERIC[name] ** CUBE) * count * parameters.frequency_weight
            for name, count in counts.items()
        )
        return MAX_HEALTH / (1.0 + risk / parameters.risk_threshold)

    # `method` is validated against HEALTH_METHODS by the caller, so
    # this is only reachable if a method is added to that set without
    # parameters to match.
    raise ValueError(f"no scoring implemented for health method {method!r}")


def health_score(
    outcomes: list[CheckOutcome],
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str = HEALTH_METHOD_WEIGHTED_LINEAR,
) -> HealthScore:
    """Compute the health score over all violations under a declared method.

    The baseline is weighted_linear (raw counts, never normalized). The three
    annex methods are available only as declared alternatives; their
    implementation-default parameters are echoed into the result so no annex
    score travels without its formula inputs.

    Args:
        outcomes: Outcomes whose violations are graded and counted raw.
        profile: A versioned profile name from HEALTH_PROFILES.
        method: One of HEALTH_METHODS.

    Returns:
        The health result carrying method, profile, and (for annex methods)
        parameters — never naked.

    Raises:
        ValueError: When the profile or method name is unknown.
    """
    try:
        weights = HEALTH_PROFILES[profile]
    except KeyError:
        raise ValueError(
            f"unknown health profile: {profile!r}; "
            f"known profiles: {sorted(HEALTH_PROFILES)}"
        ) from None
    if method not in HEALTH_METHODS:
        raise ValueError(
            f"unknown health method: {method!r}; known methods: {list(HEALTH_METHODS)}"
        )

    counts = _severity_counts(outcomes)
    total = sum(counts.values())
    parameters = _annex(method)

    value = _method_score(method, counts, weights, parameters)

    return HealthScore(
        score=round(value, 2),
        method=method,
        profile=profile,
        violation_count=total,
        parameters=parameters,
    )


def score(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str = HEALTH_METHOD_WEIGHTED_LINEAR,
) -> TwoScoreResult:
    """Compute both scores with the provenance a conforming report declares.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and their provenance.
        profile: The health profile to score under.
        method: The declared health method (baseline by default).

    Returns:
        Both scores plus checklist version and pinned commit.
    """
    return TwoScoreResult(
        conformance=conformance_score(outcomes, registry),
        health=health_score(outcomes, profile, method),
        checklist_version=registry.provenance.checklist_version,
        checks_commit_sha=registry.provenance.commit_sha,
    )
