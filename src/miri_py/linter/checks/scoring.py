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
  committee-assigned severities and a versioned named profile. No naked
  scores: a health score always carries its method and profile.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict

from .constants import (
    BRONZE_THRESHOLD,
    DEFAULT_HEALTH_PROFILE,
    GOLD_THRESHOLD,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_PROFILES,
    MUST_FAILURE_SCORE_CAP,
    SILVER_THRESHOLD,
)
from .findings import CheckOutcome, OutcomeStatus
from .registry import CheckRegistry


class GradeBand(str, Enum):
    """Checklist grade bands for the conformance score."""

    GOLD = "gold"
    SILVER = "silver"
    BRONZE = "bronze"
    NON_CONFORMING = "non-conforming"


class ConformanceScore(BaseModel):
    """The checklist's additive conformance result.

    Attributes:
        score: Reported score, capped at 74 when a MUST check failed.
        raw_score: Uncapped sum of counted weights.
        is_conforming: False on any MUST failure or score below Bronze.
        band: Gold / Silver / Bronze / non-conforming.
        must_failures: IDs of failed MUST checks.
        forfeited: IDs of skipped checks whose weight was forfeited.
    """

    model_config = ConfigDict(frozen=True)

    score: int
    raw_score: int
    is_conforming: bool
    band: GradeBand
    must_failures: list[str]
    forfeited: list[str]

    @property
    def capped(self) -> bool:
        """Whether the reported score was capped by a MUST failure.

        Returns:
            True when score differs from raw_score.
        """
        return self.score != self.raw_score


class HealthScore(BaseModel):
    """Baseline severity-graded health result, never naked.

    Attributes:
        score: max(0, 100 − Σ(weight(severity) × count)), rounded to 2dp.
        method: The scoring method identifier (weighted_linear baseline).
        profile: The versioned severity-weight profile (e.g. balanced@1).
        violation_count: Total violations across all outcomes.
    """

    model_config = ConfigDict(frozen=True)

    score: float
    method: str
    profile: str
    violation_count: int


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


def _band_for(score: int, is_conforming: bool) -> GradeBand:
    """Grade band from a conformance score.

    Args:
        score: The reported (possibly capped) conformance score.
        is_conforming: Whether the wheel conforms at all.

    Returns:
        The band; non-conforming whenever is_conforming is False.
    """
    if not is_conforming or score < BRONZE_THRESHOLD:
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
    raw = 0
    must_failures: list[str] = []
    forfeited: list[str] = []
    for outcome in outcomes:
        definition = registry.get(outcome.check_id)
        if not definition.is_active:
            continue
        if outcome.counts_full_weight:
            raw += definition.weight
        elif outcome.status is OutcomeStatus.SKIPPED:
            forfeited.append(outcome.check_id)
        if outcome.status is OutcomeStatus.FAILED and definition.is_must:
            must_failures.append(outcome.check_id)

    reported = min(raw, MUST_FAILURE_SCORE_CAP) if must_failures else raw
    # Non-conforming two ways per the checklist: any failing MUST check, or a
    # score below the Bronze threshold.
    is_conforming = not must_failures and reported >= BRONZE_THRESHOLD
    return ConformanceScore(
        score=reported,
        raw_score=raw,
        is_conforming=is_conforming,
        band=_band_for(reported, is_conforming),
        must_failures=sorted(must_failures),
        forfeited=sorted(forfeited),
    )


def health_score(
    outcomes: list[CheckOutcome], profile: str = DEFAULT_HEALTH_PROFILE
) -> HealthScore:
    """Compute the baseline weighted-linear health score over all violations.

    Args:
        outcomes: Outcomes whose violations are graded and counted raw.
        profile: A versioned profile name from HEALTH_PROFILES.

    Returns:
        The health result carrying its method and profile (never naked).

    Raises:
        ValueError: When the profile name is unknown.
    """
    try:
        weights = HEALTH_PROFILES[profile]
    except KeyError:
        raise ValueError(
            f"unknown health profile: {profile!r}; "
            f"known profiles: {sorted(HEALTH_PROFILES)}"
        ) from None

    penalty = 0.0
    count = 0
    for outcome in outcomes:
        for violation in outcome.violations:
            penalty += weights[violation.severity.value]
            count += 1
    return HealthScore(
        score=round(max(0.0, 100.0 - penalty), 2),
        method=HEALTH_METHOD_WEIGHTED_LINEAR,
        profile=profile,
        violation_count=count,
    )


def score(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    profile: str = DEFAULT_HEALTH_PROFILE,
) -> TwoScoreResult:
    """Compute both scores with the provenance a conforming report declares.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and their provenance.
        profile: The health profile to score under.

    Returns:
        Both scores plus checklist version and pinned commit.
    """
    return TwoScoreResult(
        conformance=conformance_score(outcomes, registry),
        health=health_score(outcomes, profile),
        checklist_version=registry.provenance.checklist_version,
        checks_commit_sha=registry.provenance.commit_sha,
    )
