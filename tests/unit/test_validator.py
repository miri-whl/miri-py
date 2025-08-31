"""
Unit tests for MiriValidator class.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, mock_open

import pytest

from miri_py.core.validator import MiriValidator, ValidationResult


class TestMiriValidator:
    """Test cases for MiriValidator."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = MiriValidator()

    def test_validator_initialization(self):
        """Test validator initialization."""
        assert self.validator is not None
        assert not self.validator.strict

        strict_validator = MiriValidator(strict=True)
        assert strict_validator.strict

    def test_validation_result_creation(self):
        """Test ValidationResult creation."""
        result = ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=[],
            suggestions=[],
        )

        assert result.is_compliant
        assert result.compliance_level == "full"
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
        assert len(result.suggestions) == 0

    @patch("miri_py.core.validator.MiriValidator._has_miri_config")
    def test_validate_project_no_config(self, mock_has_config):
        """Test validation when no MIRI config exists."""
        mock_has_config.return_value = False

        result = self.validator.validate_project(Path("/fake/path"))

        assert not result.is_compliant
        assert result.compliance_level == "none"
        assert "No MIRI configuration found" in result.errors[0]
        assert "Run 'miri init'" in result.suggestions[0]

    def test_quick_check_basic(self):
        """Test basic quick check functionality."""
        # Mock both _has_miri_config and _find_package_directory
        with patch.object(
            self.validator, "_has_miri_config", return_value=False
        ), patch.object(self.validator, "_find_package_directory", return_value=None):
            result = self.validator.quick_check(Path("/fake/path"))
            assert not result.is_compliant
            assert result.compliance_level == "none"

    def test_has_miri_config_no_file(self):
        """Test _has_miri_config when pyproject.toml doesn't exist."""
        fake_path = Path("/nonexistent/path")
        result = self.validator._has_miri_config(fake_path)
        assert not result

    @patch("pathlib.Path.exists")
    @patch("pathlib.Path.read_text")
    def test_has_miri_config_with_config(self, mock_read_text, mock_exists):
        """Test _has_miri_config when MIRI config exists."""
        mock_exists.return_value = True
        mock_read_text.return_value = "[tool.miri]\nenabled = true"

        result = self.validator._has_miri_config(Path("/fake/path"))
        assert result

    @patch("pathlib.Path.exists")
    @patch("pathlib.Path.read_text")
    def test_has_miri_config_without_config(self, mock_read_text, mock_exists):
        """Test _has_miri_config when MIRI config doesn't exist."""
        mock_exists.return_value = True
        mock_read_text.return_value = "[tool.other]\nconfig = true"

        result = self.validator._has_miri_config(Path("/fake/path"))
        assert not result

    @patch("miri_py.core.validator.MiriValidator._has_miri_config")
    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    @patch("miri_py.core.validator.MiriValidator._validate_structure")
    @patch("miri_py.core.validator.MiriValidator._validate_metadata_files")
    @patch("miri_py.core.validator.MiriValidator._validate_examples")
    @patch("miri_py.core.validator.MiriValidator._validate_pyproject_config")
    def test_validate_project_full_flow(
        self,
        mock_validate_pyproject,
        mock_validate_examples,
        mock_validate_metadata,
        mock_validate_structure,
        mock_find_package,
        mock_has_config,
    ):
        """Test full validation flow with mocked components."""
        # Setup mocks
        mock_has_config.return_value = True
        mock_find_package.return_value = Path("/fake/package")
        mock_validate_structure.return_value = ([], ["structure warning"])
        mock_validate_metadata.return_value = ([], [])
        mock_validate_examples.return_value = (["example error"], [])
        mock_validate_pyproject.return_value = ([], ["config warning"])

        result = self.validator.validate_project(Path("/fake/path"))

        assert not result.is_compliant  # Has errors
        assert "example error" in result.errors
        assert "structure warning" in result.warnings
        assert "config warning" in result.warnings

    def test_validate_metadata_no_package_dir(self):
        """Test metadata validation when package directory not found."""
        with patch.object(
            self.validator, "_find_package_directory", return_value=None
        ):
            result = self.validator.validate_metadata(Path("/fake/path"))
            assert not result.is_compliant
            assert "Could not find package directory" in result.errors

    def test_validate_examples_no_package_dir(self):
        """Test examples validation when package directory not found."""
        with patch.object(
            self.validator, "_find_package_directory", return_value=None
        ):
            result = self.validator.validate_examples(Path("/fake/path"))
            assert result.is_compliant  # No errors, just no examples to validate
            assert result.compliance_level == "examples-only"

    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    def test_validate_structure_no_package_dir(self, mock_find_package):
        """Test structure validation when package directory not found."""
        mock_find_package.return_value = None
        
        errors, warnings = self.validator._validate_structure(Path("/fake/path"))
        
        assert "Could not find package directory" in errors
        assert len(warnings) == 0

    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    @patch("pathlib.Path.exists")
    def test_validate_structure_missing_required_dirs(self, mock_exists, mock_find_package):
        """Test structure validation with missing required directories."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False  # All directories missing
        
        errors, warnings = self.validator._validate_structure(Path("/fake/path"))
        
        assert any("Missing required directory: examples" in error for error in errors)

    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    @patch("pathlib.Path.exists")
    def test_validate_metadata_files_no_metadata_dir(self, mock_exists, mock_find_package):
        """Test metadata validation when metadata directory doesn't exist."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False
        
        errors, warnings = self.validator._validate_metadata_files(Path("/fake/path"))
        
        assert len(errors) == 0  # No errors for missing optional metadata
        assert any("No agent-metadata directory found" in warning for warning in warnings)

    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    @patch("pathlib.Path.exists")
    def test_validate_examples_missing_examples_dir(self, mock_exists, mock_find_package):
        """Test examples validation when examples directory is missing."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False
        
        errors, warnings = self.validator._validate_examples(Path("/fake/path"))
        
        assert "Missing examples directory" in errors

    @patch("pathlib.Path.exists")
    def test_validate_pyproject_config_no_file(self, mock_exists):
        """Test pyproject.toml validation when file doesn't exist."""
        mock_exists.return_value = False
        
        errors, warnings = self.validator._validate_pyproject_config(Path("/fake/path"))
        
        assert "Missing pyproject.toml" in errors

    def test_find_package_directory_src_layout(self):
        """Test finding package directory in src/ layout."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            src_dir = temp_path / "src"
            src_dir.mkdir()
            package_dir = src_dir / "my_package"
            package_dir.mkdir()
            
            result = self.validator._find_package_directory(temp_path)
            assert result == package_dir

    def test_find_package_directory_flat_layout(self):
        """Test finding package directory in flat layout."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            package_dir = temp_path / "my_package"
            package_dir.mkdir()
            
            result = self.validator._find_package_directory(temp_path)
            assert result == package_dir

    def test_find_package_directory_not_found(self):
        """Test when package directory cannot be found."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            # Create directories that should be ignored
            (temp_path / "tests").mkdir()
            (temp_path / "docs").mkdir()
            
            result = self.validator._find_package_directory(temp_path)
            assert result is None

    def test_determine_compliance_level_with_errors(self):
        """Test compliance level determination when errors exist."""
        errors = ["Some error"]
        warnings = []
        
        level = self.validator._determine_compliance_level(
            Path("/fake"), errors, warnings
        )
        
        assert level == "none"

    @patch("miri_py.core.validator.MiriValidator._find_package_directory")
    def test_determine_compliance_level_no_package(self, mock_find_package):
        """Test compliance level when package directory not found."""
        mock_find_package.return_value = None
        
        level = self.validator._determine_compliance_level(
            Path("/fake"), [], []
        )
        
        assert level == "none"

    def test_generate_suggestions_with_errors(self):
        """Test suggestion generation based on errors."""
        errors = [
            "Missing required directory: examples",
            "Missing pyproject.toml",
            "No MIRI configuration found"
        ]
        warnings = []
        
        suggestions = self.validator._generate_suggestions(errors, warnings)
        
        assert any("Create examples directory" in suggestion for suggestion in suggestions)
        assert any("Create pyproject.toml" in suggestion for suggestion in suggestions)
        assert any("Run 'miri init'" in suggestion for suggestion in suggestions)

    def test_generate_suggestions_with_warnings(self):
        """Test suggestion generation based on warnings."""
        errors = []
        warnings = [
            "Missing optional directory: docs",
            "Low test coverage"
        ]
        
        suggestions = self.validator._generate_suggestions(errors, warnings)
        
        assert any("Consider adding docs directory" in suggestion for suggestion in suggestions)


class TestValidationResult:
    """Test cases for ValidationResult dataclass."""

    def test_compliant_result(self):
        """Test creating a compliant result."""
        result = ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=["Minor warning"],
            suggestions=[],
        )

        assert result.is_compliant
        assert result.compliance_level == "full"
        assert len(result.errors) == 0
        assert len(result.warnings) == 1
        assert result.warnings[0] == "Minor warning"

    def test_non_compliant_result(self):
        """Test creating a non-compliant result."""
        result = ValidationResult(
            is_compliant=False,
            compliance_level="none",
            errors=["Critical error", "Another error"],
            warnings=["Warning"],
            suggestions=["Fix this", "Do that"],
        )

        assert not result.is_compliant
        assert result.compliance_level == "none"
        assert len(result.errors) == 2
        assert len(result.warnings) == 1
        assert len(result.suggestions) == 2
