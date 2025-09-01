"""
Base classes and interfaces for the MIRI Linter scoring system.

Defines the core abstractions for configurable scoring methodologies.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ViolationSeverity(IntEnum):
    """Violation severity levels following industry standards."""

    LOW = 1  # Minor issues, cosmetic problems
    MINOR = 2  # Small functional issues
    MEDIUM = 3  # Moderate compliance/quality issues
    HIGH = 4  # Significant problems affecting functionality
    CRITICAL = 5  # Severe issues requiring immediate attention


@dataclass
class ViolationCount:
    """Container for violation counts by severity level."""

    low: int = 0
    minor: int = 0
    medium: int = 0
    high: int = 0
    critical: int = 0

    def total(self) -> int:
        """Get total violation count across all severities."""
        return self.low + self.minor + self.medium + self.high + self.critical

    def by_severity(self) -> Dict[ViolationSeverity, int]:
        """Get violations as severity -> count mapping."""
        return {
            ViolationSeverity.LOW: self.low,
            ViolationSeverity.MINOR: self.minor,
            ViolationSeverity.MEDIUM: self.medium,
            ViolationSeverity.HIGH: self.high,
            ViolationSeverity.CRITICAL: self.critical,
        }


class ScoringConfig(BaseModel):
    """Base configuration for scoring methods."""

    method_name: str = Field(..., description="Name of the scoring method")
    description: str = Field(..., description="Human-readable description")

    # Common parameters
    max_score: float = Field(default=100.0, ge=0, description="Maximum possible score")
    min_score: float = Field(default=0.0, ge=0, description="Minimum possible score")

    # Method-specific parameters stored as flexible dict
    parameters: Dict[str, Any] = Field(
        default_factory=dict, description="Method-specific parameters"
    )

    class Config:
        extra = "allow"  # Allow additional fields for method-specific configs


class ScoringMethod(ABC):
    """Abstract base class for all scoring methods."""

    def __init__(self, config: ScoringConfig):
        """Initialize scoring method with configuration.

        Args:
            config: Scoring method configuration
        """
        self.config = config
        self.validate_config()

    @abstractmethod
    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Calculate health score based on violations.

        Args:
            violations: Violation counts by severity
            base_score: Starting score before penalties
            metadata: Additional context for scoring (e.g., frequency data)

        Returns:
            Health score between min_score and max_score
        """
        pass

    @abstractmethod
    def validate_config(self) -> None:
        """Validate that the configuration is valid for this method.

        Raises:
            ValueError: If configuration is invalid
        """
        pass

    @abstractmethod
    def get_method_info(self) -> Dict[str, Any]:
        """Get information about this scoring method.

        Returns:
            Dictionary with method metadata (name, description, parameters, etc.)
        """
        pass

    def explain_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Provide detailed explanation of how the score was calculated.

        Args:
            violations: Violation counts by severity
            base_score: Starting score before penalties
            metadata: Additional context for scoring

        Returns:
            Dictionary with calculation breakdown
        """
        final_score = self.calculate_score(violations, base_score, metadata)

        return {
            "method": self.config.method_name,
            "base_score": base_score,
            "final_score": final_score,
            "total_violations": violations.total(),
            "violations_by_severity": violations.by_severity(),
            "score_reduction": base_score - final_score,
            "methodology": self.get_method_info(),
        }


class ScoringResult(BaseModel):
    """Result of a scoring calculation with detailed breakdown."""

    method_name: str = Field(..., description="Scoring method used")
    final_score: float = Field(..., ge=0, le=100, description="Final calculated score")
    base_score: float = Field(
        ..., ge=0, le=100, description="Starting score before penalties"
    )
    score_reduction: float = Field(..., ge=0, description="Total points deducted")

    # Violation details
    total_violations: int = Field(..., ge=0, description="Total violation count")
    violations_by_severity: Dict[str, int] = Field(
        ..., description="Violations grouped by severity"
    )

    # Calculation breakdown
    calculation_details: Dict[str, Any] = Field(
        ..., description="Method-specific calculation details"
    )

    # Quality assessment
    quality_level: str = Field(..., description="Quality level based on score")
    recommendations: List[str] = Field(
        default_factory=list, description="Improvement recommendations"
    )

    @classmethod
    def from_explanation(cls, explanation: Dict[str, Any]) -> "ScoringResult":
        """Create ScoringResult from scoring method explanation.

        Args:
            explanation: Result from ScoringMethod.explain_score()

        Returns:
            ScoringResult instance
        """
        # Determine quality level based on score
        score = explanation["final_score"]
        if score >= 90:
            quality_level = "Excellent"
        elif score >= 75:
            quality_level = "Good"
        elif score >= 60:
            quality_level = "Fair"
        elif score >= 40:
            quality_level = "Poor"
        else:
            quality_level = "Critical"

        # Generate basic recommendations
        recommendations = []
        violations = explanation["violations_by_severity"]

        if violations.get(ViolationSeverity.CRITICAL, 0) > 0:
            recommendations.append("🔴 Address critical violations immediately")
        if violations.get(ViolationSeverity.HIGH, 0) > 0:
            recommendations.append("🟠 Resolve high-severity issues promptly")
        if violations.get(ViolationSeverity.MEDIUM, 0) > 3:
            recommendations.append("🟡 Reduce medium-severity violation count")
        if explanation["total_violations"] > 10:
            recommendations.append("📊 Consider systematic quality improvements")

        return cls(
            method_name=explanation["method"],
            final_score=explanation["final_score"],
            base_score=explanation["base_score"],
            score_reduction=explanation["score_reduction"],
            total_violations=explanation["total_violations"],
            violations_by_severity={str(k): v for k, v in violations.items()},
            calculation_details=explanation.get("methodology", {}),
            quality_level=quality_level,
            recommendations=recommendations,
        )
