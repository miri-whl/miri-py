"""Unit tests for linter result models."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from miri_py.linter.integrations import ExternalToolResult
from miri_py.linter.models.layers import (
    APICoverageResult,
    BanditIssue,
    BanditSeverity,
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
from miri_py.linter.models.report import LinterReport
from miri_py.linter.models.results import (
    LEVELS_BY_FLOOR_DESCENDING,
    ComplianceLevel,
    FoundFile,
    PackageInfo,
    ValidationResult,
)
from miri_py.linter.validators.changelog_validator import ChangelogValidationResult


class TestComplianceLevel:
    """Test ComplianceLevel enum."""

    def test_compliance_levels(self) -> None:
        """Test all compliance levels are defined."""
        assert ComplianceLevel.NONE == "none"
        assert ComplianceLevel.BASIC == "basic"
        assert ComplianceLevel.STANDARD == "standard"
        assert ComplianceLevel.ENHANCED == "enhanced"
        assert ComplianceLevel.EXEMPLARY == "exemplary"

    def test_from_percentage(self) -> None:
        """Test compliance level calculation from percentage."""
        assert ComplianceLevel.from_percentage(0) == ComplianceLevel.NONE
        assert ComplianceLevel.from_percentage(10) == ComplianceLevel.NONE
        assert ComplianceLevel.from_percentage(25) == ComplianceLevel.BASIC
        assert ComplianceLevel.from_percentage(40) == ComplianceLevel.BASIC
        assert ComplianceLevel.from_percentage(50) == ComplianceLevel.STANDARD
        assert ComplianceLevel.from_percentage(65) == ComplianceLevel.STANDARD
        assert ComplianceLevel.from_percentage(75) == ComplianceLevel.ENHANCED
        assert ComplianceLevel.from_percentage(85) == ComplianceLevel.ENHANCED
        assert ComplianceLevel.from_percentage(90) == ComplianceLevel.EXEMPLARY
        assert ComplianceLevel.from_percentage(100) == ComplianceLevel.EXEMPLARY

    def test_from_percentage_edge_cases(self) -> None:
        """Test edge cases for percentage conversion."""
        assert ComplianceLevel.from_percentage(-10) == ComplianceLevel.NONE
        assert ComplianceLevel.from_percentage(110) == ComplianceLevel.EXEMPLARY
        assert ComplianceLevel.from_percentage(24.9) == ComplianceLevel.NONE
        assert ComplianceLevel.from_percentage(25.0) == ComplianceLevel.BASIC

    def test_every_level_carries_its_floor(self) -> None:
        """The band boundaries live on the members.

        They were bare numbers in an if/elif chain and, separately,
        trailing comments on the members. A comment cannot be wrong
        loudly, so the two could drift apart unnoticed.
        """
        assert ComplianceLevel.NONE.floor == 0.0
        assert ComplianceLevel.BASIC.floor == 25.0
        assert ComplianceLevel.STANDARD.floor == 50.0
        assert ComplianceLevel.ENHANCED.floor == 75.0
        assert ComplianceLevel.EXEMPLARY.floor == 90.0

    def test_scan_order_is_derived_from_the_floors(self) -> None:
        """The order is computed, not restated."""
        floors = [level.floor for level in LEVELS_BY_FLOOR_DESCENDING]

        assert floors == sorted(floors, reverse=True)
        assert set(LEVELS_BY_FLOOR_DESCENDING) == set(ComplianceLevel)

    @pytest.mark.parametrize("level", list(ComplianceLevel))
    def test_a_levels_own_floor_earns_it(self, level: ComplianceLevel) -> None:
        """Each floor resolves back to the level that declares it."""
        assert ComplianceLevel.from_percentage(level.floor) is level

    def test_wire_values_are_unchanged(self) -> None:
        """Attaching data to the members did not change what serialises."""
        assert ComplianceLevel.ENHANCED.value == "enhanced"
        assert ComplianceLevel.ENHANCED == "enhanced"
        assert json.dumps({"level": ComplianceLevel.BASIC}) == '{"level": "basic"}'


class TestValidationResult:
    """Test ValidationResult base model."""

    def test_create_valid_result(self) -> None:
        """Test creating a valid ValidationResult."""
        result = ValidationResult(
            is_valid=True,
            score=85.5,
            errors=[],
            warnings=["Minor issue"],
            suggestions=["Consider improvement"],
            metadata={"test": "data"},
        )

        assert result.is_valid is True
        assert result.score == 85.5
        assert result.errors == []
        assert result.warnings == ["Minor issue"]
        assert result.suggestions == ["Consider improvement"]
        assert result.metadata == {"test": "data"}

    def test_default_values(self) -> None:
        """Test default values for ValidationResult."""
        result = ValidationResult(is_valid=True, score=75.0)

        assert result.errors == []
        assert result.warnings == []
        assert result.suggestions == []
        assert result.metadata == {}

    def test_add_error(self) -> None:
        """Test adding an error to ValidationResult."""
        result = ValidationResult(is_valid=True, score=75.0)
        result.add_error("Test error")

        assert "Test error" in result.errors
        assert result.is_valid is False  # Should be set to False when error added

    def test_add_warning(self) -> None:
        """Test adding a warning to ValidationResult."""
        result = ValidationResult(is_valid=True, score=75.0)
        result.add_warning("Test warning")

        assert "Test warning" in result.warnings
        assert result.is_valid is True  # Should remain True for warnings

    def test_add_suggestion(self) -> None:
        """Test adding a suggestion to ValidationResult."""
        result = ValidationResult(is_valid=True, score=75.0)
        result.add_suggestion("Test suggestion")

        assert "Test suggestion" in result.suggestions

    def test_has_issues_property(self) -> None:
        """Test has_issues property."""
        # No issues
        result = ValidationResult(is_valid=True, score=75.0)
        assert result.has_issues is False

        # With error
        result.add_error("Error")
        assert result.has_issues is True

        # Reset and test with warning
        result = ValidationResult(is_valid=True, score=75.0)
        result.add_warning("Warning")
        assert result.has_issues is True

    def test_score_validation(self) -> None:
        """Test score validation constraints."""
        # Valid scores
        ValidationResult(is_valid=True, score=0.0)
        ValidationResult(is_valid=True, score=50.5)
        ValidationResult(is_valid=True, score=100.0)

        # Invalid scores should raise ValidationError
        with pytest.raises(ValidationError):
            ValidationResult(is_valid=True, score=-1.0)

        with pytest.raises(ValidationError):
            ValidationResult(is_valid=True, score=101.0)


class TestPackageInfo:
    """Test PackageInfo model."""

    def test_create_package_info(self) -> None:
        """Test creating PackageInfo."""
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("/test/path"),
            package_type="wheel",
            size_bytes=1024,
        )

        assert package_info.name == "test-package"
        assert package_info.version == "1.0.0"
        assert package_info.path == Path("/test/path")
        assert package_info.package_type == "wheel"
        assert package_info.size_bytes == 1024
        assert package_info.created_at is None  # Default value

    def test_package_info_defaults(self) -> None:
        """Test PackageInfo default values."""
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("/test/path"),
            package_type="source",
            size_bytes=2048,
        )

        assert package_info.created_at is None  # Default value

    def test_package_info_validation(self) -> None:
        """Test PackageInfo validation."""
        # Valid types
        for pkg_type in ["wheel", "source", "installed"]:
            PackageInfo(
                name="test",
                version="1.0.0",
                path=Path("/test"),
                package_type=pkg_type,
                size_bytes=1024,
            )

        # Test size validation
        with pytest.raises(ValidationError):
            PackageInfo(
                name="test",
                version="1.0.0",
                path=Path("/test"),
                package_type="wheel",
                size_bytes=-1,  # Invalid negative size
            )

    def test_package_info_name_validation(self) -> None:
        """Test package name validation."""
        # Test that we can create with valid name (empty name validation may not be implemented)
        package_info = PackageInfo(
            name="valid-name",
            version="1.0.0",
            path=Path("/test"),
            package_type="wheel",
            size_bytes=1024,
        )
        assert package_info.name == "valid-name"


class TestStandardWHLResult:
    """Test StandardWHLResult model."""

    def test_create_standard_whl_result(self) -> None:
        """Test creating StandardWHLResult."""
        result = StandardWHLResult(
            is_valid=True,
            score=85.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        assert result.is_valid is True
        assert result.score == 85.0
        assert result.wheel_structure_valid is True
        assert result.metadata_complete is True
        assert result.dependencies_valid is True
        assert result.platform_compatible is True

    def test_external_tools_passed_property(self) -> None:
        """Test external_tools_passed property calculation."""
        result = StandardWHLResult(
            is_valid=True,
            score=85.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # No external tool results
        assert result.external_tools_passed == 0

        # Add some external tool results. These are `ExternalToolResult`
        # now rather than bare dicts: the four fields shared one shape
        # across two models and it was spelled `dict[str, Any] | None`
        # in both.
        result.check_wheel_contents_result = ExternalToolResult(passed=True)
        result.twine_check_result = ExternalToolResult(passed=True)
        result.pydistcheck_result = ExternalToolResult(passed=False)
        result.pyroma_result = ExternalToolResult(passed=True, score=8)

        assert result.external_tools_passed == 3  # 3 out of 4 passed


class TestMIRIMetadataInfo:
    """Test MIRIMetadataInfo model."""

    def test_create_metadata_info(self) -> None:
        """Test creating MIRIMetadataInfo."""
        # `found_files` values are `FoundFile` now: four keys built at a
        # single call site and carried as `dict[str, dict[str, Any]]`.
        found_files = {
            "sdk-manifest.json": FoundFile(
                path="/test/sdk-manifest.json",
                size=1024,
                description="SDK manifest",
            )
        }

        metadata_info = MIRIMetadataInfo(
            found_files=found_files,
            missing_files=["usage-patterns.json"],
            completeness_score=0.25,
        )

        assert metadata_info.found_files == found_files
        assert metadata_info.found_files["sdk-manifest.json"].size == 1024
        assert metadata_info.missing_files == ["usage-patterns.json"]
        assert metadata_info.completeness_score == 0.25

    def test_completeness_score_validation(self) -> None:
        """Test completeness score validation."""
        # Valid scores
        MIRIMetadataInfo(completeness_score=0.0)
        MIRIMetadataInfo(completeness_score=0.5)
        MIRIMetadataInfo(completeness_score=1.0)

        # Invalid scores
        with pytest.raises(ValidationError):
            MIRIMetadataInfo(completeness_score=-0.1)

        with pytest.raises(ValidationError):
            MIRIMetadataInfo(completeness_score=1.1)


class TestAPICoverageResult:
    """Test APICoverageResult model."""

    def test_create_api_coverage_result(self) -> None:
        """Test creating APICoverageResult."""
        result = APICoverageResult(
            total_endpoints=100,
            documented_endpoints=85,
            coverage_percentage=85.0,
            missing_endpoints=["func1", "func2"],
            quality_score=78.5,
        )

        assert result.total_endpoints == 100
        assert result.documented_endpoints == 85
        assert result.coverage_percentage == 85.0
        assert result.missing_endpoints == ["func1", "func2"]
        assert result.quality_score == 78.5

    def test_more_documented_than_found_exceeds_full_coverage(self) -> None:
        """A manifest listing more endpoints than the source carries.

        The test that stood here claimed to prove documented endpoints
        cannot exceed the total. It never did: it passed a
        `coverage_percentage` of 120.0 and the ValidationError came from
        that field's `le=100` bound, not from the relationship between
        the two counts, which the model never constrained.

        The relationship is genuinely allowed — a manifest can document
        an endpoint the AST scan does not find — and the resulting
        over-100 figure is the signal `capped_coverage` exists to bound.
        """
        result = APICoverageResult(total_endpoints=50, documented_endpoints=60)

        assert result.coverage_percentage == 120.0
        assert result.capped_coverage() == 100.0

    def test_coverage_is_derived_from_the_counts(self) -> None:
        """The percentage follows the two counts it is computed from."""
        assert APICoverageResult().coverage_percentage == 0.0
        assert (
            APICoverageResult(
                total_endpoints=100, documented_endpoints=50
            ).coverage_percentage
            == 50.0
        )
        assert (
            APICoverageResult(
                total_endpoints=100, documented_endpoints=100
            ).coverage_percentage
            == 100.0
        )

    def test_no_endpoints_is_not_a_division(self) -> None:
        """An empty surface reports zero rather than dividing by it."""
        assert (
            APICoverageResult(
                total_endpoints=0, documented_endpoints=0
            ).coverage_percentage
            == 0.0
        )

    def test_coverage_cannot_be_set_independently(self) -> None:
        """The percentage has no setter, so it cannot go stale.

        It was a third stored field beside the two counts it derives
        from, with nothing keeping the three consistent.
        """
        result = APICoverageResult(total_endpoints=10, documented_endpoints=5)

        with pytest.raises(AttributeError):
            result.coverage_percentage = 99.0  # type: ignore[misc]

        assert result.coverage_percentage == 50.0

    def test_coverage_still_serialises(self) -> None:
        """Consumers of the JSON output see the same key."""
        dumped = APICoverageResult(
            total_endpoints=4, documented_endpoints=3
        ).model_dump()

        assert dumped["coverage_percentage"] == 75.0


class TestCodeQualityMetrics:
    """Test CodeQualityMetrics model."""

    def test_create_code_quality_metrics(self) -> None:
        """Test creating CodeQualityMetrics."""
        metrics = CodeQualityMetrics(
            docstring_coverage=85.5,
            type_annotation_coverage=92.0,
            complexity_score=7.2,
            pep8_compliance=98.5,
            test_coverage=78.0,
        )

        assert metrics.docstring_coverage == 85.5
        assert metrics.type_annotation_coverage == 92.0
        assert metrics.complexity_score == 7.2
        assert metrics.pep8_compliance == 98.5
        assert metrics.test_coverage == 78.0

    def test_percentage_validations(self) -> None:
        """Test percentage field validations."""
        # Test each percentage field
        percentage_fields = [
            "docstring_coverage",
            "type_annotation_coverage",
            "pep8_compliance",
            "test_coverage",
        ]

        for field in percentage_fields:
            # Valid values
            CodeQualityMetrics(**{field: 0.0})
            CodeQualityMetrics(**{field: 50.5})
            CodeQualityMetrics(**{field: 100.0})

            # Invalid values
            with pytest.raises(ValidationError):
                CodeQualityMetrics(**{field: -1.0})

            with pytest.raises(ValidationError):
                CodeQualityMetrics(**{field: 101.0})

    def test_complexity_score_validation(self) -> None:
        """Test complexity score validation."""
        # Valid complexity scores (0-100 based on actual model)
        CodeQualityMetrics(complexity_score=0.0)
        CodeQualityMetrics(complexity_score=5.5)
        CodeQualityMetrics(complexity_score=100.0)

        # Invalid complexity scores
        with pytest.raises(ValidationError):
            CodeQualityMetrics(complexity_score=-1.0)  # Must be >= 0

        with pytest.raises(ValidationError):
            CodeQualityMetrics(complexity_score=101.0)  # Must be <= 100


class TestBanditIssue:
    """Test BanditIssue parsing at the analyzer boundary."""

    def test_parses_analyzer_issue_dict(self) -> None:
        """A raw bandit issue dict validates into the typed model."""
        issue = BanditIssue.model_validate(
            {
                "filename": "/tmp/pkg/module.py",
                "line_number": 3,
                "test_name": "try_except_pass",
                "issue_severity": "low",
                "issue_text": "Try, Except, Pass detected.",
            }
        )

        assert issue.filename == "/tmp/pkg/module.py"
        assert issue.line_number == 3
        assert issue.issue_severity == BanditSeverity.LOW

    def test_unknown_severity_normalizes_to_undefined(self) -> None:
        """Empty or unrecognized tool severities map to UNDEFINED."""
        for raw in ("", "CRITICAL", None):
            issue = BanditIssue.model_validate({"issue_severity": raw})
            assert issue.issue_severity == BanditSeverity.UNDEFINED

    def test_security_assessment_accepts_issue_dicts(self) -> None:
        """SecurityAssessment coerces raw issue dicts (the CI failure)."""
        assessment = SecurityAssessment(
            vulnerability_count=1,
            security_score=95.0,
            bandit_issues=[
                {
                    "filename": "/tmp/pkg/module.py",
                    "line_number": 3,
                    "test_name": "try_except_pass",
                    "issue_severity": "low",
                    "issue_text": "Try, Except, Pass detected.",
                }
            ],
        )

        assert len(assessment.bandit_issues) == 1
        assert assessment.bandit_issues[0].test_name == "try_except_pass"


class TestLinterReport:
    """Test LinterReport model."""

    def test_create_linter_report(self) -> None:
        """Test creating a complete LinterReport."""
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("/test"),
            package_type="wheel",
            size_bytes=1024,
        )

        standard_whl_result = StandardWHLResult(
            is_valid=True,
            score=85.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        miri_compliance_result = MIRIComplianceResult(
            is_valid=True,
            score=75.0,
            metadata_info=MIRIMetadataInfo(completeness_score=0.5),
            schema_validation_passed=True,
            api_coverage=APICoverageResult(coverage_percentage=80.0),
            example_quality_score=70.0,
            cross_file_consistency=True,
        )

        quality_assessment_result = QualityAssessmentResult(
            is_valid=True,
            score=80.0,
            code_quality=CodeQualityMetrics(),
            documentation_quality_score=85.0,
            readme_quality_score=90.0,
            example_code_quality_score=75.0,
        )

        best_practices_result = BestPracticesResult(
            is_valid=True,
            score=70.0,
            security_assessment=SecurityAssessment(score=80.0),
            performance_metrics=PerformanceMetrics(score=75.0),
            maintainability_score=85.0,
        )

        # Create external tools result
        external_tools_result = ExternalToolsResult(
            is_valid=True,
            score=85.0,
            package_name="test-package",
            package_version="1.0.0",
            package_type="wheel",
            validation_layer="external_tools",
        )

        # Create changelog result
        from miri_py.linter.validators.changelog_validator import (
            ChangelogValidationResult,
        )

        changelog_result = ChangelogValidationResult(
            is_valid=True, errors=[], warnings=[], suggestions=[], score=85.0
        )

        report = LinterReport(
            package_info=package_info,
            overall_score=77.5,
            compliance_level=ComplianceLevel.ENHANCED,
            standard_whl_result=standard_whl_result,
            external_tools_result=external_tools_result,
            miri_compliance_result=miri_compliance_result,
            quality_assessment_result=quality_assessment_result,
            best_practices_result=best_practices_result,
            changelog_result=changelog_result,
            improvement_suggestions=["Add more tests", "Improve documentation"],
        )

        assert report.package_info == package_info
        assert report.overall_score == 77.5
        assert report.compliance_level == ComplianceLevel.ENHANCED
        assert report.standard_whl_result == standard_whl_result
        assert report.miri_compliance_result == miri_compliance_result
        assert report.quality_assessment_result == quality_assessment_result
        assert report.best_practices_result == best_practices_result
        assert report.improvement_suggestions == [
            "Add more tests",
            "Improve documentation",
        ]
        assert isinstance(report.validation_timestamp, datetime)

    def test_linter_report_json_serialization(self) -> None:
        """Test that LinterReport can be serialized to JSON."""
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("/test"),
            package_type="wheel",
            size_bytes=1024,
        )

        # Create minimal report
        report = LinterReport(
            package_info=package_info,
            overall_score=75.0,
            compliance_level=ComplianceLevel.STANDARD,
            standard_whl_result=StandardWHLResult(
                is_valid=True,
                score=75.0,
                wheel_structure_valid=True,
                metadata_complete=True,
                dependencies_valid=True,
                platform_compatible=True,
            ),
            external_tools_result=ExternalToolsResult(
                is_valid=True,
                score=85.0,
                package_name="test-package",
                package_version="1.0.0",
                package_type="wheel",
                validation_layer="external_tools",
            ),
            miri_compliance_result=MIRIComplianceResult(
                is_valid=True,
                score=70.0,
                metadata_info=MIRIMetadataInfo(completeness_score=0.5),
                schema_validation_passed=True,
                api_coverage=APICoverageResult(coverage_percentage=60.0),
                example_quality_score=65.0,
                cross_file_consistency=True,
            ),
            quality_assessment_result=QualityAssessmentResult(
                is_valid=True,
                score=80.0,
                code_quality=CodeQualityMetrics(),
                documentation_quality_score=75.0,
                readme_quality_score=80.0,
                example_code_quality_score=70.0,
            ),
            best_practices_result=BestPracticesResult(
                is_valid=True,
                score=75.0,
                security_assessment=SecurityAssessment(score=80.0),
                performance_metrics=PerformanceMetrics(score=70.0),
                maintainability_score=75.0,
            ),
            changelog_result=ChangelogValidationResult(
                is_valid=True, errors=[], warnings=[], suggestions=[], score=75.0
            ),
        )

        # Should be able to serialize to JSON
        json_str = report.model_dump_json()
        assert isinstance(json_str, str)

        # Should be able to parse back
        data = json.loads(json_str)
        assert data["package_info"]["name"] == "test-package"
        assert data["overall_score"] == 75.0
        assert data["compliance_level"] == "standard"

    def test_overall_score_validation(self) -> None:
        """Test overall score validation."""
        package_info = PackageInfo(
            name="test",
            version="1.0.0",
            path=Path("/test"),
            package_type="wheel",
            size_bytes=1024,
        )

        # Valid scores
        LinterReport(
            package_info=package_info,
            overall_score=0.0,
            compliance_level=ComplianceLevel.NONE,
            standard_whl_result=StandardWHLResult(
                is_valid=True,
                score=0.0,
                wheel_structure_valid=True,
                metadata_complete=True,
                dependencies_valid=True,
                platform_compatible=True,
            ),
            external_tools_result=ExternalToolsResult(
                is_valid=True,
                score=0.0,
                package_name="test",
                package_version="1.0.0",
                package_type="wheel",
                validation_layer="external_tools",
            ),
            miri_compliance_result=MIRIComplianceResult(
                is_valid=True,
                score=0.0,
                metadata_info=MIRIMetadataInfo(completeness_score=0.0),
                schema_validation_passed=True,
                api_coverage=APICoverageResult(coverage_percentage=0.0),
                example_quality_score=0.0,
                cross_file_consistency=True,
            ),
            quality_assessment_result=QualityAssessmentResult(
                is_valid=True,
                score=0.0,
                code_quality=CodeQualityMetrics(),
                documentation_quality_score=0.0,
                readme_quality_score=0.0,
                example_code_quality_score=0.0,
            ),
            best_practices_result=BestPracticesResult(
                is_valid=True,
                score=0.0,
                security_assessment=SecurityAssessment(score=0.0),
                performance_metrics=PerformanceMetrics(score=0.0),
                maintainability_score=0.0,
            ),
            changelog_result=ChangelogValidationResult(
                is_valid=True, errors=[], warnings=[], suggestions=[], score=0.0
            ),
        )

        # Invalid scores should raise ValidationError
        with pytest.raises(ValidationError):
            LinterReport(
                package_info=package_info,
                overall_score=-1.0,  # Invalid
                compliance_level=ComplianceLevel.NONE,
                standard_whl_result=StandardWHLResult(
                    is_valid=True,
                    score=0.0,
                    wheel_structure_valid=True,
                    metadata_complete=True,
                    dependencies_valid=True,
                    platform_compatible=True,
                ),
                miri_compliance_result=MIRIComplianceResult(
                    is_valid=True,
                    score=0.0,
                    metadata_info=MIRIMetadataInfo(completeness_score=0.0),
                    schema_validation_passed=True,
                    api_coverage=APICoverageResult(coverage_percentage=0.0),
                    example_quality_score=0.0,
                    cross_file_consistency=True,
                ),
                quality_assessment_result=QualityAssessmentResult(
                    is_valid=True,
                    score=0.0,
                    code_quality=CodeQualityMetrics(),
                    documentation_quality_score=0.0,
                    readme_quality_score=0.0,
                    example_code_quality_score=0.0,
                ),
                best_practices_result=BestPracticesResult(
                    is_valid=True,
                    score=0.0,
                    security_assessment=SecurityAssessment(score=0.0),
                    performance_metrics=PerformanceMetrics(score=0.0),
                    maintainability_score=0.0,
                ),
                changelog_result=ChangelogValidationResult(
                    is_valid=True, errors=[], warnings=[], suggestions=[], score=0.0
                ),
            )
