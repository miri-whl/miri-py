"""
Base classes and interfaces for the MIRI Linter scoring system.

Defines the core abstractions for configurable scoring methodologies.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from typing import Final, TypeVar

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny

# How often a violation recurs, which weights its risk. Declared
# here rather than in `settings` because both the published
# `ScoringMethodInfo` below and `FrequencyWeights` over there need
# them, and `settings` imports this module.
FREQUENCY_ONE_TIME: Final[str] = "one_time"
FREQUENCY_RECURRING: Final[str] = "recurring"
FREQUENCY_SYSTEMIC: Final[str] = "systemic"


class ScoringMethodInfo(BaseModel):
    """What a scoring method says about itself.

    The four methods each built this as a dict literal with the same six
    keys plus one of their own — `weights`, `sensitivity_factor` or
    `configuration` — and the whole thing was published through
    `ScoreExplanation.methodology`, also a `dict[str, Any]`. The six
    shared keys were retyped four times.

    Attributes:
        name: The method's display name.
        type: Its family — linear, exponential, tiered, composite.
        industry_usage: Where the approach is used in practice.
        complexity: How hard it is to explain.
        formula: The calculation, as prose.
        pros: What the method is good at.
        cons: What it is not.
        weights: The per-severity weights, for the methods that have
            them. Only `WeightedLinearDeduction` sets this.
        sensitivity_factor: The decay constant. Only
            `ExponentialDecaySystem` sets this.
        configuration: The method's own settings, for the two methods
            whose configuration does not reduce to either of the above.
            Each built this as a dict literal restating the settings
            model's own field names, read out of `parameters` with a
            bare `[]`.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    type: str
    industry_usage: str
    complexity: str
    formula: str
    pros: tuple[str, ...]
    cons: tuple[str, ...]

    weights: dict[str, float] | None = None
    sensitivity_factor: float | None = None
    configuration: SerializeAsAny[MethodSettings] | None = None


