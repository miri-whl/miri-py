"""What each scoring method needs configured, declared rather than checked.

`ScoringConfig.parameters` is a `dict[str, Any]`, so every method read
its settings back out with string keys — and every method also carried a
`validate_config` that hand-rolled, in about fifteen lines each, exactly
what a model declares: that a key is present, that its value is a
number, and that the number is non-negative or positive.

    required_weights = ["low", "minor", "medium", "high", "critical"]
    weights = self.config.parameters.get("weights", {})

    for weight_key in required_weights:
        if weight_key not in weights:
            raise ValueError(f"Missing weight for severity '{weight_key}'")
        if (
            not isinstance(weights[weight_key], int | float)
            or weights[weight_key] < 0
        ):
            raise ValueError(f"Weight for '{weight_key}' must be non-negative number")

Four of those, one per method, and the values they guard were then read
back with the same string keys somewhere else. The `Any` those reads
produced is why the two `calculate_score` methods returned `Any` from a
function declared to return `float`.

`pydantic.ValidationError` subclasses `ValueError`, so a caller catching
`ValueError` around a misconfigured method still catches it.
"""

from __future__ import annotations

from typing import Final, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .base import (
    FREQUENCY_ONE_TIME,
    FREQUENCY_RECURRING,
    FREQUENCY_SYSTEMIC,
    MethodSettings,
    ViolationCount,
    ViolationSeverity,
)

# The sensitivity factor is documented as living between 0.02 and 0.08;
# the check that stood for that rejected anything above 1.0.
MAX_SENSITIVITY_FACTOR: float = 1.0

# What a caller may supply as an override when building a config: raw
# JSON, as a config file carries it, or the settings model itself, as
# the shipped presets carry it.
SettingValue: TypeAlias = "JsonValue | SeverityWeights | FrequencyWeights"


class SeverityWeights(BaseModel):
    """A number per severity.

    Three settings have this shape — `weights`, `base_weights`,
    `escalation_factors` and `caps` — and each was validated by its own
    copy of the same five-key loop.

    Attributes:
        low: The value for LOW.
        minor: The value for MINOR.
        medium: The value for MEDIUM.
        high: The value for HIGH.
        critical: The value for CRITICAL.
    """

    model_config = ConfigDict(frozen=True)

    low: float = Field(ge=0.0)
    minor: float = Field(ge=0.0)
    medium: float = Field(ge=0.0)
    high: float = Field(ge=0.0)
    critical: float = Field(ge=0.0)

    def for_severity(self, severity: ViolationSeverity) -> float:
        """The value this carries for one severity.

        Args:
            severity: Which severity to read.

        Returns:
            Its value.
        """
        return {
            ViolationSeverity.LOW: self.low,
            ViolationSeverity.MINOR: self.minor,
            ViolationSeverity.MEDIUM: self.medium,
            ViolationSeverity.HIGH: self.high,
            ViolationSeverity.CRITICAL: self.critical,
        }[severity]

    def penalty_for(self, violations: ViolationCount) -> float:
        """What a set of violations costs under these weights.

        Args:
            violations: The counts to weigh.

        Returns:
            The total deduction.
        """
        return violations.weighted_by(self.for_severity)


class FrequencyWeights(BaseModel):
    """How much a violation's recurrence multiplies its risk.

    Attributes:
        one_time: A violation seen once.
        recurring: One seen repeatedly.
        systemic: One built into the package.
    """

    model_config = ConfigDict(frozen=True)

    one_time: float = Field(gt=0.0)
    recurring: float = Field(gt=0.0)
    systemic: float = Field(gt=0.0)

    def for_frequency(self, frequency: str) -> float:
        """The weight a named frequency carries.

        Args:
            frequency: The frequency name, as metadata supplied it.

        Returns:
            Its weight, falling back to `one_time` for a name this does
            not know — which is what the `.get(x, freq["one_time"])`
            at the call site did.
        """
        return {
            FREQUENCY_ONE_TIME: self.one_time,
            FREQUENCY_RECURRING: self.recurring,
            FREQUENCY_SYSTEMIC: self.systemic,
        }.get(frequency, self.one_time)


# A method's defaults live on the method's settings. They were `Final`
# constants in `factory.py`, read back through four
# `Settings.model_validate({"field": kwargs.get("field", DEFAULT)})`
# dicts that restated each field name as a string — so a renamed field
# stayed a valid key and silently took the default forever.

# One violation of each severity deducts this much.
DEFAULT_LINEAR_WEIGHTS: Final[SeverityWeights] = SeverityWeights(
    low=0.5,  # Level 1 (LOW)
    minor=1.5,  # Level 2
    medium=4.0,  # Level 3 (MEDIUM)
    high=10.0,  # Level 4
    critical=25.0,  # Level 5 (CRITICAL)
)

# How sharply the exponential method decays.
DEFAULT_SENSITIVITY_FACTOR: Final[float] = 0.05

# What the first violation of each severity costs.
DEFAULT_BASE_WEIGHTS: Final[SeverityWeights] = SeverityWeights(
    low=0.5, minor=1.0, medium=3.0, high=8.0, critical=15.0
)

# What each further violation of a severity multiplies by.
DEFAULT_ESCALATION_FACTORS: Final[SeverityWeights] = SeverityWeights(
    low=1.1, minor=1.2, medium=1.3, high=1.4, critical=1.5
)

# The most any one severity may deduct.
DEFAULT_CAPS: Final[SeverityWeights] = SeverityWeights(
    low=10.0, minor=15.0, medium=25.0, high=40.0, critical=60.0
)

# The risk at which the composite score is halved.
DEFAULT_RISK_THRESHOLD: Final[float] = 100.0

# How recurrence multiplies a violation's risk.
DEFAULT_FREQUENCY_WEIGHTS: Final[FrequencyWeights] = FrequencyWeights(
    one_time=1.0, recurring=1.5, systemic=2.0
)


class WeightedLinearSettings(MethodSettings):
    """What `WeightedLinearDeduction` needs configured.

    Attributes:
        weights: What one violation of each severity deducts.
    """

    weights: SeverityWeights = DEFAULT_LINEAR_WEIGHTS


class ExponentialDecaySettings(MethodSettings):
    """What `ExponentialDecaySystem` needs configured.

    Attributes:
        sensitivity_factor: How sharply the score decays. Documented as
            0.02–0.08; the check it replaces rejected anything above 1.0
            with a message naming the narrower range, so the bound here
            is the one that was enforced rather than the one described.
    """

    sensitivity_factor: float = Field(
        default=DEFAULT_SENSITIVITY_FACTOR, gt=0.0, le=MAX_SENSITIVITY_FACTOR
    )


class TieredPenaltySettings(MethodSettings):
    """What `TieredPenaltySystem` needs configured.

    Attributes:
        base_weights: What the first violation of each severity costs.
        escalation_factors: What each further one multiplies by.
        caps: The most any one severity may contribute.
    """

    base_weights: SeverityWeights = DEFAULT_BASE_WEIGHTS
    escalation_factors: SeverityWeights = DEFAULT_ESCALATION_FACTORS
    caps: SeverityWeights = DEFAULT_CAPS


class RiskWeightedSettings(MethodSettings):
    """What `RiskWeightedComposite` needs configured.

    Attributes:
        risk_threshold: The risk at which the score is halved.
        frequency_weights: How recurrence multiplies risk.
    """

    risk_threshold: float = Field(default=DEFAULT_RISK_THRESHOLD, gt=0.0)
    frequency_weights: FrequencyWeights = DEFAULT_FREQUENCY_WEIGHTS
