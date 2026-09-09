"""Data models for MIRI linter validation results.

This module defines comprehensive Pydantic models for all validation results,
providing type safety and structured data for the linter system.
"""

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    computed_field,
    field_validator,
)

from ..constants.validation import PackageType
from ..discovery_policy import WheelDiscoverySummary
from ..integrations import ExternalToolResult

# A ratio becomes a percentage by this factor, and a percentage does not
# exceed this. Both were written as bare 100 / 100.0 at the sites that
# derived coverage.
PERCENTAGE_MULTIPLIER: Final[float] = 100.0
MAX_PERCENTAGE: Final[float] = 100.0

# Where each improvement suggestion starts being worth making. The test
# coverage target was written twice on adjacent lines — once in the
# comparison, once spelled into the message the reader sees — so the
# advice could disagree with the rule that produced it.
MIRI_COMPLIANCE_TARGET: Final[float] = 75.0
TEST_COVERAGE_TARGET: Final[float] = 80.0
DOCSTRING_COVERAGE_TARGET: Final[float] = 90.0
NO_VULNERABILITIES: Final[int] = 0

# How many suggestions a report carries.
MAX_SUGGESTIONS: Final[int] = 10

if TYPE_CHECKING:
    from ..scoring import ViolationCount
    from ..validators.changelog_validator import ChangelogValidationResult


@runtime_checkable
class ReportableIssue(Protocol):
    """What `record_issues` needs from whatever it is handed.

    It reads a severity and a message and nothing else. A Protocol says
    that, and keeps the models package from importing the rules package
    to name a concrete class.
    """

    @property
    def severity(self) -> str:
        """The issue's severity, as a string or an enum member."""
        ...

    @property
    def message(self) -> str:
        """What to report."""
        ...


class FoundFile(BaseModel):
    """One MIRI metadata file that was located.

    Four keys, built at a single call site and carried as
    `dict[str, dict[str, Any]]`.

    Attributes:
        path: Where the file is.
        description: What the file is for.
        size: Its size in bytes.
        exists: Whether it is present. Always True — the map only holds
            files that were found — and kept because it is published.
    """

    model_config = ConfigDict(extra="allow")

    path: str = Field(default="")
    description: str = Field(default="")
    size: int = Field(default=0, ge=0)
    exists: bool = Field(default=True)


