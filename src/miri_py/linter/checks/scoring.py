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

import math
from enum import Enum

from pydantic import BaseModel, ConfigDict

from .constants import (
    BRONZE_THRESHOLD,
    DEFAULT_ANNEX_PARAMETERS,
    DEFAULT_HEALTH_PROFILE,
    GOLD_THRESHOLD,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_RISK_WEIGHTED,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
    MUST_FAILURE_SCORE_CAP,
    SECTION_TIER_BRONZE,
    SECTION_TIER_CRITICAL,
    SECTION_TIER_GOLD,
    SECTION_TIER_PERFECT,
    SECTION_TIER_SILVER,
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
    parameters: dict | None = None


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
        category: The checklist category name (committee-owned).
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
    tallies: dict[str, dict[str, int]] = {}
    for definition in registry.active():
        outcome = by_id.get(definition.id)
        if outcome is None:
            continue
        if definition.category not in tallies:
            order.append(definition.category)
            tallies[definition.category] = {
                "earned": 0,
                "possible": 0,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
            }
        tally = tallies[definition.category]
        tally["possible"] += definition.weight
        if outcome.counts_full_weight:
            tally["earned"] += definition.weight
            tally["passed"] += 1
        elif outcome.status is OutcomeStatus.FAILED:
            tally["failed"] += 1
        elif outcome.status is OutcomeStatus.SKIPPED:
            tally["skipped"] += 1
    return [SectionScore(category=category, **tallies[category]) for category in order]


def section_tier(percent: float) -> str:
    """Five-tier rating of a section's earned percentage, for report graphs.

    Thresholds reuse the checklist's band cutoffs; a perfect section gets
    its own top tier (rendered blue in the five-color palette, exactly like
    a 25/25 category).

    Args:
        percent: The section's earned share of its possible points, 0-100.

    Returns:
        One of the SECTION_TIER_* names.
    """
    if percent >= 100.0:
        return SECTION_TIER_PERFECT
    if percent >= GOLD_THRESHOLD:
        return SECTION_TIER_GOLD
    if percent >= SILVER_THRESHOLD:
        return SECTION_TIER_SILVER
    if percent >= BRONZE_THRESHOLD:
        return SECTION_TIER_BRONZE
    return SECTION_TIER_CRITICAL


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


def _severity_counts(outcomes: list[CheckOutcome]) -> dict:
    """Violation counts per severity name across all outcomes.

    Args:
        outcomes: Outcomes whose violations are counted raw.

    Returns:
        Mapping of severity name to count (absent severities omitted).
    """
    counts: dict = {}
    for outcome in outcomes:
        for violation in outcome.violations:
            name = violation.severity.value
            counts[name] = counts.get(name, 0) + 1
    return counts


_SEVERITY_NUMERIC = {"LOW": 1, "MINOR": 2, "MEDIUM": 3, "HIGH": 4, "CRITICAL": 5}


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
    parameters = DEFAULT_ANNEX_PARAMETERS.get(method)

    if method == HEALTH_METHOD_WEIGHTED_LINEAR:
        penalty = sum(weights[name] * count for name, count in counts.items())
        value = max(0.0, 100.0 - penalty)
    elif method == HEALTH_METHOD_EXPONENTIAL_DECAY:
        k = parameters["sensitivity_factor"]
        weighted = sum(
            (_SEVERITY_NUMERIC[name] ** 2) * count for name, count in counts.items()
        )
        value = 100.0 * math.exp(-k * weighted)
    elif method == HEALTH_METHOD_TIERED_PENALTY:
        escalation = parameters["escalation_factor"]
        caps = parameters["caps"]
        penalty = 0.0
        for name, count in counts.items():
            tier = sum(weights[name] * (escalation**i) for i in range(count))
            penalty += min(tier, caps[name])
        value = max(0.0, 100.0 - penalty)
    else:  # HEALTH_METHOD_RISK_WEIGHTED
        threshold = parameters["risk_threshold"]
        frequency = parameters["frequency_weight"]
        risk = sum(
            (_SEVERITY_NUMERIC[name] ** 3) * count * frequency
            for name, count in counts.items()
        )
        value = 100.0 / (1.0 + risk / threshold)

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
