"""
Implementation of the four industry-standard scoring methods.

Each method implements a different approach to calculating health scores
from violation data, with configurable parameters.
"""

import math

from .base import (
    FREQUENCY_ONE_TIME,
    ScoringMetadata,
    ScoringMethod,
    ScoringMethodInfo,
    ViolationCount,
    ViolationSeverity,
)
from .settings import (
    ExponentialDecaySettings,
    RiskWeightedSettings,
    TieredPenaltySettings,
    WeightedLinearSettings,
)

# How metadata names the recurrence of a violation.
FREQUENCY_TYPE_KEY: str = "frequency_type"


class WeightedLinearDeduction(ScoringMethod):
    """Method 1: Weighted Linear Deduction (Industry Standard)

    Formula: Health Score = max(0, 100 - Σ(weight_i × count_i))

    Simple linear deduction with exponentially increasing weights by severity.
    Most commonly used in compliance frameworks (NIST, ISO 27001, SOC 2).
    """

    def settings(self) -> WeightedLinearSettings:
        """This method's configuration, parsed.

        Returns:
            The settings.

        Raises:
            ValidationError: When a weight is missing or negative. It
                subclasses ValueError, which is what the hand-rolled
                check raised.
        """
        return WeightedLinearSettings.model_validate(self.config.parameters)

    def validate_config(self) -> None:
        """Validate configuration parameters.

        Fifteen lines checked by hand that five keys were present and
        held non-negative numbers — which is what the model declares.
        """
        self.settings()

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
    ) -> float:
        """Calculate score using weighted linear deduction."""
        final_score = base_score - self.settings().weights.penalty_for(violations)
        return max(self.config.min_score, min(self.config.max_score, final_score))

    def get_method_info(self) -> ScoringMethodInfo:
        """What this method says about itself.

        Returns:
            Its information.
        """
        return ScoringMethodInfo(
            name="Weighted Linear Deduction",
            type="linear",
            industry_usage="NIST, ISO 27001, SOC 2, PCI DSS",
            complexity="Low",
            formula="Score = max(0, base_score - Σ(weight_i × count_i))",
            pros=(
                "Simple to understand and implement",
                "Industry standard for compliance scoring",
                "Linear relationship easy to explain",
                "Predictable behavior",
            ),
            cons=(
                "Can hit zero score easily with many violations",
                "Doesn't distinguish between 'bad' and 'catastrophic'",
                "Linear decay may not reflect real-world risk curves",
            ),
            weights=self.settings().weights.model_dump(),
        )


class ExponentialDecaySystem(ScoringMethod):
    """Method 2: Exponential Decay System

    Formula: Health Score = 100 × e^(-k × weighted_sum)
    where weighted_sum = Σ(severity_level² × count_i)

    Uses natural exponential decay with squared severity levels.
    Never reaches absolute zero (asymptotic approach).
    """

    def settings(self) -> ExponentialDecaySettings:
        """This method's configuration, parsed.

        Returns:
            The settings.
        """
        return ExponentialDecaySettings.model_validate(self.config.parameters)

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        self.settings()

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
    ) -> float:
        """Calculate score using exponential decay."""
        k = self.settings().sensitivity_factor

        # Calculate weighted sum using squared severity levels
        weighted_sum = (
            violations.low * (ViolationSeverity.LOW**2)
            + violations.minor * (ViolationSeverity.MINOR**2)
            + violations.medium * (ViolationSeverity.MEDIUM**2)
            + violations.high * (ViolationSeverity.HIGH**2)
            + violations.critical * (ViolationSeverity.CRITICAL**2)
        )

        # Apply exponential decay
        decay_factor = math.exp(-k * weighted_sum)
        final_score = base_score * decay_factor

        return max(self.config.min_score, min(self.config.max_score, final_score))

    def get_method_info(self) -> ScoringMethodInfo:
        """What this method says about itself.

        Returns:
            Its information.
        """
        return ScoringMethodInfo(
            name="Exponential Decay System",
            type="exponential",
            industry_usage="SRE practices, APM tools, service health dashboards",
            complexity="Medium",
            formula="Score = base_score × e^(-k × Σ(severity²×count))",
            pros=(
                "Smooth, realistic degradation curve",
                "Never reaches absolute zero",
                "Mathematically elegant",
                "Self-regulating (diminishing returns)",
            ),
            cons=(
                "Complex to explain to non-technical stakeholders",
                "Requires tuning the sensitivity parameter",
                "Can be too forgiving for critical violations",
                "Difficult to set meaningful thresholds",
            ),
            sensitivity_factor=self.settings().sensitivity_factor,
        )


