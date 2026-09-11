"""Shared fixtures for the linter unit tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.layers import ValidationLayer
from miri_py.linter.models.layers import (
    APICoverageResult,
    BestPracticesResult,
    CodeQualityMetrics,
    ExternalToolsResult,
    MIRIComplianceResult,
    MIRIMetadataInfo,
    PerformanceMetrics,
    QualityAssessmentResult,
    SecurityAssessment,
    StandardWHLResult,
)
from miri_py.linter.models.report import ComplianceLevel, LinterReport
from miri_py.linter.models.results import PackageInfo, ValidationResult
from miri_py.linter.validators.changelog_validator import ChangelogValidationResult


@pytest.fixture
def sample_report() -> LinterReport:
    """A report with all six layers passing.

    Built from the models rather than by running the linter: these
    tests are about how the report is addressed, not about what any
    layer decides.
    """
    return LinterReport(
        package_info=PackageInfo(
            name="demo-pkg",
            version="1.0.0",
            path=Path("demo_pkg-1.0.0-py3-none-any.whl"),
            package_type="wheel",
            size_bytes=1024,
        ),
        overall_score=80.0,
        compliance_level=ComplianceLevel.ENHANCED,
        standard_whl_result=StandardWHLResult(
            is_valid=True,
            score=80.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        ),
        external_tools_result=ExternalToolsResult(
            is_valid=True,
            score=80.0,
            package_name="demo-pkg",
            package_version="1.0.0",
            package_type="wheel",
            validation_layer="external_tools",
        ),
        miri_compliance_result=MIRIComplianceResult(
            is_valid=True,
            score=80.0,
            metadata_info=MIRIMetadataInfo(),
            api_coverage=APICoverageResult(),
        ),
        quality_assessment_result=QualityAssessmentResult(
            is_valid=True, score=80.0, code_quality=CodeQualityMetrics()
        ),
        best_practices_result=BestPracticesResult(
            is_valid=True,
            score=80.0,
            security_assessment=SecurityAssessment(),
            performance_metrics=PerformanceMetrics(),
        ),
        changelog_result=ChangelogValidationResult(is_valid=True, score=80.0),
    )


class TestLayerAccess:
    """`LinterReport.result_for` and the invariant it rests on."""

    def test_every_layer_attribute_is_a_validation_result(self) -> None:
        """The cast in `result_for` is sound for all six layers.

        Without this, a layer pointed at a field of some other type
        would be cast to `ValidationResult` and read anyway.
        """
        for layer in ValidationLayer:
            field = LinterReport.model_fields.get(layer.attribute)
            assert field is not None, f"{layer.name} names a field that is gone"
            annotation = field.annotation
            assert annotation is not None
            assert issubclass(annotation, ValidationResult), (
                f"{layer.name} resolves to {annotation!r}, which does not "
                "declare is_valid and score"
            )

    def test_result_for_returns_that_layers_result(
        self, sample_report: LinterReport
    ) -> None:
        """Each layer reads back the field it names."""
        for layer in ValidationLayer:
            assert sample_report.result_for(layer) is getattr(
                sample_report, layer.attribute
            )

    def test_layer_results_covers_every_layer_once(
        self, sample_report: LinterReport
    ) -> None:
        """The walk is over the enum, so a seventh layer joins it."""
        seen = [layer for layer, _ in sample_report.layer_results()]
        assert seen == list(ValidationLayer)

    def test_is_valid_is_derived_from_the_layers(
        self, sample_report: LinterReport
    ) -> None:
        """A single failing layer fails the report.

        `is_valid` spelled all six fields out by hand, so a seventh
        layer would have been left out of the answer silently.
        """
        for layer in ValidationLayer:
            report = sample_report.model_copy(deep=True)
            sample_report.result_for(layer)
            report.result_for(layer).is_valid = False
            assert not report.is_valid, f"{layer.name} did not fail the report"
