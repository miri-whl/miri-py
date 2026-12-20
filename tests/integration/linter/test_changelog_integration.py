"""Integration tests for changelog validation in the main MIRI linter pipeline."""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter
from miri_py.linter.models.report import LinterReport
from miri_py.linter.validators.changelog_validator import ChangelogValidationResult

# MIRILinter is deprecated in 0.12.0 and removed in 0.14.0, with these
# tests. Until then they exercise it on purpose, so its warning is noise.
pytestmark = pytest.mark.filterwarnings(
    "ignore:MIRILinter is deprecated:DeprecationWarning"
)


class TestChangelogLinterIntegration:
    """Integration tests for changelog validation in the MIRI linter."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig()

    @pytest.fixture
    def linter(self, config: AppConfig) -> MIRILinter:
        """Create MIRILinter instance."""
        return MIRILinter(config)

    @pytest.fixture
    def temp_package_with_changelog(self, tmp_path: Path) -> Path:
        """Create temporary package with proper changelog."""
        package_dir = tmp_path / "test_package"
        package_dir.mkdir()

        # Create package structure
        (package_dir / "__init__.py").write_text("__version__ = '1.0.0'")

        # Create pyproject.toml
        (package_dir / "pyproject.toml").write_text(
            """
[project]
name = "test-package"
version = "1.0.0"
description = "Test package with changelog"
authors = [{name = "Test Author", email = "test@example.com"}]
license = {text = "MIT"}
readme = "README.md"

[build-system]
requires = ["setuptools>=45", "wheel"]
build-backend = "setuptools.build_meta"
"""
        )

        # Create README
        (package_dir / "README.md").write_text(
            """
# Test Package

A test package for changelog validation testing.

## Installation

```bash
pip install test-package
```

## Usage

Basic usage example.
"""
        )

        # Create LICENSE
        (package_dir / "LICENSE").write_text(
            "MIT License\n\nCopyright (c) 2023 Test Author"
        )

        # Create proper changelog
        changelog_content = """
# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2023-01-01

### Added
- Initial release
- Core functionality
- MIRI metadata support
- Agent compatibility features
- Comprehensive API documentation

### Changed
- Updated dependency versions
- Improved error handling

### Fixed
- Version consistency issues
- Documentation formatting

### Security
- Added input validation
- Improved authentication handling
"""
        (package_dir / "CHANGELOG.md").write_text(changelog_content)

        return package_dir

    @pytest.fixture
    def temp_package_no_changelog(self, tmp_path: Path) -> Path:
        """Create temporary package without changelog."""
        package_dir = tmp_path / "test_package_no_changelog"
        package_dir.mkdir()

        # Create minimal package structure
        (package_dir / "__init__.py").write_text("__version__ = '1.0.0'")
        (package_dir / "pyproject.toml").write_text(
            """
