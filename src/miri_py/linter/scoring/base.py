"""
Base classes and interfaces for the MIRI Linter scoring system.

Defines the core abstractions for configurable scoring methodologies.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field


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

    def by_severity(self) -> dict[ViolationSeverity, int]:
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
    parameters: dict[str, Any] = Field(
        default_factory=dict, description="Method-specific parameters"
    )

    model_config = ConfigDict(validate_assignment=True, extra="forbid")


class ScoringMethod(ABC):
    """Abstract base class for all scoring methods."""

    def __init__(self, config: ScoringConfig) -> None:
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
        metadata: dict[str, Any] | None = None,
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
    def get_method_info(self) -> dict[str, Any]:
        """Get information about this scoring method.

        Returns:
            Dictionary with method metadata (name, description, parameters, etc.)
        """
        pass

    def explain_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: dict[str, Any] | None = None,
    ) -> ScoreExplanation:
        """Provide detailed explanation of how the score was calculated.

        Args:
            violations: Violation counts by severity
            base_score: Starting score before penalties
            metadata: Additional context for scoring

        Returns:
            Dictionary with calculation breakdown
        """
        final_score = self.calculate_score(violations, base_score, metadata)

        return ScoreExplanation(
            method=self.config.method_name,
            base_score=base_score,
            final_score=final_score,
            total_violations=violations.total(),
            violations_by_severity=violations.by_severity(),
            score_reduction=base_score - final_score,
            methodology=self.get_method_info(),
        )


class QualityLevel(StrEnum):
    """A band of the final score, with the score it starts at.

    The four cut-points were bare numbers in an if/elif chain, and the
    five labels were string literals in its branches.

    This is the fourth five-band scale in the package and it agrees with
    none of the others — `ComplianceLevel` bands at 90/75/50/25,
    `analysis_report` at 90/80/70/60, `console_display` at 80/60/40/20,
    and this at 90/75/60/40. Named here rather than unified: whether any
    of them are meant to be the same scale is an open decision, and this
    at least makes the disagreement visible.

    Attributes:
        floor: The lowest score that earns this level.
    """

    floor: float

    def __new__(cls, value: str, floor: float) -> QualityLevel:
        """Build a member carrying its band floor.

        Args:
            value: The level's label, unchanged.
            floor: The lowest score that earns it.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.floor = floor
        return member

    EXCELLENT = ("Excellent", 90.0)
    GOOD = ("Good", 75.0)
    FAIR = ("Fair", 60.0)
    POOR = ("Poor", 40.0)
    CRITICAL = ("Critical", 0.0)

    @classmethod
    def for_score(cls, score: float) -> QualityLevel:
        """The level a score earns.

        Args:
            score: The final score.

        Returns:
            The highest level whose floor the score reaches.
        """
        for level in LEVELS_BY_FLOOR_DESCENDING:
            if score >= level.floor:
                return level
        return cls.CRITICAL


# The levels, highest floor first — the order `for_score` asks in.
LEVELS_BY_FLOOR_DESCENDING: Final[tuple[QualityLevel, ...]] = tuple(
    sorted(QualityLevel, key=lambda level: level.floor, reverse=True)
)

# Above these counts a recommendation is worth making. Both were bare
# numbers in the conditions that applied them.
MEDIUM_VIOLATION_LIMIT: Final[int] = 3
TOTAL_VIOLATION_LIMIT: Final[int] = 10


class ScoreExplanation(BaseModel):
    """How one score was arrived at.

    Built as a dict literal by `explain_score` and read back by
    `from_explanation` with eight string keys — both ends in this
    module, so nothing about it was ever a boundary.

    Attributes:
        method: The scoring method's name.
        base_score: The starting score, before penalties.
        final_score: What it came to.
        total_violations: How many violations were counted.
        violations_by_severity: Those counts, by severity.
        score_reduction: How much was deducted.
        methodology: The method's own description of itself.
    """

    model_config = ConfigDict(frozen=True)

    method: str = Field(default="")
    base_score: float = Field(default=0.0)
    final_score: float = Field(default=0.0)
    total_violations: int = Field(default=0, ge=0)
    # Keyed by the severity itself, which is what `by_severity` returns.
    # Typed `dict[str, int]` first, from `ScoringResult`'s converted
    # field rather than from the source — and `ScoringResult` is
    # str-keyed only because it stringifies on the way in.
    violations_by_severity: dict[ViolationSeverity, int] = Field(default_factory=dict)
    score_reduction: float = Field(default=0.0)
    methodology: dict[str, Any] = Field(default_factory=dict)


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
    violations_by_severity: dict[str, int] = Field(
        ..., description="Violations grouped by severity"
    )

    # Calculation breakdown
    calculation_details: dict[str, Any] = Field(
        ..., description="Method-specific calculation details"
    )

    # Quality assessment
    quality_level: str = Field(..., description="Quality level based on score")
    recommendations: list[str] = Field(
        default_factory=list, description="Improvement recommendations"
    )

    @classmethod
    def from_explanation(cls, explanation: ScoreExplanation) -> ScoringResult:
        """Create ScoringResult from scoring method explanation.

        Args:
            explanation: What `ScoringMethod.explain_score` reported.

        Returns:
            ScoringResult instance
        """
        violations = explanation.violations_by_severity

        recommendations = []
        if violations.get(ViolationSeverity.CRITICAL, 0) > 0:
            recommendations.append("🔴 Address critical violations immediately")
        if violations.get(ViolationSeverity.HIGH, 0) > 0:
            recommendations.append("🟠 Resolve high-severity issues promptly")
        if violations.get(ViolationSeverity.MEDIUM, 0) > MEDIUM_VIOLATION_LIMIT:
            recommendations.append("🟡 Reduce medium-severity violation count")
        if explanation.total_violations > TOTAL_VIOLATION_LIMIT:
            recommendations.append("📊 Consider systematic quality improvements")

        return cls(
            method_name=explanation.method,
            final_score=explanation.final_score,
            base_score=explanation.base_score,
            score_reduction=explanation.score_reduction,
            total_violations=explanation.total_violations,
            violations_by_severity={str(k): v for k, v in violations.items()},
            calculation_details=explanation.methodology,
            quality_level=QualityLevel.for_score(explanation.final_score),
            recommendations=recommendations,
        )
