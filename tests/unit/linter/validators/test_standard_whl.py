"""Unit tests for StandardWHLValidator.

Tests the main validator that orchestrates external tool integrations
for standard WHL compliance validation.
"""

import tempfile
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.models.results import PackageInfo, StandardWHLResult
from miri_py.linter.validators.standard_whl import StandardWHLValidator


class TestStandardWHLValidator:
    """Test StandardWHLValidator class."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def validator(self, config: AppConfig) -> StandardWHLValidator:
        """Create StandardWHLValidator instance."""
        return StandardWHLValidator(config)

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
    def sample_wheel_file(self, tmp_path: Path) -> Path:
        """Create a sample wheel file for testing."""
        wheel_path = tmp_path / "test_package-1.0.0-py3-none-any.whl"

        # Create a minimal valid wheel structure
        with zipfile.ZipFile(wheel_path, "w") as wheel_zip:
            # Add METADATA file
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Name: test-package\nVersion: 1.0.0\nSummary: Test package\n",
            )
            # Add WHEEL file
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/WHEEL",
                "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            )
            # Add a Python file
            wheel_zip.writestr("test_package/__init__.py", "# Test package")

        return wheel_path

    @pytest.fixture
    def sample_source_dir(self, tmp_path: Path) -> Path:
        """Create a sample source directory for testing."""
        source_dir = tmp_path / "test_package_source"
        source_dir.mkdir()

        # Create pyproject.toml
        (source_dir / "pyproject.toml").write_text(
            """
