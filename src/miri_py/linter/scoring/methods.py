"""
Implementation of the four industry-standard scoring methods.

Each method implements a different approach to calculating health scores
from violation data, with configurable parameters.
"""

import math
from typing import Any, Dict, Optional

from .base import ScoringConfig, ScoringMethod, ViolationCount, ViolationSeverity


class WeightedLinearDeduction(ScoringMethod):
    """Method 1: Weighted Linear Deduction (Industry Standard)

    Formula: Health Score = max(0, 100 - Σ(weight_i × count_i))

    Simple linear deduction with exponentially increasing weights by severity.
    Most commonly used in compliance frameworks (NIST, ISO 27001, SOC 2).
    """

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        required_weights = ["low", "minor", "medium", "high", "critical"]
        weights = self.config.parameters.get("weights", {})

        for weight_key in required_weights:
            if weight_key not in weights:
                raise ValueError(f"Missing weight for severity '{weight_key}'")
            if (
                not isinstance(weights[weight_key], (int, float))
                or weights[weight_key] < 0
            ):
                raise ValueError(
                    f"Weight for '{weight_key}' must be non-negative number"
                )

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Calculate score using weighted linear deduction."""
        weights = self.config.parameters["weights"]

        total_penalty = (
            violations.low * weights["low"]
            + violations.minor * weights["minor"]
            + violations.medium * weights["medium"]
            + violations.high * weights["high"]
            + violations.critical * weights["critical"]
        )

        final_score = base_score - total_penalty
        return max(self.config.min_score, min(self.config.max_score, final_score))

    def get_method_info(self) -> Dict[str, Any]:
        """Get method information."""
        return {
            "name": "Weighted Linear Deduction",
            "type": "linear",
            "industry_usage": "NIST, ISO 27001, SOC 2, PCI DSS",
            "complexity": "Low",
            "weights": self.config.parameters["weights"],
            "formula": "Score = max(0, base_score - Σ(weight_i × count_i))",
            "pros": [
                "Simple to understand and implement",
                "Industry standard for compliance scoring",
                "Linear relationship easy to explain",
                "Predictable behavior",
            ],
            "cons": [
                "Can hit zero score easily with many violations",
                "Doesn't distinguish between 'bad' and 'catastrophic'",
                "Linear decay may not reflect real-world risk curves",
            ],
        }


class ExponentialDecaySystem(ScoringMethod):
    """Method 2: Exponential Decay System

    Formula: Health Score = 100 × e^(-k × weighted_sum)
    where weighted_sum = Σ(severity_level² × count_i)

    Uses natural exponential decay with squared severity levels.
    Never reaches absolute zero (asymptotic approach).
    """

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        k = self.config.parameters.get("sensitivity_factor")
        if k is None:
            raise ValueError("Missing required parameter 'sensitivity_factor'")
        if not isinstance(k, (int, float)) or k <= 0:
            raise ValueError("sensitivity_factor must be positive number")
        if k > 1.0:
            raise ValueError("sensitivity_factor should typically be between 0.02-0.08")

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Calculate score using exponential decay."""
        k = self.config.parameters["sensitivity_factor"]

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

    def get_method_info(self) -> Dict[str, Any]:
        """Get method information."""
        return {
            "name": "Exponential Decay System",
            "type": "exponential",
            "industry_usage": "SRE practices, APM tools, service health dashboards",
            "complexity": "Medium",
            "sensitivity_factor": self.config.parameters["sensitivity_factor"],
            "formula": "Score = base_score × e^(-k × Σ(severity²×count))",
            "pros": [
                "Smooth, realistic degradation curve",
                "Never reaches absolute zero",
                "Mathematically elegant",
                "Self-regulating (diminishing returns)",
            ],
            "cons": [
                "Complex to explain to non-technical stakeholders",
                "Requires tuning the sensitivity parameter",
                "Can be too forgiving for critical violations",
                "Difficult to set meaningful thresholds",
            ],
        }