class ComplianceLevel(StrEnum):
    """MIRI compliance levels, each carrying the score it starts at.

    The boundaries were written twice: as bare numbers in an if/elif
    chain, and again as trailing comments on the members (`# 75-90%`).
    Two spellings of one set of numbers, and only one of them ran — a
    comment cannot be wrong loudly.

    Each member owns its floor now, so the band and the name cannot
    drift apart, and `from_percentage` reads the bands rather than
    restating them.

    Attributes:
        floor: The lowest percentage that earns this level.
    """

    floor: float

    def __new__(cls, value: str, floor: float) -> "ComplianceLevel":
        """Build a member carrying its band floor.

        Args:
            value: The level's wire name, unchanged.
            floor: The lowest percentage that earns it.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.floor = floor
        return member

    NONE = ("none", 0.0)
    BASIC = ("basic", 25.0)
    STANDARD = ("standard", 50.0)
    ENHANCED = ("enhanced", 75.0)
    EXEMPLARY = ("exemplary", 90.0)

    @classmethod
    def from_percentage(cls, percentage: float) -> "ComplianceLevel":
        """The level a score earns.

        Args:
            percentage: Score from 0-100.

        Returns:
            The highest level whose floor the score reaches, or NONE
            when it reaches none of them.
        """
        for level in LEVELS_BY_FLOOR_DESCENDING:
            if percentage >= level.floor:
                return level
        return cls.NONE


class ValidationProfile(BaseModel):
    """Validation profile defining rules and criteria for validation."""

    name: str = Field(..., description="Profile name")
    description: str = Field(..., description="Profile description")
    version: str = Field(..., description="Profile version")
    applies_to: list[str] = Field(
        ..., description="Package types this profile applies to"
    )
    rule_codes: list[str] = Field(
        default_factory=list, description="Specific rule codes to include"
    )
    categories: list[str] = Field(
        default_factory=list, description="Rule categories to include"
    )
    tags: list[str] = Field(default_factory=list, description="Rule tags to include")
    target_score: float | None = Field(None, description="Target validation score")


# Severities that make an issue an error rather than a warning. Was a
# bare list literal repeated in six copies of the same loop.
# Weight of each validation layer in the pre-penalty base score. They
# sum to 1.0, which `test_layer_weights_sum_to_one` holds them to — a set
# that does not is not a weighted mean, and the resulting "score out of
# 100" would silently stop being one.
LAYER_WEIGHT_STANDARD_WHL: Final[float] = 0.15
LAYER_WEIGHT_EXTERNAL_TOOLS: Final[float] = 0.15
LAYER_WEIGHT_MIRI_COMPLIANCE: Final[float] = 0.25
LAYER_WEIGHT_QUALITY: Final[float] = 0.20
LAYER_WEIGHT_BEST_PRACTICES: Final[float] = 0.15
LAYER_WEIGHT_CHANGELOG: Final[float] = 0.10

LAYER_WEIGHTS: Final[tuple[float, ...]] = (
    LAYER_WEIGHT_STANDARD_WHL,
    LAYER_WEIGHT_EXTERNAL_TOOLS,
    LAYER_WEIGHT_MIRI_COMPLIANCE,
    LAYER_WEIGHT_QUALITY,
    LAYER_WEIGHT_BEST_PRACTICES,
    LAYER_WEIGHT_CHANGELOG,
)

ERROR_SEVERITIES: Final[frozenset[str]] = frozenset({"critical", "error"})

# How a critical error announces itself inside a message string. Was a
# bare literal in a comprehension at one call site.
CRITICAL_MARKER: Final[str] = "CRITICAL"


class ValidationResult(BaseModel):
    """Base validation result model."""

    is_valid: bool = Field(..., description="Whether validation passed")
    score: float = Field(..., ge=0, le=100, description="Validation score (0-100)")
    errors: list[str] = Field(default_factory=list, description="Validation errors")
    warnings: list[str] = Field(default_factory=list, description="Validation warnings")
    suggestions: list[str] = Field(
        default_factory=list, description="Improvement suggestions"
    )
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict, description="Additional metadata"
    )

    @property
    def has_issues(self) -> bool:
        """Check if there are any errors or warnings."""
        return bool(self.errors or self.warnings)

    def add_error(self, message: str) -> None:
        """Add an error message and mark as invalid."""
        self.errors.append(message)
        self.is_valid = False

    def add_warning(self, message: str) -> None:
        """Add a warning message."""
        self.warnings.append(message)

    def add_suggestion(self, message: str) -> None:
        """Add an improvement suggestion."""
        self.suggestions.append(message)

    def error_messages(self) -> tuple[str, ...]:
        """This result's errors, for a caller that renders them.

        Returns a tuple, which is the point. A caller handed the list
        can append to it — and callers did, at twelve sites, until
        `record_issues` took that back. Handing out an immutable copy
        makes the reach-through impossible rather than discouraged, and
        leaves the representation free to change without breaking anyone.

        Returns:
            The error messages, in the order recorded.
        """
        return tuple(self.errors)

    def warning_messages(self) -> tuple[str, ...]:
        """This result's warnings, for a caller that renders them.

        Returns:
            The warning messages, in the order recorded.
        """
        return tuple(self.warnings)

    def absorb(self, other: "ValidationResult") -> None:
        """Fold another result's messages into this one.

        Merging was done by three `extend` calls from outside — one per
        collection — which is three chances to forget the third. It had
        already happened: one merge site folds errors, warnings AND
        suggestions, the other folds only errors and warnings, so a
        sub-validator's suggestions were being dropped depending on which
        merge ran.

        Whether that omission was deliberate is not recoverable from the
        code, so this method takes all three and the caller no longer
        chooses. If a caller ever needs to merge selectively, that is a
        named argument here rather than a partial copy of the loop.

        Args:
            other: The sub-validator's result to fold in.
        """
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.suggestions.extend(other.suggestions)

    def has_critical_errors(self) -> bool:
        """Whether any recorded error is marked critical.

        Was a comprehension over this object's `errors` written at the
        call site, with "CRITICAL" as a bare literal inside it. The
        marker is this type's business — a caller that spells it
        differently gets a silently wrong answer, and nothing would say
        so.

        Returns:
            True when at least one error carries the critical marker.
        """
        return any(CRITICAL_MARKER in message.upper() for message in self.errors)

    def record_issues(
        self, issues: Iterable[ReportableIssue], *, invalidates_on_error: bool = True
    ) -> None:
        """Fold a validator's issues into this layer's result.

        `add_error` and `add_warning` already existed and were bypassed
        at twelve call sites, which hand-rolled the same severity sort
        into `errors.append` / `warnings.append`. A method nobody routes
        through protects nothing: four of those copies set `is_valid`
        alongside the append and two did not, so two layers silently
        stopped being invalidated by their own errors.

        That divergence is preserved rather than corrected here — see
        `invalidates_on_error`. Changing which layers invalidate would
        move scores, and a refactor is the wrong place to do it.

        Args:
            issues: The validator's issues. Each carries a severity
                and a message; `ReportableIssue` names exactly those
                two, which is all this loop reads.
            invalidates_on_error: Whether an error marks the layer
                invalid. True is the behaviour `add_error` documents;
                False preserves the two layers that never did it.
        """
        for issue in issues:
            # `RuleSeverity` is a StrEnum, so a member *is* a str and the
            # `.value` branch this used to carry could never run. The
            # comment on the parameter said severity "may be a string or
            # an enum"; for a StrEnum those are the same thing.
            severity = str(issue.severity)
            if severity in ERROR_SEVERITIES:
                if invalidates_on_error:
                    self.add_error(issue.message)
                else:
                    self.errors.append(issue.message)
            else:
                self.add_warning(issue.message)


class PackageInfo(BaseModel):
    """Information about the package being validated."""

    name: str = Field(..., description="Package name")
    version: str = Field(..., description="Package version")
    path: Path = Field(..., description="Path to package file or directory")
    package_type: PackageType = Field(..., description="What kind of thing this is")
    size_bytes: int = Field(..., ge=0, description="Package size in bytes")
    created_at: datetime | None = Field(None, description="Package creation time")

    @property
    def is_wheel(self) -> bool:
        """Whether this is a built wheel.

        Callers compared `package_type == "wheel"` at the call site. A
        classification spelled at call sites is eventually spelled
        differently at call sites — which is how the detector and the
        rules came to disagree about what "installed" is called.

        Returns:
            True for a wheel.
        """
        return self.package_type is PackageType.WHEEL

    @property
    def is_source(self) -> bool:
        """Whether this is a source tree.

        Returns:
            True for a source checkout.
        """
        return self.package_type is PackageType.SOURCE

    @property
    def is_installed(self) -> bool:
        """Whether this is an installed distribution.

        Returns:
            True for a package found in site-packages.
        """
        return self.package_type is PackageType.INSTALLED

    def matches(self, applies_to: list[str]) -> bool:
        """Whether a rule declaring `applies_to` covers this package.

        The one place the two vocabularies meet. It was
        `if package_info.package_type not in rule.applies_to` at the call
        site, comparing a detector string against a rule-definition
        string with nothing holding them to the same spelling.

        Args:
            applies_to: The rule's declared package kinds.

        Returns:
            True when the rule applies.
        """
        return self.package_type.value in applies_to

    model_config = ConfigDict(arbitrary_types_allowed=True)


class StandardWHLResult(ValidationResult):
    """Results from standard WHL validation (Layer 1)."""

    wheel_structure_valid: bool = Field(
        ..., description="Wheel file structure is valid"
    )
    metadata_complete: bool = Field(..., description="Required metadata is complete")
    dependencies_valid: bool = Field(
        ..., description="Dependencies are properly specified"
    )
    platform_compatible: bool = Field(..., description="Platform tags are appropriate")

    # External tool results
    check_wheel_contents_result: ExternalToolResult | None = Field(
        None, description="check-wheel-contents output"
    )
    twine_check_result: ExternalToolResult | None = Field(
        None, description="twine check output"
    )
    pydistcheck_result: ExternalToolResult | None = Field(
        None, description="pydistcheck output"
    )
    pyroma_result: ExternalToolResult | None = Field(None, description="pyroma output")

    # Wheel discovery information
    wheel_source: str | None = Field(
        None, description="How wheel was obtained (cache/downloaded/provided)"
    )
    wheel_discovery_result: WheelDiscoverySummary | None = Field(
        None, description="Wheel discovery result details"
    )

    @property
    def external_tools_passed(self) -> int:
        """Count of external tools that passed validation."""
        tools = [
            self.check_wheel_contents_result,
            self.twine_check_result,
            self.pydistcheck_result,
            self.pyroma_result,
        ]
        return sum(1 for tool in tools if tool is not None and bool(tool.passed))


# The levels, highest floor first — the order `from_percentage` asks in.
LEVELS_BY_FLOOR_DESCENDING: Final[tuple[ComplianceLevel, ...]] = tuple(
    sorted(ComplianceLevel, key=lambda level: level.floor, reverse=True)
)


class MIRIMetadataInfo(BaseModel):
    """Information about MIRI metadata files."""

    found_files: dict[str, FoundFile] = Field(
        default_factory=dict, description="Found MIRI files"
    )
    missing_files: list[str] = Field(
        default_factory=list, description="Missing MIRI files"
    )
    completeness_score: float = Field(
        0.0, ge=0, le=1, description="Completeness ratio (0-1)"
    )

    @property
    def has_manifest(self) -> bool:
        """Check if sdk-manifest.json is present."""
        return "sdk-manifest.json" in self.found_files

    @property
    def has_patterns(self) -> bool:
        """Check if usage-patterns.json is present."""
        return "usage-patterns.json" in self.found_files


class APICoverageResult(BaseModel):
    """Results from API coverage analysis.

    `coverage_percentage` was a third stored field alongside the two
    counts it is computed from, and `miri_compliance` did that division
    itself after assigning both. Nothing kept the three consistent: the
    model had no `validate_assignment`, so the declared `le=100` never
    ran on assignment either. It is derived here, so a stale or
    contradictory percentage cannot be represented.

    Attributes:
        total_endpoints: API endpoints found in the source.
        documented_endpoints: How many of them the manifest documents.
        missing_endpoints: The undocumented ones, by name.
        quality_score: Documentation quality. Still a placeholder that
            mirrors capped coverage — see `_analyze_api_coverage`.
    """

    total_endpoints: int = Field(default=0, ge=0)
    documented_endpoints: int = Field(default=0, ge=0)
    missing_endpoints: list[str] = Field(default_factory=list)
    quality_score: float = Field(default=0.0, ge=0, le=100)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def coverage_percentage(self) -> float:
        """How much of the API surface is documented.

        Returns:
            Documented endpoints as a percentage of the total, or 0.0
            when nothing was found. Not capped: a manifest listing more
            endpoints than the source has exceeds 100, which is a real
            signal and was what the caller's `min` guarded against.
        """
        if self.total_endpoints <= 0:
            return 0.0
        return (
            self.documented_endpoints / self.total_endpoints
        ) * PERCENTAGE_MULTIPLIER

    def capped_coverage(self) -> float:
        """Coverage clamped to the range a percentage may report.

        Returns:
            `coverage_percentage`, never above 100.
        """
        return min(self.coverage_percentage, MAX_PERCENTAGE)


class MIRIComplianceResult(ValidationResult):
    """Results from MIRI Standard compliance validation (Layer 2)."""

    metadata_info: MIRIMetadataInfo = Field(..., description="MIRI metadata analysis")
    schema_validation_passed: bool = Field(
        False, description="All schemas validate successfully"
    )
    api_coverage: APICoverageResult = Field(
        ..., description="API documentation coverage"
    )
    example_quality_score: float = Field(
        0.0, ge=0, le=100, description="Code example quality score"
    )
    cross_file_consistency: bool = Field(False, description="MIRI files are consistent")

    @property
    def compliance_level(self) -> ComplianceLevel:
        """Determine MIRI compliance level."""
        return ComplianceLevel.from_percentage(self.score)


class CodeQualityMetrics(BaseModel):
    """Code quality assessment metrics."""

    docstring_coverage: float = Field(
        0.0, ge=0, le=100, description="Docstring coverage percentage"
    )
    type_annotation_coverage: float = Field(
        0.0, ge=0, le=100, description="Type annotation coverage"
    )
    complexity_score: float = Field(
        0.0, ge=0, le=100, description="Code complexity score (lower is better)"
    )
    pep8_compliance: float = Field(
        0.0, ge=0, le=100, description="PEP 8 compliance percentage"
    )
    test_coverage: float = Field(
        0.0, ge=0, le=100, description="Test coverage percentage"
    )


class QualityAssessmentResult(ValidationResult):
    """Results from SDK quality assessment (Layer 3)."""

    code_quality: CodeQualityMetrics = Field(..., description="Code quality metrics")
    documentation_quality: float = Field(
        0.0, ge=0, le=100, description="Documentation quality score"
    )
    readme_quality: float = Field(0.0, ge=0, le=100, description="README quality score")
    example_code_quality: float = Field(
        0.0, ge=0, le=100, description="Example code quality score"
    )

    @property
    def overall_quality_score(self) -> float:
        """Calculate overall quality score."""
        return (
            self.code_quality.docstring_coverage * 0.2
            + self.code_quality.type_annotation_coverage * 0.15
            + self.code_quality.pep8_compliance * 0.15
            + self.code_quality.test_coverage * 0.2
            + self.documentation_quality * 0.15
            + self.readme_quality * 0.1
            + self.example_code_quality * 0.05
        )


class BanditSeverity(StrEnum):
    """Bandit's closed severity vocabulary (lowercased)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNDEFINED = "undefined"


