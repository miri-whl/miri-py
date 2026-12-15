"""One result per validation layer.

Split out of `results`, which reached 1081 lines carrying the base
result types, every layer's own result, and the report that gathers
them.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    computed_field,
    field_validator,
)

from ..constants.measurement import (
    UNMEASURED_DIMENSIONS,
    UNMEASURED_QUALITY_DIMENSIONS,
    WEIGHT_ANNOTATIONS,
    WEIGHT_DOCSTRINGS,
    WEIGHT_DOCUMENTATION,
    WEIGHT_PEP8,
    WEIGHT_TESTS,
)
from ..discovery_policy import WheelDiscoverySummary
from ..integrations import ExternalToolResult
from .results import (
    MAX_PERCENTAGE,
    PERCENTAGE_MULTIPLIER,
    ComplianceLevel,
    FoundFile,
    ValidationResult,
)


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
    """Results from SDK quality assessment (Layer 3).

    Scored over the five dimensions it measures. `readme_quality` and
    `example_code_quality` were `80.0` and `70.0`, hardcoded under
    TODOs, weighted at 0.1 and 0.05: eleven and a half points of a
    hundred were a constant and the layer could not score below them.
    The same defect as `BestPracticesResult` at a smaller scale, and
    fixed the same way.

    Attributes:
        code_quality: Five measured code metrics.
        documentation_quality: Docstring coverage, used as a proxy.
            Measured.
        readme_quality: Not measured.
        example_code_quality: Not measured.
        unmeasured: The dimensions this layer does not cover.
    """

    code_quality: CodeQualityMetrics = Field(..., description="Code quality metrics")
    documentation_quality: float = Field(
        0.0, ge=0, le=100, description="Documentation quality score"
    )
    readme_quality: float | None = Field(
        None, ge=0, le=100, description="README quality score (not measured)"
    )
    example_code_quality: float | None = Field(
        None, ge=0, le=100, description="Example code quality score (not measured)"
    )
    unmeasured: tuple[str, ...] = Field(
        default=UNMEASURED_QUALITY_DIMENSIONS,
        description="Dimensions this layer does not measure",
    )

    @property
    def overall_quality_score(self) -> float:
        """The score over the dimensions actually measured.

        Normalised by the measured weights rather than left to sum to
        0.85, which would cap a flawless package at 85 and read as a
        deduction nobody could account for.

        Returns:
            The weighted mean of the five measured dimensions.
        """
        measured = (
            (self.code_quality.docstring_coverage, WEIGHT_DOCSTRINGS),
            (self.code_quality.type_annotation_coverage, WEIGHT_ANNOTATIONS),
            (self.code_quality.pep8_compliance, WEIGHT_PEP8),
            (self.code_quality.test_coverage, WEIGHT_TESTS),
            (self.documentation_quality, WEIGHT_DOCUMENTATION),
        )
        total = sum(weight for _, weight in measured)
        return sum(value * weight for value, weight in measured) / total


class BanditSeverity(StrEnum):
    """Bandit's closed severity vocabulary (lowercased)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNDEFINED = "undefined"