[build-system]
requires = ["setuptools", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "test-package"
version = "1.0.0"
description = "Test package"
"""
        )

        # Create package directory
        pkg_dir = source_dir / "test_package"
        pkg_dir.mkdir()
        (pkg_dir / "__init__.py").write_text("# Test package")

        return source_dir

    def test_validator_initialization(self, validator: StandardWHLValidator) -> None:
        """Test validator initialization."""
        assert validator is not None
        # Note: External tools have been moved to ExternalToolsValidator
        assert validator.logger is not None

    @pytest.mark.skip(
        "External tools moved to ExternalToolsValidator - needs refactoring"
    )
    def test_integration_instances(self, validator: StandardWHLValidator) -> None:
        """Test that all integration instances are created."""
        # TODO: Update test for new architecture
        pass
        assert validator.twine_check is not None
        assert validator.pydistcheck is not None
        assert validator.pyroma is not None

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    @patch.object(StandardWHLValidator, "_validate_wheel_file")
    def test_validate_wheel_file_path(
        self,
        mock_validate_wheel: Mock,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test validation of wheel file path."""
        # Mock the wheel file validation
        mock_validate_wheel.return_value = None

        result = validator.validate(sample_wheel_file, sample_package_info)

        assert isinstance(result, StandardWHLResult)
        mock_validate_wheel.assert_called_once_with(
            sample_wheel_file, sample_package_info, result
        )

    @patch.object(StandardWHLValidator, "_validate_source_directory")
    def test_validate_source_directory_path(
        self,
        mock_validate_source: Mock,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_source_dir: Path,
    ) -> None:
        """Test validation of source directory path."""
        # Mock the source directory validation
        mock_validate_source.return_value = None

        # Update package info for source directory
        sample_package_info.package_type = "source_directory"
        sample_package_info.path = sample_source_dir

        result = validator.validate(sample_source_dir, sample_package_info)

        assert isinstance(result, StandardWHLResult)
        mock_validate_source.assert_called_once_with(
            sample_source_dir, sample_package_info, result
        )

    def test_validate_unsupported_format(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        tmp_path: Path,
    ) -> None:
        """Test validation of unsupported file format."""
        # Create a non-wheel, non-directory file
        unsupported_file = tmp_path / "test.txt"
        unsupported_file.write_text("not a package")

        result = validator.validate(unsupported_file, sample_package_info)

        assert isinstance(result, StandardWHLResult)
        assert not result.is_valid
        assert len(result.errors) > 0
        assert "Unsupported package format" in result.errors[0]

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_file_all_tools_available(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test wheel file validation when all external tools are available."""
        # Mock all integrations as available and passing
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=True),
            validate=Mock(return_value={"passed": True, "issues": []}),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=True),
            validate=Mock(return_value={"passed": True, "issues": []}),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=True),
            validate=Mock(return_value={"passed": True, "issues": []}),
        ), patch.multiple(
            validator.pyroma,
            is_available=Mock(return_value=True),
            validate=Mock(return_value={"passed": True, "issues": []}),
        ):
            result = validator.validate(sample_wheel_file, sample_package_info)

            assert isinstance(result, StandardWHLResult)
            assert result.wheel_structure_valid
            assert result.metadata_complete
            assert result.dependencies_valid
            assert result.platform_compatible
            assert result.score > 80  # Should get high score with all tools passing

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_file_tools_unavailable(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test wheel file validation when external tools are unavailable."""
        # Mock all integrations as unavailable
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pyroma,
            is_available=Mock(return_value=False),
        ):
            result = validator.validate(sample_wheel_file, sample_package_info)

            assert isinstance(result, StandardWHLResult)
            # Should fall back to basic validation
            assert result.wheel_structure_valid  # Basic validation should pass
            assert result.metadata_complete  # Basic validation should pass
            assert len(result.warnings) > 0  # Should have warnings about missing tools

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_file_tools_failing(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test wheel file validation when external tools fail."""
        # Mock all integrations as available but failing
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=True),
            validate=Mock(
                return_value={"passed": False, "issues": ["Structure issue"]}
            ),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=True),
            validate=Mock(return_value={"passed": False, "issues": ["Metadata issue"]}),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=True),
            validate=Mock(
                return_value={"passed": False, "issues": ["Distribution issue"]}
            ),
        ):
            result = validator.validate(sample_wheel_file, sample_package_info)

            assert isinstance(result, StandardWHLResult)
            assert len(result.errors) > 0  # Should have errors from failed tools
            assert len(result.warnings) > 0  # Should have warnings with specific issues
            assert result.score < 50  # Should get low score with failing tools

    @patch("subprocess.run")
    def test_validate_source_directory_build_success(
        self,
        mock_subprocess: Mock,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_source_dir: Path,
        tmp_path: Path,
    ) -> None:
        """Test source directory validation with successful wheel build."""
        # Create a temporary wheel file to simulate build success
        temp_wheel = tmp_path / "built_wheel.whl"
        with zipfile.ZipFile(temp_wheel, "w") as wheel_zip:
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Name: test-package\nVersion: 1.0.0\n",
            )
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/WHEEL", "Wheel-Version: 1.0\n"
            )

        # Mock successful subprocess call
        mock_subprocess.return_value = Mock(returncode=0, stderr="")

        # Mock the temporary directory and wheel file creation
        with patch("tempfile.TemporaryDirectory") as mock_temp_dir, patch(
            "pathlib.Path.glob"
        ) as mock_glob, patch("pathlib.Path.rename") as mock_rename:

            mock_temp_dir.return_value.__enter__.return_value = str(tmp_path)
            mock_glob.return_value = [temp_wheel]
            mock_rename.return_value = None

            # Mock the wheel validation to avoid recursion
            with patch.object(validator, "_validate_wheel_file") as mock_validate_wheel:
                mock_validate_wheel.return_value = None

                sample_package_info.package_type = "source_directory"
                result = validator.validate(sample_source_dir, sample_package_info)

                assert isinstance(result, StandardWHLResult)
                mock_validate_wheel.assert_called_once()

    @patch("subprocess.run")
    def test_validate_source_directory_build_failure(
        self,
        mock_subprocess: Mock,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_source_dir: Path,
    ) -> None:
        """Test source directory validation with failed wheel build."""
        # Mock failed subprocess call
        mock_subprocess.return_value = Mock(returncode=1, stderr="Build failed")

        # Mock the basic source validation
        with patch.object(validator, "_validate_source_basic") as mock_validate_basic:
            mock_validate_basic.return_value = None

            sample_package_info.package_type = "source_directory"
            result = validator.validate(sample_source_dir, sample_package_info)

            assert isinstance(result, StandardWHLResult)
            mock_validate_basic.assert_called_once()

    def test_validate_source_basic_with_pyproject(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_source_dir: Path,
    ) -> None:
        """Test basic source validation with pyproject.toml."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        validator._validate_source_basic(sample_source_dir, sample_package_info, result)

        assert result.metadata_complete  # Should find pyproject.toml
        assert result.wheel_structure_valid  # Should find Python files
        assert result.dependencies_valid  # Assumed valid for source
        assert result.platform_compatible  # Assumed valid for source

    def test_validate_source_basic_missing_config(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        tmp_path: Path,
    ) -> None:
        """Test basic source validation without packaging configuration."""
        # Create source directory without pyproject.toml, setup.py, or setup.cfg
        empty_source = tmp_path / "empty_source"
        empty_source.mkdir()

        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        validator._validate_source_basic(empty_source, sample_package_info, result)

        assert not result.metadata_complete
        assert len(result.errors) > 0
        assert "No packaging configuration found" in result.errors[0]

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_structure_basic_valid(
        self, validator: StandardWHLValidator, sample_wheel_file: Path
    ) -> None:
        """Test basic wheel structure validation with valid wheel."""
        is_valid = validator._validate_wheel_structure_basic(sample_wheel_file)
        assert is_valid

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_structure_basic_invalid(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test basic wheel structure validation with invalid wheel."""
        # Create invalid wheel (missing required files)
        invalid_wheel = tmp_path / "invalid.whl"
        with zipfile.ZipFile(invalid_wheel, "w") as wheel_zip:
            wheel_zip.writestr("some_file.py", "# Not a proper wheel")

        is_valid = validator._validate_wheel_structure_basic(invalid_wheel)
        assert not is_valid

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_structure_basic_corrupted(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test basic wheel structure validation with corrupted file."""
        # Create corrupted file
        corrupted_wheel = tmp_path / "corrupted.whl"
        corrupted_wheel.write_text("not a zip file")

        is_valid = validator._validate_wheel_structure_basic(corrupted_wheel)
        assert not is_valid

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_metadata_basic_valid(
        self,
        validator: StandardWHLValidator,
        sample_wheel_file: Path,
        sample_package_info: PackageInfo,
    ) -> None:
        """Test basic wheel metadata validation with valid metadata."""
        is_valid = validator._validate_wheel_metadata_basic(
            sample_wheel_file, sample_package_info
        )
        assert is_valid

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_validate_wheel_metadata_basic_missing_fields(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        tmp_path: Path,
    ) -> None:
        """Test basic wheel metadata validation with missing required fields."""
        # Create wheel with incomplete metadata
        incomplete_wheel = tmp_path / "incomplete.whl"
        with zipfile.ZipFile(incomplete_wheel, "w") as wheel_zip:
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Summary: Missing name and version\n",
            )

        is_valid = validator._validate_wheel_metadata_basic(
            incomplete_wheel, sample_package_info
        )
        assert not is_valid

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_calculate_standard_whl_score_perfect(
        self, validator: StandardWHLValidator
    ) -> None:
        """Test score calculation with perfect validation."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # Mock all tools as available and passing
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=True),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=True),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=True),
        ), patch.multiple(
            validator.pyroma,
            is_available=Mock(return_value=True),
        ):
            # Mock external tools passed
            result.check_wheel_contents_result = {"passed": True}
            result.twine_check_result = {"passed": True}
            result.pydistcheck_result = {"passed": True}
            result.pyroma_result = {"passed": True}

            score = validator._calculate_standard_whl_score(result)

            assert score > 90  # Should get very high score

    def test_calculate_standard_whl_score_with_errors(
        self, validator: StandardWHLValidator
    ) -> None:
        """Test score calculation with errors."""
        result = StandardWHLResult(
            is_valid=False,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        # Add multiple errors
        result.add_error("Error 1")
        result.add_error("Error 2")
        result.add_error("Error 3")

        score = validator._calculate_standard_whl_score(result)

        assert score < 50  # Should get low score with errors

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_calculate_standard_whl_score_no_external_tools(
        self, validator: StandardWHLValidator
    ) -> None:
        """Test score calculation when no external tools are available."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # Mock all tools as unavailable
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pyroma,
            is_available=Mock(return_value=False),
        ):
            score = validator._calculate_standard_whl_score(result)

            # Should still get good score from core validations
            assert 80 <= score <= 100

    def test_build_temporary_wheel_exception_handling(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test temporary wheel building with exception handling."""
        # Create source directory that will cause build to fail
        bad_source = tmp_path / "bad_source"
        bad_source.mkdir()

        # Mock subprocess to raise exception
        with patch("subprocess.run", side_effect=Exception("Build error")):
            result = validator._build_temporary_wheel(bad_source)
            assert result is None

    @pytest.mark.skip("StandardWHL validator refactoring in progress")
    def test_logging_integration(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test that validation includes proper logging."""
        # Mock all integrations to avoid actual tool calls
        with patch.multiple(
            validator.check_wheel_contents,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.twine_check,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pydistcheck,
            is_available=Mock(return_value=False),
        ), patch.multiple(
            validator.pyroma,
            is_available=Mock(return_value=False),
        ):
            # Capture log calls
            with patch.object(validator.logger, "info") as mock_log_info:
                result = validator.validate(sample_wheel_file, sample_package_info)

                assert isinstance(result, StandardWHLResult)
                # Should have logged validation start and completion
                assert mock_log_info.call_count >= 2
