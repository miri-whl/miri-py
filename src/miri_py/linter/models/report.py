"""The report one lint run produces.

`LinterReport` alone was 315 lines of the 1081 `results` had grown to.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Final, cast

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.scoring.base import ViolationCount, ViolationSeverity

from ...constants.validation import CRITICAL_ERROR_PHRASES
from ..layers import ValidationLayer

if TYPE_CHECKING:
    # Typing only: `changelog_validator` imports this package, so a
    # runtime import here would close a cycle.
    from ..validators.changelog_validator import ChangelogValidationResult
from .layers import (
    BestPracticesResult,
    ExternalToolsResult,
    MIRIComplianceResult,
    QualityAssessmentResult,
    StandardWHLResult,
)
from .results import (
    DOCSTRING_COVERAGE_TARGET,
    LAYER_WEIGHT_BEST_PRACTICES,
    LAYER_WEIGHT_CHANGELOG,
    LAYER_WEIGHT_EXTERNAL_TOOLS,
    LAYER_WEIGHT_MIRI_COMPLIANCE,
    LAYER_WEIGHT_QUALITY,
    LAYER_WEIGHT_STANDARD_WHL,
    MAX_SUGGESTIONS,
    MIRI_COMPLIANCE_TARGET,
    NO_VULNERABILITIES,
    TEST_COVERAGE_TARGET,
    ComplianceLevel,
    PackageInfo,
    ValidationResult,
)

# ── Severity by wording ───────────────────────────────────────────────
#
# Every finding arrives carrying a real `RuleSeverity` — one of five
# values the rule itself declares. `record_issues` collapses that into
# `errors` or `warnings`, two `list[str]` fields, and the severity is
# gone. This then tries to reconstruct all five by grepping the message
# text, which its own comment called "a simplified approach".
#
# The consequence is that a finding's severity depends on how its
# message happens to be worded rather than on what the rule declared:
# the same CRITICAL rule counts as CRITICAL when its message says
# "corrupted" and as MINOR when it says "the wheel is unusable".
#
# The tables below are what was there, in the order it tested — the
# needles overlap ("missing readme" is critical, "missing required" is
# high, and a bare "missing" is a minor warning), so order decides. They
# are named rather than corrected: carrying the declared severity
# through `record_issues` instead would move every published score.
# See `test_severity_by_wording` and the audit.

ERROR_PHRASES: Final[tuple[tuple[ViolationSeverity, tuple[str, ...]], ...]] = (
    (ViolationSeverity.CRITICAL, CRITICAL_ERROR_PHRASES),
    (
        ViolationSeverity.HIGH,
        (
            "invalid metadata",
            "missing required",
            "invalid format",
            "compliance failed",
            "structure invalid",
        ),
    ),
    (
        ViolationSeverity.MEDIUM,
        (
            "missing changelog",
            "incomplete",
            "deprecated",
            "quality",
            "coverage",
            "documentation",
        ),
    ),
)
DEFAULT_ERROR_SEVERITY: Final[ViolationSeverity] = ViolationSeverity.MINOR

WARNING_PHRASES: Final[tuple[tuple[ViolationSeverity, tuple[str, ...]], ...]] = (
    (ViolationSeverity.MEDIUM, ("security", "deprecated", "compatibility")),
    (ViolationSeverity.MINOR, ("missing", "incomplete", "format", "style")),
)
DEFAULT_WARNING_SEVERITY: Final[ViolationSeverity] = ViolationSeverity.LOW


def _severity_of(
    text: str,
    phrases: tuple[tuple[ViolationSeverity, tuple[str, ...]], ...],
    default: ViolationSeverity,
) -> ViolationSeverity:
    """The severity a message's wording implies.

    Args:
        text: The error or warning message.
        phrases: Severities and their markers, in the order tested.
        default: What an unrecognised message counts as.

    Returns:
        The first severity whose markers the message carries.
    """
    lowered = text.lower()
    for severity, markers in phrases:
        if any(marker in lowered for marker in markers):
            return severity
    return default


class FailLevel(StrEnum):
    """Minimum finding severity that fails a lint run (`--fail-on`).

    Declared in `cli/commands/lint_cmd.py` beside the `determine_success`
    function that read the report's fields to answer it. The threshold
    grades a report, so the report answers it.
    """

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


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
    external_tools_result: ExternalToolsResult = Field(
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
    changelog_result: ChangelogValidationResult = Field(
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

    def result_for(self, layer: ValidationLayer) -> ValidationResult:
        """This report's result for one layer.

        Both callers reached these fields with
        `getattr(report, layer.attribute)`, which types as `Any` however
        precisely the six fields are declared — so the console read
        `is_valid` and `score` off an unchecked value, and the base
        class that declares both went unused. The lookup belongs here:
        the report owns the six fields.

        The cast is sound because a test asserts every layer attribute
        resolves to a `ValidationResult` subclass, which is a stronger
        guarantee than an isinstance check at each call would give.

        Args:
            layer: The layer to read.

        Returns:
            That layer's result.
        """
        return cast(ValidationResult, getattr(self, layer.attribute))

    def layer_results(self) -> Iterator[tuple[ValidationLayer, ValidationResult]]:
        """Every layer beside its result, in pipeline order.

        Yields:
            Each layer and the result it produced.
        """
        for layer in ValidationLayer:
            yield layer, self.result_for(layer)

    @property
    def is_valid(self) -> bool:
        """Check if overall validation passed.

        Named from `ValidationLayer` rather than spelling the six fields
        out: a seventh layer added to the enum and to this model would
        otherwise be left out of the answer silently.
        """
        return all(result.is_valid for _, result in self.layer_results())

    def passes(self, level: FailLevel) -> bool:
        """Whether this report clears a failure threshold.

        `determine_success` in `lint_cmd` read three of the report's
        fields to answer this — `len(result.errors) == 0`,
        `len(result.warnings) == 0`, `result.is_valid` — with the
        threshold enum declared beside it.

        Args:
            level: The lowest severity that fails the run.

        Returns:
            True when nothing at or above the threshold was found.
        """
        if level is FailLevel.ERROR:
            return self.total_errors == 0
        if level is FailLevel.WARNING:
            return self.total_errors == 0 and self.total_warnings == 0
        return self.is_valid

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
        from miri_framework.scoring.base import ScoringPreset

        from ..scoring import ScoringFactory

        # Use balanced package quality scoring by default
        if scoring_method is None:
            scoring_method = ScoringPreset.PACKAGE_QUALITY_BALANCED

        # Create scoring method instance. The preset test was a literal
        # list of three of the nine shipped presets, so selecting one of
        # the other six fell through to `create_method`, raised for a
        # name that is not a method, and was silently scored as balanced
        # by the fallback below.
        try:
            if ScoringFactory.is_preset(scoring_method):
                scorer = ScoringFactory.create_preset(scoring_method)
            else:
                scorer = ScoringFactory.create_method(scoring_method)
        except ValueError:
            # Fallback to balanced preset if method not found
            scorer = ScoringFactory.create_preset(
                ScoringPreset.PACKAGE_QUALITY_BALANCED
            )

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

        A layer that measured nothing is left out and the remaining
        weights are rescaled to sum to one, so a check nobody ran neither
        costs nor earns. It was counted at full weight: an external-tools
        layer with no tool installed scored 0.0 and took up to 15 points
        off the base. With every layer measured the divisor is 1.0 and
        the result is the weighted sum it always was.

        Returns:
            The base score, 0-100.
        """
        weighted = [
            (result, weight)
            for result, weight in (
                (self.standard_whl_result, LAYER_WEIGHT_STANDARD_WHL),
                (self.external_tools_result, LAYER_WEIGHT_EXTERNAL_TOOLS),
                (self.miri_compliance_result, LAYER_WEIGHT_MIRI_COMPLIANCE),
                (self.quality_assessment_result, LAYER_WEIGHT_QUALITY),
                (self.best_practices_result, LAYER_WEIGHT_BEST_PRACTICES),
                (self.changelog_result, LAYER_WEIGHT_CHANGELOG),
            )
            if result.measured()
        ]
        total_weight = sum(weight for _, weight in weighted)
        return sum(result.score * weight for result, weight in weighted) / total_weight

    def _layer_results(self) -> tuple[ValidationResult, ...]:
        """The five layers whose findings are counted.

        The same five-way concatenation was written twice, once for
        errors and once for warnings.

        Returns:
            The layer results, in report order.
        """
        return (
            self.standard_whl_result,
            self.miri_compliance_result,
            self.quality_assessment_result,
            self.best_practices_result,
            self.changelog_result,
        )

    def _convert_to_violation_count(self) -> ViolationCount:
        """Convert current violation data to ViolationCount format.

        Returns:
            ViolationCount with violations categorized by severity.
        """
        counts: Counter[ViolationSeverity] = Counter()

        for layer in self._layer_results():
            for error in layer.errors:
                counts[_severity_of(error, ERROR_PHRASES, DEFAULT_ERROR_SEVERITY)] += 1
            for warning in layer.warnings:
                counts[
                    _severity_of(warning, WARNING_PHRASES, DEFAULT_WARNING_SEVERITY)
                ] += 1

        return ViolationCount(
            low=counts[ViolationSeverity.LOW],
            minor=counts[ViolationSeverity.MINOR],
            medium=counts[ViolationSeverity.MEDIUM],
            high=counts[ViolationSeverity.HIGH],
            critical=counts[ViolationSeverity.CRITICAL],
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

        # Low priority: Best practices. `is not None` first, because an
        # unscanned wheel now carries no count and `None > 0` raises.
        found = self.best_practices_result.security_assessment.vulnerability_count
        if found is not None and found > NO_VULNERABILITIES:
            suggestions.append("🔒 Address security vulnerabilities")

        return suggestions[:MAX_SUGGESTIONS]