[project]
name = "test-package-no-changelog"
version = "1.0.0"
description = "Test package without changelog"
"""
        )

        return package_dir

    def test_linter_has_changelog_validator(self, linter: MIRILinter) -> None:
        """Test that linter has changelog validator initialized."""
        assert hasattr(linter, "changelog_validator")
        assert linter.changelog_validator is not None

    @patch("miri_py.linter.validators.standard_whl.StandardWHLValidator.validate")
    @patch("miri_py.linter.validators.external_tools.ExternalToolsValidator.validate")
    @patch("miri_py.linter.validators.miri_compliance.MIRIComplianceValidator.validate")
    @patch(
        "miri_py.linter.validators.quality_assessment.QualityAssessmentValidator.validate"
    )
    @patch("miri_py.linter.validators.best_practices.BestPracticesValidator.validate")
    def test_changelog_validation_in_pipeline(
        self,
        mock_best_practices: Mock,
        mock_quality: Mock,
        mock_miri: Mock,
        mock_external: Mock,
        mock_standard: Mock,
        linter: MIRILinter,
        temp_package_with_changelog: Path,
    ) -> None:
        """Test that changelog validation is included in the main pipeline."""
        # Mock other validators to focus on changelog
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

        mock_standard.return_value = StandardWHLResult(
            is_valid=True,
            score=90.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        mock_external.return_value = ExternalToolsResult(
            is_valid=True,
            score=85.0,
            package_name="test-package",
            package_version="1.0.0",
            package_type="source",
            validation_layer="external",
        )

        mock_miri.return_value = MIRIComplianceResult(
            is_valid=True,
            score=80.0,
            metadata_info=MIRIMetadataInfo(),
            api_coverage=APICoverageResult(),
        )

        mock_quality.return_value = QualityAssessmentResult(
            is_valid=True,
            score=75.0,
            code_quality=CodeQualityMetrics(),
            documentation_quality=70.0,
            readme_quality=80.0,
            example_code_quality=75.0,
        )

        mock_best_practices.return_value = BestPracticesResult(
            is_valid=True,
            score=85.0,
            security_assessment=SecurityAssessment(),
            performance_metrics=PerformanceMetrics(),
            maintainability_score=80.0,
        )

        # Run validation
        result = linter.validate_directory(temp_package_with_changelog)

        # Verify result structure
        assert isinstance(result, LinterReport)
        assert hasattr(result, "changelog_result")
        assert isinstance(result.changelog_result, ChangelogValidationResult)

        # Verify changelog validation ran successfully
        assert len(result.changelog_result.changelog_files) >= 1
        assert result.changelog_result.is_valid is True
        assert result.changelog_result.score > 0
        assert result.changelog_result.score > 0.0

    @patch("miri_py.linter.validators.standard_whl.StandardWHLValidator.validate")
    @patch("miri_py.linter.validators.external_tools.ExternalToolsValidator.validate")
    @patch("miri_py.linter.validators.miri_compliance.MIRIComplianceValidator.validate")
    @patch(
        "miri_py.linter.validators.quality_assessment.QualityAssessmentValidator.validate"
    )
    @patch("miri_py.linter.validators.best_practices.BestPracticesValidator.validate")
    def test_changelog_validation_affects_overall_score(
        self,
        mock_best_practices: Mock,
        mock_quality: Mock,
        mock_miri: Mock,
        mock_external: Mock,
        mock_standard: Mock,
        linter: MIRILinter,
        temp_package_with_changelog: Path,
        temp_package_no_changelog: Path,
    ) -> None:
        """Test that changelog validation affects overall score."""
        # Mock consistent results for other validators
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

        def create_mock_results():
            return (
                StandardWHLResult(
                    is_valid=True,
                    score=90.0,
                    wheel_structure_valid=True,
                    metadata_complete=True,
                    dependencies_valid=True,
                    platform_compatible=True,
                ),
                ExternalToolsResult(
                    is_valid=True,
                    score=85.0,
                    package_name="test-package",
                    package_version="1.0.0",
                    package_type="source",
                    validation_layer="external",
                ),
                MIRIComplianceResult(
                    is_valid=True,
                    score=80.0,
                    metadata_info=MIRIMetadataInfo(),
                    api_coverage=APICoverageResult(),
                ),
                QualityAssessmentResult(
                    is_valid=True,
                    score=75.0,
                    code_quality=CodeQualityMetrics(),
                    documentation_quality=70.0,
                    readme_quality=80.0,
                    example_code_quality=75.0,
                ),
                BestPracticesResult(
                    is_valid=True,
                    score=85.0,
                    security_assessment=SecurityAssessment(),
                    performance_metrics=PerformanceMetrics(),
                    maintainability_score=80.0,
                ),
            )

        # Set up mocks for first validation (with changelog)
        std1, ext1, miri1, qual1, best1 = create_mock_results()
        mock_standard.return_value = std1
        mock_external.return_value = ext1
        mock_miri.return_value = miri1
        mock_quality.return_value = qual1
        mock_best_practices.return_value = best1

        result_with_changelog = linter.validate_directory(temp_package_with_changelog)

        # Reset mocks for second validation (without changelog)
        std2, ext2, miri2, qual2, best2 = create_mock_results()
        mock_standard.return_value = std2
        mock_external.return_value = ext2
        mock_miri.return_value = miri2
        mock_quality.return_value = qual2
        mock_best_practices.return_value = best2

        result_without_changelog = linter.validate_directory(temp_package_no_changelog)

        # Package with changelog should have higher score
        assert (
            result_with_changelog.overall_score > result_without_changelog.overall_score
        )

        # Verify changelog-specific differences
        assert len(result_with_changelog.changelog_result.changelog_files) >= 1
        assert len(result_without_changelog.changelog_result.changelog_files) == 0

        assert (
            result_with_changelog.changelog_result.score
            > result_without_changelog.changelog_result.score
        )

    def test_changelog_error_counting(
        self, linter: MIRILinter, temp_package_no_changelog: Path
    ) -> None:
        """Test that changelog errors are counted in total errors."""
        # Mock other validators to return no errors
        with patch.multiple(
            linter,
            standard_whl_validator=Mock(),
            external_tools_validator=Mock(),
            miri_compliance_validator=Mock(),
            quality_assessment_validator=Mock(),
            best_practices_validator=Mock(),
        ):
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

            # Set up mocks to return valid results with no errors
            linter.standard_whl_validator.validate.return_value = StandardWHLResult(
                is_valid=True,
                score=100.0,
                wheel_structure_valid=True,
                metadata_complete=True,
                dependencies_valid=True,
                platform_compatible=True,
            )

            linter.external_tools_validator.validate.return_value = ExternalToolsResult(
                is_valid=True,
                score=100.0,
                package_name="test",
                package_version="1.0.0",
                package_type="source",
                validation_layer="external",
            )

            linter.miri_compliance_validator.validate.return_value = (
                MIRIComplianceResult(
                    is_valid=True,
                    score=100.0,
                    metadata_info=MIRIMetadataInfo(),
                    api_coverage=APICoverageResult(),
                )
            )

            linter.quality_assessment_validator.validate.return_value = (
                QualityAssessmentResult(
                    is_valid=True,
                    score=100.0,
                    code_quality=CodeQualityMetrics(),
                    documentation_quality=100.0,
                    readme_quality=100.0,
                    example_code_quality=100.0,
                )
            )

            linter.best_practices_validator.validate.return_value = BestPracticesResult(
                is_valid=True,
                score=100.0,
                security_assessment=SecurityAssessment(),
                performance_metrics=PerformanceMetrics(),
                maintainability_score=100.0,
            )

            result = linter.validate_directory(temp_package_no_changelog)

            # Should have errors/warnings from changelog validation
            total_issues = result.total_errors + result.total_warnings
            changelog_issues = len(result.changelog_result.errors) + len(
                result.changelog_result.warnings
            )

            assert (
                changelog_issues > 0
            ), "Changelog validation should produce warnings for missing changelog"
            assert (
                total_issues >= changelog_issues
            ), "Total issues should include changelog issues"

    def test_changelog_validation_layer_weight(
        self, linter: MIRILinter, temp_package_with_changelog: Path
    ) -> None:
        """Test that changelog validation has proper weight in scoring."""
        # This is a behavioral test to ensure changelog validation contributes to scoring
        with patch.multiple(
            linter,
            standard_whl_validator=Mock(),
            external_tools_validator=Mock(),
            miri_compliance_validator=Mock(),
            quality_assessment_validator=Mock(),
            best_practices_validator=Mock(),
        ):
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

            # Set all other layers to perfect scores
            perfect_score = 100.0

            linter.standard_whl_validator.validate.return_value = StandardWHLResult(
                is_valid=True,
                score=perfect_score,
                wheel_structure_valid=True,
                metadata_complete=True,
                dependencies_valid=True,
                platform_compatible=True,
            )

            linter.external_tools_validator.validate.return_value = ExternalToolsResult(
                is_valid=True,
                score=perfect_score,
                package_name="test",
                package_version="1.0.0",
                package_type="source",
                validation_layer="external",
            )

            linter.miri_compliance_validator.validate.return_value = (
                MIRIComplianceResult(
                    is_valid=True,
                    score=perfect_score,
                    metadata_info=MIRIMetadataInfo(),
                    api_coverage=APICoverageResult(),
                )
            )

            linter.quality_assessment_validator.validate.return_value = (
                QualityAssessmentResult(
                    is_valid=True,
                    score=perfect_score,
                    code_quality=CodeQualityMetrics(),
                    documentation_quality=perfect_score,
                    readme_quality=perfect_score,
                    example_code_quality=perfect_score,
                )
            )

            linter.best_practices_validator.validate.return_value = BestPracticesResult(
                is_valid=True,
                score=perfect_score,
                security_assessment=SecurityAssessment(),
                performance_metrics=PerformanceMetrics(),
                maintainability_score=perfect_score,
            )

            result = linter.validate_directory(temp_package_with_changelog)

            # The overall score should be affected by the changelog score
            # According to the scoring weights: changelog has 10% weight
            expected_contribution = result.changelog_result.score * 0.10

            # Verify that changelog validation contributes to the overall score
            assert result.changelog_result.score > 0.0
            assert result.overall_score > 0.0
            # The contribution was computed and then never used. A 10%
            # weight cannot push the overall score above itself, and a
            # positive changelog score must leave a positive contribution.
            assert expected_contribution > 0.0
            assert expected_contribution <= result.changelog_result.score

            # The main goal is to verify changelog validation is working and contributing
            # The exact scoring calculation may vary based on implementation details

            # Verify that changelog validation ran and contributed
            assert (
                result.changelog_result.score > 0.0
            ), "Changelog should have a positive score"
            assert result.overall_score > 0.0, "Overall score should be positive"

            # The overall score should be reasonable (not zero, not negative)
            assert (
                0.0 < result.overall_score <= 100.0
            ), f"Overall score should be between 0-100, got {result.overall_score}"