class BanditIssue(BaseModel):
    """One bandit finding, parsed from the tool's JSON output.

    There were two classes of this name — this one and a second in
    `analyzers/findings/documents.py` — and both were live on one call
    path: the security analyzer produced the other, `SecurityAssessment`
    declared this one, and pydantic compares by class identity. An empty
    findings list validated, which is why it never showed locally; the
    first real bandit finding raised "Input should be a valid dictionary
    or instance of BanditIssue" about an instance of BanditIssue. That
    made `miri lint` crash on any machine where bandit is installed and
    reports something.

    This is the survivor because its severity is the closed vocabulary
    rather than a bare lowercased string: an unrecognised severity lands
    in UNDEFINED and is counted, where the other silently matched no
    bucket at all.

    Attributes:
        filename: File the issue was found in.
        line_number: 1-indexed line of the finding.
        test_name: Bandit test that fired (e.g. ``try_except_pass``).
        issue_severity: Bandit severity, normalized to the closed set.
        issue_text: Bandit's human-readable description.
    """

    # `extra="ignore"` comes from the model this absorbed: bandit reports
    # more per finding than is read here, and the field names are
    # bandit's own, so a raw report entry parses itself.
    model_config = ConfigDict(frozen=True, extra="ignore")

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

    #: Absent when no scan ran. It defaulted to `0` with a description
    #: reading "Number of vulnerabilities found", so an unscanned wheel
    #: and a clean one answered the same, and the suggestion list below
    #: stayed quiet either way because `0 > 0` is false.
    vulnerability_count: int | None = Field(
        None, ge=0, description="Vulnerabilities found, or null when no scan ran"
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
    """Performance assessment metrics.

    Only `package_size_mb` is measured. The other three were filled
    with literals carrying a TODO and reported as though they had
    been computed, so they are no longer set here at all: an absent
    number says "not measured", and 85.0 said "measured, and this is
    the answer".

    Attributes:
        package_size_mb: The wheel's size. Measured.
        import_time_ms: Not measured; timing an import needs the
            package executed.
        dependency_count: Not measured; reading `Requires-Dist` off
            the wheel would do it.
        performance_score: Not measured.
    """

    package_size_mb: float = Field(0.0, ge=0, description="Package size in MB")
    import_time_ms: float | None = Field(
        None, ge=0, description="Import time in milliseconds (not measured)"
    )
    dependency_count: int | None = Field(
        None, ge=0, description="Number of dependencies (not measured)"
    )
    performance_score: float | None = Field(
        None, ge=0, le=100, description="Performance score (not measured)"
    )


class BestPracticesResult(ValidationResult):
    """Results from best practices validation (Layer 4).

    Scored over what is measured, which is the security scan alone.
    The score used to be `security * 0.4 + 85.0 * 0.3 + 80.0 * 0.3`,
    where both literals were hardcoded under a TODO. Sixty per cent
    of this layer was therefore a constant: it could not fall below
    49.5 or rise above 89.5 whatever the package was, and it reached
    a reader as a measurement.

    `unmeasured` names the missing dimensions instead of scoring
    them, because a reader cannot tell an uncomputed number from a
    computed one, and this project's whole argument to the standards
    body is that those two deserve different trust.

    Attributes:
        security_assessment: The bandit scan. Measured.
        performance_metrics: Package size, and three fields that are
            not measured.
        maintainability_score: Not measured.
        unmeasured: The dimensions this layer does not cover.
    """

    security_assessment: SecurityAssessment = Field(
        ..., description="Security analysis results"
    )
    performance_metrics: PerformanceMetrics = Field(
        ..., description="Performance analysis results"
    )
    maintainability_score: float | None = Field(
        None, ge=0, le=100, description="Maintainability score (not measured)"
    )
    unmeasured: tuple[str, ...] = Field(
        default=UNMEASURED_DIMENSIONS,
        description="Dimensions this layer does not measure",
    )

    @property
    def overall_best_practices_score(self) -> float:
        """The score over the dimensions actually measured.

        Returns:
            The security score, which is the only one computed.
        """
        return self.security_assessment.security_score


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

    def tool_results(self) -> tuple[ExternalToolResult, ...]:
        """The four tools' records, skipping any not recorded.

        The four-field list was written out here and again in the
        validator's score.

        Returns:
            The recorded results, in report order.
        """
        recorded = (
            self.check_wheel_contents_result,
            self.twine_check_result,
            self.pydistcheck_result,
            self.pyroma_result,
        )
        return tuple(result for result in recorded if result is not None)

    def verdicts(self) -> tuple[ExternalToolResult, ...]:
        """The tools that ran and reached a verdict.

        Returns:
            Those records. A tool that is missing, refused the artifact,
            timed out or could not be launched is not among them.
        """
        return tuple(result for result in self.tool_results() if result.ran())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def verdicts_returned(self) -> int:
        """How many tools reached a verdict; published beside `score`.

        Zero says `score` measured nothing, which the required float
        cannot say by itself.

        Returns:
            The count.
        """
        return len(self.verdicts())

    def measured(self) -> bool:
        """Whether any tool reached a verdict.

        The layer scored 0.0 when none did, and the blend counted that
        at full weight: with none of the four tools installed, or on a
        source directory, which they cannot check, the base score lost
        up to 15 points for a check nobody ran.

        Returns:
            True when at least one tool returned a verdict.
        """
        return bool(self.verdicts())

    def update_tool_counts(self) -> None:
        """Update tool count summaries based on results.

        `tools_failed` counts rejections only. A tool that was available
        but reached no verdict counted as failed here, which is the
        defect `ExternalToolResult.timed_out` describes.
        """
        self.tools_available = sum(1 for r in self.tool_results() if r.available)
        self.tools_passed = sum(1 for r in self.tool_results() if r.succeeded())
        self.tools_failed = sum(1 for r in self.tool_results() if r.failed())

    @property
    def external_tools_passed(self) -> int:
        """Get number of external tools that passed (for compatibility)."""
        self.update_tool_counts()
        return self.tools_passed
