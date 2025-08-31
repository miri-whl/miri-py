"""Simplified unit tests for MIRILinter main orchestrator.

Tests the main linter class that coordinates all 4 validation layers
and produces comprehensive validation reports.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter
from miri_py.linter.models.results import (
    APICoverageResult,
    BestPracticesResult,
    CodeQualityMetrics,
    ComplianceLevel,
    LinterReport,
    MIRIComplianceResult,
    MIRIMetadataInfo,
    PackageInfo,
    PerformanceMetrics,
    QualityAssessmentResult,
    SecurityAssessment,
    StandardWHLResult,
)


class TestMIRILinter:
    """Test MIRILinter main orchestrator class."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def linter(self, config: AppConfig) -> MIRILinter:
        """Create MIRILinter instance."""
        return MIRILinter(config)

    @pytest.fixture
    def linter_no_config(self) -> MIRILinter:
        """Create MIRILinter instance without config."""
        return MIRILinter()

    @pytest.fixture
    def sample_package_info(self) -> PackageInfo:
        """Create sample package info."""
        return PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("test.whl"),
            package_type="wheel",
            size_bytes=1024,
        )

    @pytest.fixture
    def sample_package_path(self, tmp_path: Path) -> Path:
        """Create sample package path."""
        package_path = tmp_path / "test_package.whl"
        package_path.write_text("fake wheel content")
        return package_path

    def test_linter_initialization_with_config(
        self, linter: MIRILinter, config: AppConfig
    ) -> None:
        """Test linter initialization with provided config."""
        assert linter.config == config
        assert linter.standard_whl_validator is not None
        assert linter.miri_compliance_validator is not None
        assert linter.quality_assessment_validator is not None
        assert linter.best_practices_validator is not None

    def test_linter_initialization_without_config(
        self, linter_no_config: MIRILinter
    ) -> None:
        """Test linter initialization without config (uses default)."""
        assert linter_no_config.config is not None
        assert isinstance(linter_no_config.config, AppConfig)
        assert linter_no_config.standard_whl_validator is not None
        assert linter_no_config.miri_compliance_validator is not None
        assert linter_no_config.quality_assessment_validator is not None
        assert linter_no_config.best_practices_validator is not None

    def test_validator_instances(self, linter: MIRILinter) -> None:
        """Test that all validator instances are properly created."""
        # Check validator types
        from miri_py.linter.validators.best_practices import BestPracticesValidator
        from miri_py.linter.validators.miri_compliance import MIRIComplianceValidator
        from miri_py.linter.validators.quality_assessment import (
            QualityAssessmentValidator,
        )
        from miri_py.linter.validators.standard_whl import StandardWHLValidator

        assert isinstance(linter.standard_whl_validator, StandardWHLValidator)
        assert isinstance(linter.miri_compliance_validator, MIRIComplianceValidator)
        assert isinstance(
            linter.quality_assessment_validator, QualityAssessmentValidator
        )
        assert isinstance(linter.best_practices_validator, BestPracticesValidator)

        # Check that all validators have the same config
        assert linter.standard_whl_validator.config == linter.config
        assert linter.miri_compliance_validator.config == linter.config
        assert linter.quality_assessment_validator.config == linter.config
        assert linter.best_practices_validator.config == linter.config

    def test_validate_nonexistent_package(self, linter: MIRILinter) -> None:
        """Test validation of non-existent package."""
        nonexistent_path = Path("/nonexistent/package.whl")

        with pytest.raises(FileNotFoundError, match="Package not found"):
            linter.validate(nonexistent_path)

    @patch.object(MIRILinter, "_detect_package_info")
    def test_validate_successful_flow(
        self,
        mock_detect_package_info: Mock,
        linter: MIRILinter,
        sample_package_path: Path,
        sample_package_info: PackageInfo,
    ) -> None:
        """Test successful validation flow through all layers."""
        # Mock package detection
        mock_detect_package_info.return_value = sample_package_info

        # Mock validation results with proper Pydantic models
        standard_result = StandardWHLResult(
            is_valid=True,
            score=85.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        miri_result = MIRIComplianceResult(
            is_valid=True,
            score=75.0,
            metadata_info=MIRIMetadataInfo(),
            api_coverage=APICoverageResult(),
            schema_validation_passed=True,
            example_quality_score=75.0,
            cross_file_consistency=True,
        )

        quality_result = QualityAssessmentResult(
            is_valid=True,
            score=80.0,
            code_quality=CodeQualityMetrics(),
            documentation_quality=80.0,
            readme_quality=75.0,
            example_code_quality=75.0,
        )

        best_practices_result = BestPracticesResult(
            is_valid=True,
            score=90.0,
            security_assessment=SecurityAssessment(),
            performance_metrics=PerformanceMetrics(),
            maintainability_score=90.0,
        )

        # Mock all validators
        with patch.multiple(
            linter.standard_whl_validator,
            validate=Mock(return_value=standard_result),
        ), patch.multiple(
            linter.miri_compliance_validator,
            validate=Mock(return_value=miri_result),
        ), patch.multiple(
            linter.quality_assessment_validator,
            validate=Mock(return_value=quality_result),
        ), patch.multiple(
            linter.best_practices_validator,
            validate=Mock(return_value=best_practices_result),
        ):
            result = linter.validate(sample_package_path)

            assert isinstance(result, LinterReport)

            # Verify all validators were called
            linter.standard_whl_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.miri_compliance_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.quality_assessment_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.best_practices_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )

    def test_detect_package_info_wheel_file(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for wheel file."""
        wheel_path = tmp_path / "test_package-1.2.3-py3-none-any.whl"
        wheel_path.write_text("fake wheel")

        package_info = linter._detect_package_info(wheel_path)

        assert isinstance(package_info, PackageInfo)
        assert package_info.name == "test_package"
        assert package_info.version == "1.2.3"
        assert package_info.path == wheel_path
        assert package_info.package_type == "wheel"
        assert package_info.size_bytes == len("fake wheel")

    def test_detect_package_info_source_directory(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for source directory."""
        source_dir = tmp_path / "test_package_source"
        source_dir.mkdir()

        # Create pyproject.toml with package info
        pyproject_content = """
[project]
name = "test-package"
version = "2.0.0"
description = "Test package"
"""
        (source_dir / "pyproject.toml").write_text(pyproject_content)

        package_info = linter._detect_package_info(source_dir)

        assert isinstance(package_info, PackageInfo)
        assert package_info.name == "test-package"
        assert package_info.version == "2.0.0"
        assert package_info.path == source_dir
        assert (
            package_info.package_type == "source"
        )  # Note: actual implementation returns "source"

    def test_detect_package_info_unsupported_format(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for unsupported format raises ValueError."""
        unknown_file = tmp_path / "unknown_package.tar.gz"
        unknown_file.write_text("unknown format")

        with pytest.raises(ValueError, match="Unsupported package format"):
            linter._detect_package_info(unknown_file)

    def test_detect_wheel_info_valid_filename(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test wheel info detection with valid filename."""
        wheel_path = tmp_path / "my_package-1.0.0-py3-none-any.whl"
        wheel_path.write_text("fake wheel content")

        package_info = linter._detect_wheel_info(wheel_path)

        assert package_info.name == "my_package"
        assert package_info.version == "1.0.0"
        assert package_info.package_type == "wheel"

    def test_detect_wheel_info_invalid_filename(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test wheel info detection with invalid filename."""
        wheel_path = tmp_path / "invalid.whl"
        wheel_path.write_text("fake wheel")

        with pytest.raises(ValueError, match="Invalid wheel filename format"):
            linter._detect_wheel_info(wheel_path)

    def test_detect_source_info_with_pyproject(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test source info detection with pyproject.toml."""
        source_dir = tmp_path / "test_source"
        source_dir.mkdir()

        pyproject_content = """
[project]
name = "my-package"
version = "1.5.0"
"""
        (source_dir / "pyproject.toml").write_text(pyproject_content)

        package_info = linter._detect_source_info(source_dir)

        assert package_info.name == "my-package"
        assert package_info.version == "1.5.0"
        assert package_info.package_type == "source"

    def test_detect_source_info_fallback(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test source info detection fallback to directory name."""
        source_dir = tmp_path / "fallback_package"
        source_dir.mkdir()

        package_info = linter._detect_source_info(source_dir)

        assert package_info.name == "fallback_package"
        assert package_info.version == "unknown"
        assert package_info.package_type == "source"

    def test_extract_from_pyproject_valid(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test extraction from valid pyproject.toml."""
        source_dir = tmp_path / "test_source"
        source_dir.mkdir()

        pyproject_path = source_dir / "pyproject.toml"
        pyproject_content = """
[project]
name = "extracted-package"
version = "3.0.0"
description = "Test extraction"
"""
        pyproject_path.write_text(pyproject_content)

        package_info = linter._extract_from_pyproject(pyproject_path, source_dir)

        assert package_info.name == "extracted-package"
        assert package_info.version == "3.0.0"

    def test_calculate_directory_size(self, linter: MIRILinter, tmp_path: Path) -> None:
        """Test directory size calculation."""
        test_dir = tmp_path / "size_test"
        test_dir.mkdir()

        # Create some files
        (test_dir / "file1.txt").write_text("content1")
        (test_dir / "file2.txt").write_text("content2")

        size = linter._calculate_directory_size(test_dir)

        assert size > 0
        assert size == len("content1") + len("content2")

    def test_logging_integration(
        self,
        linter: MIRILinter,
        sample_package_path: Path,
    ) -> None:
        """Test that validation includes proper logging."""
        # Mock all methods to avoid actual validation
        with patch.object(
            linter, "_detect_package_info"
        ) as mock_detect, patch.multiple(
            linter.standard_whl_validator,
            validate=Mock(
                return_value=StandardWHLResult(
                    is_valid=True,
                    score=80.0,
                    wheel_structure_valid=True,
                    metadata_complete=True,
                    dependencies_valid=True,
                    platform_compatible=True,
                )
            ),
        ), patch.multiple(
            linter.miri_compliance_validator,
            validate=Mock(
                return_value=MIRIComplianceResult(
                    is_valid=True,
                    score=70.0,
                    metadata_info=MIRIMetadataInfo(),
                    api_coverage=APICoverageResult(),
                    schema_validation_passed=True,
                    example_quality_score=70.0,
                    cross_file_consistency=True,
                )
            ),
        ), patch.multiple(
            linter.quality_assessment_validator,
            validate=Mock(
                return_value=QualityAssessmentResult(
                    is_valid=True,
                    score=75.0,
                    code_quality=CodeQualityMetrics(),
                    documentation_quality=80.0,
                    readme_quality=75.0,
                    example_code_quality=75.0,
                )
            ),
        ), patch.multiple(
            linter.best_practices_validator,
            validate=Mock(
                return_value=BestPracticesResult(
                    is_valid=True,
                    score=85.0,
                    security_assessment=SecurityAssessment(),
                    performance_metrics=PerformanceMetrics(),
                    maintainability_score=85.0,
                )
            ),
        ):

            mock_detect.return_value = PackageInfo(
                name="test",
                version="1.0.0",
                path=sample_package_path,
                package_type="wheel",
                size_bytes=1024,
            )

            # Capture log calls
            with patch("miri_py.linter.main.logger") as mock_logger:
                result = linter.validate(sample_package_path)

                assert isinstance(result, LinterReport)
                # Should have logged validation start, layer executions, and completion
                assert mock_logger.info.call_count >= 6