class TieredPenaltySystem(ScoringMethod):
    """Method 3: Tiered Penalty System with Caps

    Formula: For each severity level:
    tier_penalty = min(max_cap_i, base_weight_i × count_i × escalation_factor^count_i)
    Health Score = max(0, 100 - Σ(tier_penalty))

    Escalating penalties with maximum caps to prevent single violation types
    from dominating the score.
    """

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        required_params = ["base_weights", "escalation_factors", "caps"]
        severities = ["low", "minor", "medium", "high", "critical"]

        for param in required_params:
            if param not in self.config.parameters:
                raise ValueError(f"Missing required parameter '{param}'")

            param_dict = self.config.parameters[param]
            for severity in severities:
                if severity not in param_dict:
                    raise ValueError(f"Missing {param} for severity '{severity}'")

                value = param_dict[severity]
                if not isinstance(value, (int, float)) or value < 0:
                    raise ValueError(f"{param}[{severity}] must be non-negative number")

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Calculate score using tiered penalty system."""
        base_weights = self.config.parameters["base_weights"]
        escalation_factors = self.config.parameters["escalation_factors"]
        caps = self.config.parameters["caps"]

        total_penalty = 0.0

        for severity, count in violations.by_severity().items():
            if count == 0:
                continue

            severity_name = severity.name.lower()
            base_weight = base_weights[severity_name]
            escalation = escalation_factors[severity_name]
            cap = caps[severity_name]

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

    def get_method_info(self) -> Dict[str, Any]:
        """Get method information."""
        return {
            "name": "Tiered Penalty System with Caps",
            "type": "tiered",
            "industry_usage": "Custom compliance systems, quality frameworks",
            "complexity": "High",
            "configuration": {
                "base_weights": self.config.parameters["base_weights"],
                "escalation_factors": self.config.parameters["escalation_factors"],
                "caps": self.config.parameters["caps"],
            },
            "formula": "Score = base_score - Σ(min(cap_i, base_i × Σ(escalation_i^j)))",
            "pros": [
                "Balances multiple violation types fairly",
                "Escalating penalties discourage violation clusters",
                "Caps prevent single issue types from dominating",
                "More nuanced than linear systems",
            ],
            "cons": [
                "Complex to implement and tune",
                "Many parameters to configure",
                "Difficult to predict behavior",
                "Requires extensive testing",
            ],
        }


class RiskWeightedComposite(ScoringMethod):
    """Method 4: Risk-Weighted Composite Score

    Formula:
    Risk Score = Σ(severity_level³ × count_i × frequency_weight_i)
    Health Score = 100 / (1 + Risk Score/threshold)

    Based on actuarial risk assessment models with frequency weighting
    and logistic function mapping.
    """

    def validate_config(self) -> None:
        """Validate configuration parameters."""
        threshold = self.config.parameters.get("risk_threshold")
        if threshold is None:
            raise ValueError("Missing required parameter 'risk_threshold'")
        if not isinstance(threshold, (int, float)) or threshold <= 0:
            raise ValueError("risk_threshold must be positive number")

        freq_weights = self.config.parameters.get("frequency_weights", {})
        required_freq_types = ["one_time", "recurring", "systemic"]
        for freq_type in required_freq_types:
            if freq_type not in freq_weights:
                raise ValueError(f"Missing frequency_weight for '{freq_type}'")
            if (
                not isinstance(freq_weights[freq_type], (int, float))
                or freq_weights[freq_type] <= 0
            ):
                raise ValueError(
                    f"frequency_weights[{freq_type}] must be positive number"
                )

    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Calculate score using risk-weighted composite method."""
        threshold = self.config.parameters["risk_threshold"]
        freq_weights = self.config.parameters["frequency_weights"]

        # Determine frequency weight (default to one_time if not specified)
        frequency_type = "one_time"
        if metadata and "frequency_type" in metadata:
            frequency_type = metadata["frequency_type"]

        frequency_weight = freq_weights.get(frequency_type, freq_weights["one_time"])

        # Calculate risk score using cubed severity levels
        risk_score = 0.0
        for severity, count in violations.by_severity().items():
            if count > 0:
                severity_cubed = severity.value**3
                risk_score += severity_cubed * count * frequency_weight

        # Apply logistic function to map risk to health score
        health_score = base_score / (1 + risk_score / threshold)

        return max(self.config.min_score, min(self.config.max_score, health_score))

    def get_method_info(self) -> Dict[str, Any]:
        """Get method information."""
        return {
            "name": "Risk-Weighted Composite Score",
            "type": "risk_based",
            "industry_usage": "Banking (Basel III), Aviation (FAA), Nuclear (NRC)",
            "complexity": "Very High",
            "configuration": {
                "risk_threshold": self.config.parameters["risk_threshold"],
                "frequency_weights": self.config.parameters["frequency_weights"],
            },
            "formula": "Score = base_score / (1 + Σ(severity³×count×freq_weight)/threshold)",
            "pros": [
                "Based on proven risk management principles",
                "Accounts for issue frequency and patterns",
                "Smooth scaling across entire 0-100 range",
                "Mathematically sound foundation",
                "Used in financial and safety-critical industries",
            ],
            "cons": [
                "Most complex to implement",
                "Requires historical data for frequency weights",
                "Threshold parameter needs calibration",
                "May be overkill for simple use cases",
            ],
        }