class BanditIssue(BaseModel):
    """One bandit finding, parsed from the tool's JSON output.

    Attributes:
        filename: File the issue was found in.
        line_number: 1-indexed line of the finding.
        test_name: Bandit test that fired (e.g. ``try_except_pass``).
        issue_severity: Bandit severity, normalized to the closed set.
        issue_text: Bandit's human-readable description.
    """

    model_config = ConfigDict(frozen=True)

    filename: str = Field(default="")
    line_number: int = Field(default=0, ge=0)
    test_name: str = Field(default="")
    issue_severity: BanditSeverity = Field(default=BanditSeverity.UNDEFINED)
    issue_text: str = Field(default="")

    @field_validator("issue_severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: JsonValue) -> JsonValue:
        """Map unknown or empty tool severities to UNDEFINED.

        Args:
            value: The raw severity from bandit's JSON output.

        Returns:
            A member value of BanditSeverity.
        """
        if isinstance(value, str) and value.lower() in set(BanditSeverity):
            return value.lower()
        return BanditSeverity.UNDEFINED


class SecurityAssessment(BaseModel):
    """Security assessment results."""

    vulnerability_count: int = Field(
        0, ge=0, description="Number of vulnerabilities found"
    )
    security_score: float = Field(
        100.0, ge=0, le=100, description="Security score (higher is better)"
    )
    bandit_issues: list[BanditIssue] = Field(
        default_factory=list, description="Bandit security issues"
    )
    dependency_vulnerabilities: list[str] = Field(
        default_factory=list, description="Dependency vulnerabilities"
    )


class PerformanceMetrics(BaseModel):
    """Performance assessment metrics."""

    package_size_mb: float = Field(0.0, ge=0, description="Package size in MB")
    import_time_ms: float | None = Field(
        None, ge=0, description="Import time in milliseconds"
    )
    dependency_count: int = Field(0, ge=0, description="Number of dependencies")
    performance_score: float = Field(
        100.0, ge=0, le=100, description="Performance score"
    )


class BestPracticesResult(ValidationResult):
    """Results from best practices validation (Layer 4)."""

    security_assessment: SecurityAssessment = Field(
        ..., description="Security analysis results"
    )
    performance_metrics: PerformanceMetrics = Field(
        ..., description="Performance analysis results"
    )
    maintainability_score: float = Field(
        0.0, ge=0, le=100, description="Maintainability score"
    )

    @property
    def overall_best_practices_score(self) -> float:
        """Calculate overall best practices score."""
        return (
            self.security_assessment.security_score * 0.4
            + self.performance_metrics.performance_score * 0.3
            + self.maintainability_score * 0.3
        )


# Import the actual ChangelogValidationResult from the validator


class LinterReport(BaseModel):
    """Complete MIRI linter validation report."""

    package_info: PackageInfo = Field(..., description="Package information")
    timestamp: datetime = Field(
        default_factory=datetime.now, description="Report generation timestamp"
    )
    overall_score: float = Field(
        ..., ge=0, le=100, description="Overall validation score"
    )
    compliance_level: ComplianceLevel = Field(..., description="MIRI compliance level")

    # Layer results
    standard_whl_result: StandardWHLResult = Field(
        ..., description="Standard WHL validation results"
    )
    external_tools_result: "ExternalToolsResult" = Field(
        ..., description="External tools validation results"
    )
    miri_compliance_result: MIRIComplianceResult = Field(
        ..., description="MIRI compliance results"
    )
    quality_assessment_result: QualityAssessmentResult = Field(
        ..., description="Quality assessment results"
    )
    best_practices_result: BestPracticesResult = Field(
        ..., description="Best practices results"
    )
    changelog_result: "ChangelogValidationResult" = Field(
        ..., description="Changelog validation results"
    )

    # Report metadata
    validation_timestamp: datetime = Field(
        default_factory=datetime.now, description="Validation timestamp"
    )
    linter_version: str = Field("1.0.0", description="MIRI linter version")
    improvement_suggestions: list[str] = Field(
        default_factory=list, description="Prioritized improvement suggestions"
    )

    model_config = ConfigDict(arbitrary_types_allowed=True)

    @property
    def is_valid(self) -> bool:
        """Check if overall validation passed."""
        return (
            self.standard_whl_result.is_valid
            and self.external_tools_result.is_valid
            and self.miri_compliance_result.is_valid
            and self.quality_assessment_result.is_valid
            and self.best_practices_result.is_valid
            and self.changelog_result.is_valid
        )

    @property
    def total_errors(self) -> int:
        """Count total errors across all layers."""
        return (
            len(self.standard_whl_result.errors)
            + len(self.external_tools_result.errors)
            + len(self.miri_compliance_result.errors)
            + len(self.quality_assessment_result.errors)
            + len(self.best_practices_result.errors)
            + len(self.changelog_result.errors)
        )

    @property
    def total_warnings(self) -> int:
        """Count total warnings across all layers."""
        return (
            len(self.standard_whl_result.warnings)
            + len(self.external_tools_result.warnings)
            + len(self.miri_compliance_result.warnings)
            + len(self.quality_assessment_result.warnings)
            + len(self.best_practices_result.warnings)
            + len(self.changelog_result.warnings)
        )

    @property
    def errors(self) -> list[str]:
        """Get all errors across all layers."""
        all_errors = []
        all_errors.extend(self.standard_whl_result.errors)
        all_errors.extend(self.external_tools_result.errors)
        all_errors.extend(self.miri_compliance_result.errors)
        all_errors.extend(self.quality_assessment_result.errors)
        all_errors.extend(self.best_practices_result.errors)
        all_errors.extend(self.changelog_result.errors)
        return all_errors

    @property
    def warnings(self) -> list[str]:
        """Get all warnings across all layers."""
        all_warnings = []
        all_warnings.extend(self.standard_whl_result.warnings)
        all_warnings.extend(self.external_tools_result.warnings)
        all_warnings.extend(self.miri_compliance_result.warnings)
        all_warnings.extend(self.quality_assessment_result.warnings)
        all_warnings.extend(self.best_practices_result.warnings)
        all_warnings.extend(self.changelog_result.warnings)
        return all_warnings

    @property
    def suggestions(self) -> list[str]:
        """Get all suggestions across all layers."""
        all_suggestions = []
        all_suggestions.extend(self.standard_whl_result.suggestions)
        all_suggestions.extend(self.external_tools_result.suggestions)
        all_suggestions.extend(self.miri_compliance_result.suggestions)
        all_suggestions.extend(self.quality_assessment_result.suggestions)
        all_suggestions.extend(self.best_practices_result.suggestions)
        all_suggestions.extend(self.changelog_result.suggestions)
        return all_suggestions

    def calculate_overall_score(self, scoring_method: str | None = None) -> float:
        """Calculate overall score using configurable scoring methodology.

        Args:
            scoring_method: Name of scoring method to use (default: "package_quality_balanced")

        Returns:
            Calculated overall score (0-100)
        """
        from ..scoring import ScoringFactory

        # Use balanced package quality scoring by default
        if scoring_method is None:
            scoring_method = "package_quality_balanced"

        # Create scoring method instance
        try:
            if scoring_method in [
                "package_quality_strict",
                "package_quality_balanced",
                "package_quality_lenient",
            ]:
                scorer = ScoringFactory.create_preset(scoring_method)
            else:
                scorer = ScoringFactory.create_method(scoring_method)
        except ValueError:
            # Fallback to balanced preset if method not found
            scorer = ScoringFactory.create_preset("package_quality_balanced")

        # Convert violations to the new format
        violations = self._convert_to_violation_count()

        # Calculate final score using the selected method
        return scorer.calculate_score(violations, self.base_score())

    def base_score(self) -> float:
        """The weighted mean of the six layer scores, before penalties.

        The weights were inline literals here, and a test restated them
        with the pre-changelog five-layer set — 0.20/0.20/0.30/0.20/0.10
        — which had been wrong since the changelog layer landed. It
        never surfaced because that test guarded on a wheel fixture that
        does not exist and so had never run. One copy, named, is what
        stops the next such drift.

        Returns:
            The base score, 0-100.
        """
        return (
            self.standard_whl_result.score * LAYER_WEIGHT_STANDARD_WHL
            + self.external_tools_result.score * LAYER_WEIGHT_EXTERNAL_TOOLS
            + self.miri_compliance_result.score * LAYER_WEIGHT_MIRI_COMPLIANCE
            + self.quality_assessment_result.score * LAYER_WEIGHT_QUALITY
            + self.best_practices_result.score * LAYER_WEIGHT_BEST_PRACTICES
            + self.changelog_result.score * LAYER_WEIGHT_CHANGELOG
        )

    def _convert_to_violation_count(self) -> "ViolationCount":
        """Convert current violation data to ViolationCount format.

        Returns:
            ViolationCount with violations categorized by severity
        """
        from ..scoring import ViolationCount

        # Analyze violations and categorize by severity
        critical_count = 0
        high_count = 0
        medium_count = 0
        minor_count = 0
        low_count = 0

        # Categorize errors by content (this is a simplified approach)
        all_errors = (
            self.standard_whl_result.errors
            + self.miri_compliance_result.errors
            + self.quality_assessment_result.errors
            + self.best_practices_result.errors
            + self.changelog_result.errors
        )

        for error in all_errors:
            error_lower = error.lower()

            # Critical: Security vulnerabilities, missing essential files
            if any(
                critical in error_lower
                for critical in [
                    "security vulnerability",
                    "missing readme",
                    "missing license",
                    "missing __init__",
                    "corrupted",
                    "invalid wheel",
                ]
            ):
                critical_count += 1

            # High: Important compliance issues
            elif any(
                high in error_lower
                for high in [
                    "invalid metadata",
                    "missing required",
                    "invalid format",
                    "compliance failed",
                    "structure invalid",
                ]
            ):
                high_count += 1

            # Medium: Moderate quality issues
            elif any(
                medium in error_lower
                for medium in [
                    "missing changelog",
                    "incomplete",
                    "deprecated",
                    "quality",
                    "coverage",
                    "documentation",
                ]
            ):
                medium_count += 1

            # Default to minor for other errors
            else:
                minor_count += 1

        # Categorize warnings (generally lower severity)
        all_warnings = (
            self.standard_whl_result.warnings
            + self.miri_compliance_result.warnings
            + self.quality_assessment_result.warnings
            + self.best_practices_result.warnings
            + self.changelog_result.warnings
        )

        for warning in all_warnings:
            warning_lower = warning.lower()

            # Medium: Important warnings
            if any(
                medium in warning_lower
                for medium in ["security", "deprecated", "compatibility"]
            ):
                medium_count += 1

            # Minor: Standard warnings
            elif any(
                minor in warning_lower
                for minor in ["missing", "incomplete", "format", "style"]
            ):
                minor_count += 1

            # Low: Informational warnings
            else:
                low_count += 1

        return ViolationCount(
            low=low_count,
            minor=minor_count,
            medium=medium_count,
            high=high_count,
            critical=critical_count,
        )

    def generate_improvement_suggestions(self) -> list[str]:
        """Generate prioritized improvement suggestions.

        Returns:
            List of actionable improvement suggestions
        """
        suggestions = []

        # High priority: Standard WHL issues
        if not self.standard_whl_result.is_valid:
            suggestions.extend(
                [f"🔴 CRITICAL: {error}" for error in self.standard_whl_result.errors]
            )

        # High priority: MIRI compliance gaps
        if self.miri_compliance_result.score < MIRI_COMPLIANCE_TARGET:
            if not self.miri_compliance_result.metadata_info.has_manifest:
                suggestions.append("📋 Add sdk-manifest.json to document API surface")
            if not self.miri_compliance_result.metadata_info.has_patterns:
                suggestions.append("📋 Add usage-patterns.json with code examples")

        # Medium priority: Quality improvements
        if self.quality_assessment_result.code_quality.test_coverage < (
            TEST_COVERAGE_TARGET
        ):
            suggestions.append(
                f"🧪 Increase test coverage to {TEST_COVERAGE_TARGET:.0f}%+ "
                f"for better reliability"
            )

        if self.quality_assessment_result.code_quality.docstring_coverage < (
            DOCSTRING_COVERAGE_TARGET
        ):
            suggestions.append("📝 Add docstrings to improve API documentation")

        # Low priority: Best practices
        if (
            self.best_practices_result.security_assessment.vulnerability_count
            > NO_VULNERABILITIES
        ):
            suggestions.append("🔒 Address security vulnerabilities")

        return suggestions[:MAX_SUGGESTIONS]


class ExternalToolsResult(ValidationResult):
    """Result from external tools validation.

    This contains results from industry-standard external tools that validate
    wheel files against packaging standards and best practices.
    """

    package_name: str = Field(..., description="Name of the validated package")
    package_version: str = Field(..., description="Version of the validated package")
    package_type: str = Field(
        ..., description="Type of package (wheel, source, installed)"
    )
    validation_layer: str = Field(..., description="Validation layer name")

    # External tool results
    check_wheel_contents_result: ExternalToolResult | None = Field(
        None, description="check-wheel-contents validation result"
    )
    twine_check_result: ExternalToolResult | None = Field(
        None, description="twine check validation result"
    )
    pydistcheck_result: ExternalToolResult | None = Field(
        None, description="pydistcheck validation result"
    )
    pyroma_result: ExternalToolResult | None = Field(
        None, description="pyroma validation result"
    )

    # Summary metrics
    tools_available: int = Field(0, description="Number of available tools")
    tools_passed: int = Field(0, description="Number of tools that passed")
    tools_failed: int = Field(0, description="Number of tools that failed")

    def update_tool_counts(self) -> None:
        """Update tool count summaries based on results."""
        tool_results = [
            self.check_wheel_contents_result,
            self.twine_check_result,
            self.pydistcheck_result,
            self.pyroma_result,
        ]

        self.tools_available = 0
        self.tools_passed = 0
        self.tools_failed = 0

        for result in tool_results:
            if result is not None and result.available:
                self.tools_available += 1
                if result.passed:
                    self.tools_passed += 1
                else:
                    self.tools_failed += 1

    @property
    def external_tools_passed(self) -> int:
        """Get number of external tools that passed (for compatibility)."""
        self.update_tool_counts()
        return self.tools_passed


# NOTE: LinterReport.model_rebuild() runs at the bottom of
# validators/changelog_validator.py — the module that defines
# ChangelogValidationResult, and so the only one whose namespace can
# resolve the forward reference below.