class ScoringMetadata(BaseModel):
    """What a caller can tell a scoring method about the violations.

    `metadata: dict[str, Any] | None` on four `calculate_score`
    signatures, and exactly one key was ever read from it.

    Attributes:
        frequency_type: How often the violations recur, which
            `RiskWeightedComposite` weights by. Names outside
            `FrequencyWeights` fall back to `one_time`, as the
            `.get(x, freq["one_time"])` at the call site did.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    frequency_type: str = FREQUENCY_ONE_TIME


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

    def weighted_by(self, weight: Callable[[ViolationSeverity], float]) -> float:
        """These counts summed, each multiplied by its severity's weight.

        Three scoring methods computed this, and all three wrote the
        five terms out by hand — `violations.low * w(LOW) + ... +
        violations.critical * w(CRITICAL)` — differing only in what `w`
        is: a configured weight, the severity squared, the severity
        cubed. Adding a sixth severity meant finding all three.

        Args:
            weight: What one violation of a given severity costs.

        Returns:
            The weighted total.
        """
        return sum(
            count * weight(severity) for severity, count in self.by_severity().items()
        )


class ScoringMethodName(StrEnum):
    """The scoring methods this factory ships.

    Each name was written three times — once in `_methods`, once in the
    `_get_default_config` chain, and once inside the config builder it
    dispatches to.
    """

    WEIGHTED_LINEAR = "weighted_linear"
    EXPONENTIAL_DECAY = "exponential_decay"
    TIERED_PENALTY = "tiered_penalty"
    RISK_WEIGHTED = "risk_weighted"


SettingsT = TypeVar("SettingsT", bound="MethodSettings")


class ScoringPreset(StrEnum):
    """The preset configurations the factory ships.

    Nine names, written as bare string keys in the preset table and
    restated as literals wherever one was selected — `report.py` chose
    "package_quality_lenient" by literal while the constant meant to name
    it said "package_quality_permissive", a preset that does not exist.
    """

    NIST_COMPLIANCE = "nist_compliance"
    ISO27001_AUDIT = "iso27001_audit"
    DEVOPS_MONITORING = "devops_monitoring"
    SRE_DASHBOARD = "sre_dashboard"
    FINANCIAL_RISK = "financial_risk"
    SAFETY_CRITICAL = "safety_critical"
    PACKAGE_QUALITY_STRICT = "package_quality_strict"
    PACKAGE_QUALITY_BALANCED = "package_quality_balanced"
    PACKAGE_QUALITY_LENIENT = "package_quality_lenient"


class MethodSettings(BaseModel):
    """What one scoring method needs configured.

    Each method declares its own settings in `scoring.settings`; this is
    what they have in common, and what `ScoringConfig` can name. The
    field it lands in was a `dict[str, Any]`, so the settings a method
    needs were declared in one module, dumped to a dict in a second, and
    read back by string key in a third — with a bare `[]`, so a config
    built through the factory's custom-method branch raised `KeyError`
    inside the scoring calculation rather than being rejected when it
    was built.
    """

    model_config = ConfigDict(frozen=True)


class NoSettings(MethodSettings):
    """A method that needs nothing configured.

    The default, because a `ScoringConfig` has to hold something and
    "nothing configured" is a real answer for a custom method.
    """


class ScoringConfig(BaseModel):
    """How one scoring method is configured.

    Attributes:
        method_name: Which method. Declared `str` while the factory
            dispatched on a `ScoringMethodName` member.
        description: Human-readable description.
        max_score: The most this method can award.
        min_score: The least.
        parameters: The method's own settings. `SerializeAsAny` so a
            subclass's fields survive `model_dump`, which is what the
            published `configuration` block is built from.
    """

    method_name: ScoringMethodName | str = Field(
        ..., description="Name of the scoring method"
    )
    description: str = Field(..., description="Human-readable description")

    # Common parameters
    max_score: float = Field(default=100.0, ge=0, description="Maximum possible score")
    min_score: float = Field(default=0.0, ge=0, description="Minimum possible score")

    parameters: SerializeAsAny[MethodSettings] = Field(
        default_factory=NoSettings, description="Method-specific settings"
    )

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    def clamp(self, score: float) -> float:
        """Keep a score inside the range this method can award.

        Args:
            score: What the method's formula came to.

        Returns:
            The score, moved to the nearest end when it lies outside.
        """
        return max(self.min_score, min(self.max_score, score))


class ScoringMethod(ABC):
    """Abstract base class for all scoring methods."""

    def __init__(self, config: ScoringConfig) -> None:
        """Initialize scoring method with configuration.

        Args:
            config: Scoring method configuration
        """
        self.config = config
        self.validate_config()

    def settings_as(self, wanted: type[SettingsT]) -> SettingsT:
        """This method's settings, as the type it needs.

        Each method read its settings out of a `dict[str, Any]` with a
        bare `[]`, so a config built for another method — or for none —
        raised `KeyError` in the middle of a score calculation. The
        mismatch is answered here, once, and named.

        Args:
            wanted: The settings type this method requires.

        Returns:
            The settings.

        Raises:
            ValueError: When the config carries settings of another
                kind, which is what `validate_config` is documented to
                raise.
        """
        settings = self.config.parameters
        if isinstance(settings, wanted):
            return settings
        raise ValueError(
            f"{self.config.method_name} needs {wanted.__name__}, "
            f"but its configuration carries {type(settings).__name__}"
        )

    @abstractmethod
    def calculate_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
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
    def get_method_info(self) -> ScoringMethodInfo:
        """Get information about this scoring method.

        Returns:
            Dictionary with method metadata (name, description, parameters, etc.)
        """
        pass

    def explain_score(
        self,
        violations: ViolationCount,
        base_score: float = 100.0,
        metadata: ScoringMetadata | None = None,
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
    methodology: ScoringMethodInfo | None = Field(default=None)

    def count_of(self, severity: ViolationSeverity) -> int:
        """How many violations of one severity were counted.

        Args:
            severity: The severity to look up.

        Returns:
            Their number, 0 when the explanation doesn't mention it.
        """
        return self.violations_by_severity.get(severity, 0)

    def recommendations(self) -> list[str]:
        """What to improve, the most severe first.

        Returns:
            One sentence per severity that needs work, and one more when
            there are many violations in all.
        """
        advice = []
        if self.count_of(ViolationSeverity.CRITICAL):
            advice.append("🔴 Address critical violations immediately")
        if self.count_of(ViolationSeverity.HIGH):
            advice.append("🟠 Resolve high-severity issues promptly")
        if self.count_of(ViolationSeverity.MEDIUM) > MEDIUM_VIOLATION_LIMIT:
            advice.append("🟡 Reduce medium-severity violation count")
        if self.total_violations > TOTAL_VIOLATION_LIMIT:
            advice.append("📊 Consider systematic quality improvements")
        return advice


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
    calculation_details: ScoringMethodInfo | None = Field(
        default=None, description="Method-specific calculation details"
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
        return cls(
            method_name=explanation.method,
            final_score=explanation.final_score,
            base_score=explanation.base_score,
            score_reduction=explanation.score_reduction,
            total_violations=explanation.total_violations,
            violations_by_severity={
                str(severity): count
                for severity, count in explanation.violations_by_severity.items()
            },
            calculation_details=explanation.methodology,
            quality_level=QualityLevel.for_score(explanation.final_score),
            recommendations=explanation.recommendations(),
        )
