"""The Health score: how bad is what is wrong?

The baseline is a weighted-linear deduction over graded violations,
``max(0, 100 − Σ(weight(severity) × count))``, with standard-assigned
severities and a versioned named profile. The three annex methods
(exponential decay, tiered penalty, risk-weighted) are declared
alternatives, and each carries its formula inputs on the result: no
health score travels naked. Re-exported from `miri_framework.scoring`,
which is the import path callers use.
"""

from __future__ import annotations

import math
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny

from ..constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_RISK_WEIGHTED,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
)
from ..engine.findings import CheckOutcome
from ..engine.models import Severity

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
            literal used. The five names were written out by hand in
            five places and agreed only by luck; the duplicate numeric
            table here is gone — `Severity.numeric` answers it — and
            what remains is the three health profiles, which are
            checked against the enum by a test.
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
            (Severity(name).numeric ** SQUARE) * count for name, count in counts.items()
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
            (Severity(name).numeric ** CUBE) * count * parameters.frequency_weight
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