class TieredPenaltySystem(ScoringMethod):
    """Method 3: Tiered Penalty System with Caps

    Formula: For each severity level:
    tier_penalty = min(max_cap_i, base_weight_i × count_i × escalation_factor^count_i)
    Health Score = max(0, 100 - Σ(tier_penalty))

    Escalating penalties with maximum caps to prevent single violation types
    from dominating the score.
    """

    def settings(self) -> TieredPenaltySettings:
        """This method's configuration, parsed.

        Returns:
            The settings.
        """
        return TieredPenaltySettings.model_validate(self.config.parameters)

    def validate_config(self) -> None:
        """Validate configuration parameters.

        A nested loop over three parameter names and five severity names
        checked fifteen values by hand. The three settings have the same
        shape, so one model describes all of them.
        """
        self.settings()

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
    ) -> float:
        """Calculate score using tiered penalty system."""
        settings = self.settings()

        total_penalty = 0.0

        for severity, count in violations.by_severity().items():
            if count == 0:
                continue

            base_weight = settings.base_weights.for_severity(severity)
            escalation = settings.escalation_factors.for_severity(severity)
            cap = settings.caps.for_severity(severity)

            # Calculate escalating penalty for this severity
            penalty = 0.0
            for i in range(count):
                violation_penalty = base_weight * (escalation**i)
                penalty += violation_penalty

            # Apply cap
            penalty = min(penalty, cap)
            total_penalty += penalty

        final_score = base_score - total_penalty
        return max(self.config.min_score, min(self.config.max_score, final_score))

    def get_method_info(self) -> ScoringMethodInfo:
        """What this method says about itself.

        Returns:
            Its information.
        """
        return ScoringMethodInfo(
            name="Tiered Penalty System with Caps",
            type="tiered",
            industry_usage="Custom compliance systems, quality frameworks",
            complexity="High",
            formula="Score = base_score - Σ(min(cap_i, base_i × Σ(escalation_i^j)))",
            pros=(
                "Balances multiple violation types fairly",
                "Escalating penalties discourage violation clusters",
                "Caps prevent single issue types from dominating",
                "More nuanced than linear systems",
            ),
            cons=(
                "Complex to implement and tune",
                "Many parameters to configure",
                "Difficult to predict behavior",
                "Requires extensive testing",
            ),
            configuration={
                "base_weights": self.config.parameters["base_weights"],
                "escalation_factors": self.config.parameters["escalation_factors"],
                "caps": self.config.parameters["caps"],
            },
        )


class RiskWeightedComposite(ScoringMethod):
    """Method 4: Risk-Weighted Composite Score

    Formula:
    Risk Score = Σ(severity_level³ × count_i × frequency_weight_i)
    Health Score = 100 / (1 + Risk Score/threshold)

    Based on actuarial risk assessment models with frequency weighting
    and logistic function mapping.
    """

    def settings(self) -> RiskWeightedSettings:
        """This method's configuration, parsed.

        Returns:
            The settings.
        """
        return RiskWeightedSettings.model_validate(self.config.parameters)

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        self.settings()

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
    ) -> float:
        """Calculate score using risk-weighted composite method."""
        settings = self.settings()
        threshold = settings.risk_threshold

        frequency_type = metadata.frequency_type if metadata else FREQUENCY_ONE_TIME

        frequency_weight = settings.frequency_weights.for_frequency(frequency_type)

        # Calculate risk score using cubed severity levels
        risk_score = 0.0
        for severity, count in violations.by_severity().items():
            if count > 0:
                severity_cubed = severity.value**3
                risk_score += severity_cubed * count * frequency_weight

        # Apply logistic function to map risk to health score
        health_score = base_score / (1 + risk_score / threshold)

        return max(self.config.min_score, min(self.config.max_score, health_score))

    def get_method_info(self) -> ScoringMethodInfo:
        """What this method says about itself.

        Returns:
            Its information.
        """
        return ScoringMethodInfo(
            name="Risk-Weighted Composite Score",
            type="risk_based",
            industry_usage="Banking (Basel III), Aviation (FAA), Nuclear (NRC)",
            complexity="Very High",
            formula="Score = base_score / (1 + Σ(severity³×count×freq_weight)/threshold)",
            pros=(
                "Based on proven risk management principles",
                "Accounts for issue frequency and patterns",
                "Smooth scaling across entire 0-100 range",
                "Mathematically sound foundation",
                "Used in financial and safety-critical industries",
            ),
            cons=(
                "Most complex to implement",
                "Requires historical data for frequency weights",
                "Threshold parameter needs calibration",
                "May be overkill for simple use cases",
            ),
            configuration={
                "risk_threshold": self.config.parameters["risk_threshold"],
                "frequency_weights": self.config.parameters["frequency_weights"],
            },
        )
