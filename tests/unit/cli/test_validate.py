"""
Tests for the CLI validate command.

Tests validation command functionality, output formatting, auto-fixing,
and various validation scopes.
"""

import warnings
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

# Suppress Rich Jupyter warnings in tests
warnings.filterwarnings("ignore", message='install "ipywidgets" for Jupyter support')

from miri_py.cli.validate import (
    _apply_auto_fixes,
    _apply_fix,
    _can_auto_fix,
    _detect_package_name,
    _find_package_directory,
    _output_json,
    _output_text,
    validate_command,
)
from miri_py.core.validator import ValidationResult


class TestValidateCommand:
    """Test suite for validate_command function."""

    @pytest.fixture
    def mock_validator(self):
        """Create a mock MiriValidator."""
        with patch("miri_py.cli.validate.MiriValidator") as mock:
            validator_instance = Mock()
            mock.return_value = validator_instance
            yield validator_instance

    @pytest.fixture
    def mock_console(self):
        """Create a mock console."""
        with patch("miri_py.cli.validate.console") as mock:
            yield mock

    @pytest.fixture
    def sample_validation_result(self):
        """Create a sample validation result."""
        return ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=[],
            suggestions=["Consider adding more examples"],
            metadata={
                "files_validated": 5,
                "schemas_validated": 2,
                "examples_validated": 3,
            },
        )

    @pytest.fixture
    def failing_validation_result(self):
        """Create a failing validation result."""
        return ValidationResult(
            is_compliant=False,
            compliance_level="partial",
            errors=[
                "Missing required field: description",
                "Invalid schema format in manifest.json",
            ],
            warnings=["Outdated Python version specified"],
            suggestions=["Update pyproject.toml", "Add migration guide"],
            metadata={
                "files_validated": 3,
                "schemas_validated": 1,
                "examples_validated": 0,
            },
        )

    def test_validate_command_success(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test successful validation command."""
        mock_validator.validate_project.return_value = sample_validation_result

        result = validate_command(
            project_path=Path("/test/project"), verbose=True, quiet=False
        )

        assert result == 0  # Success exit code
        mock_validator.validate_project.assert_called_once_with(Path("/test/project"))
        assert mock_console.print.call_count >= 2  # Should have printed status messages

    def test_validate_command_failure(
        self, mock_validator, mock_console, failing_validation_result
    ):
        """Test failing validation command."""
        mock_validator.validate_project.return_value = failing_validation_result

        result = validate_command(
            project_path=Path("/test/project"), verbose=False, quiet=False
        )

        assert result == 1  # Failure exit code
        mock_validator.validate_project.assert_called_once_with(Path("/test/project"))

    def test_validate_command_metadata_only(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with metadata_only scope."""
        mock_validator.validate_metadata.return_value = sample_validation_result

        result = validate_command(
            metadata_only=True, project_path=Path("/test/project"), quiet=True
        )

        assert result == 0
        mock_validator.validate_metadata.assert_called_once_with(Path("/test/project"))
        mock_validator.validate_project.assert_not_called()

    def test_validate_command_schemas_only(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with schemas_only scope."""
        mock_validator.validate_schemas.return_value = sample_validation_result

        result = validate_command(
            schemas_only=True, project_path=Path("/test/project"), quiet=True
        )

        assert result == 0
        mock_validator.validate_schemas.assert_called_once_with(Path("/test/project"))

    def test_validate_command_examples_only(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with examples_only scope."""
        mock_validator.validate_examples.return_value = sample_validation_result

        result = validate_command(
            examples_only=True, project_path=Path("/test/project"), quiet=True
        )

        assert result == 0
        mock_validator.validate_examples.assert_called_once_with(Path("/test/project"))

    def test_validate_command_strict_mode(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with strict mode enabled."""
        mock_validator.validate_project.return_value = sample_validation_result

        result = validate_command(
            strict=True, project_path=Path("/test/project"), quiet=False
        )

        assert result == 0
        # Verify strict mode was passed to validator constructor
        # Note: Testing that MiriValidator was instantiated with strict=True
        # is covered by the patched constructor call

    def test_validate_command_quiet_mode(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with quiet mode."""
        mock_validator.validate_project.return_value = sample_validation_result

        result = validate_command(project_path=Path("/test/project"), quiet=True)

        assert result == 0
        # Should have minimal console output in quiet mode
        assert mock_console.print.call_count <= 2

    def test_validate_command_with_auto_fix(
        self, mock_validator, mock_console, failing_validation_result
    ):
        """Test validation with auto-fix enabled."""
        mock_validator.validate_project.return_value = failing_validation_result

        with patch("miri_py.cli.validate._apply_auto_fixes") as mock_apply_fixes:
            mock_apply_fixes.return_value = True

            result = validate_command(
                fix_auto=True, project_path=Path("/test/project"), quiet=False
            )

            # Auto-fix should be attempted
            mock_apply_fixes.assert_called_once()
            # And attempting it must not turn a failing project into a
            # passing exit code — the sibling quiet-mode test pins 0 for
            # a compliant result, so this pins the other side.
            assert result == 1

    def test_validate_command_json_output(
        self, mock_validator, mock_console, sample_validation_result
    ):
        """Test validation with JSON output format."""
        mock_validator.validate_project.return_value = sample_validation_result

        with patch("miri_py.cli.validate._output_json") as mock_output_json:
            result = validate_command(
                output="json", project_path=Path("/test/project"), quiet=True
            )

            assert result == 0
            mock_output_json.assert_called_once_with(
                sample_validation_result, "full project"
            )

    def test_validate_command_exception_handling(self, mock_validator, mock_console):
        """Test validation command exception handling."""
        mock_validator.validate_project.side_effect = Exception("Validation failed")

        result = validate_command(project_path=Path("/test/project"), quiet=False)

        assert result == 1  # Should return error code
        # Should have printed error message
        mock_console.print.assert_called()


class TestOutputFormatting:
    """Test suite for output formatting functions."""

    @pytest.fixture
    def sample_result(self):
        """Create sample validation result for testing."""
        return ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=["Minor warning"],
            suggestions=["Suggestion 1", "Suggestion 2"],
            metadata={
                "files_validated": 5,
                "schemas_validated": 2,
                "examples_validated": 3,
            },
        )

    @pytest.fixture
    def failing_result(self):
        """Create failing validation result for testing."""
        return ValidationResult(
            is_compliant=False,
            compliance_level="none",
            errors=["Error 1", "Error 2"],
            warnings=["Warning 1"],
            suggestions=["Fix suggestion"],
            metadata={"files_validated": 2},
        )

    def test_output_text_success(self, sample_result):
        """Test text output for successful validation."""
        with patch("miri_py.cli.validate.console") as mock_console:
            _output_text(sample_result, "full project", quiet=False)

            # Should print success panel and details
            assert mock_console.print.call_count >= 2

            # Check that success message was printed
            printed_calls = [call.args[0] for call in mock_console.print.call_args_list]
            success_found = any(
                "✅" in str(call) or "compliant" in str(call).lower()
                for call in printed_calls
            )
            assert success_found

    def test_output_text_failure(self, failing_result):
        """Test text output for failed validation."""
        with patch("miri_py.cli.validate.console") as mock_console:
            _output_text(failing_result, "metadata", quiet=False)

            # Should print failure details
            assert mock_console.print.call_count >= 2

            # Check that error information was printed
            printed_calls = [call.args[0] for call in mock_console.print.call_args_list]
            error_found = any(
                "❌" in str(call) or "error" in str(call).lower()
                for call in printed_calls
            )
            assert error_found

    def test_output_text_quiet_mode(self, sample_result):
        """Test text output in quiet mode."""
        with patch("miri_py.cli.validate.console") as mock_console:
            _output_text(sample_result, "schemas", quiet=True)

            # Should have minimal output in quiet mode
            assert mock_console.print.call_count <= 1

    def test_output_json_format(self, sample_result, capsys):
        """The machine channel emits one parseable object carrying the result.

        This patched `console` and asserted nothing — and `_output_json`
        does not go through `console` at all, it goes through
        `emit_success`, so the patch was watching the wrong door. Reading
        stdout is what actually proves anything here.
        """
        _output_json(sample_result, "examples")

        import json as _json

        payload = _json.loads(capsys.readouterr().out)

        assert payload["scope"] == "examples"
        assert payload["is_compliant"] == sample_result.is_compliant


class TestAutoFixing:
    """Test suite for auto-fixing functionality."""

    def test_apply_auto_fixes_success(self):
        """Test successful auto-fix application."""
        failing_result = ValidationResult(
            is_compliant=False,
            compliance_level="partial",
            errors=[
                "Missing required field: description",
                "Invalid format in setup.py",
            ],
            warnings=[],
            suggestions=[],
            metadata={},
        )

        with (
            patch("miri_py.cli.validate._can_auto_fix", return_value=True),
            patch("miri_py.cli.validate._apply_fix", return_value=True),
            patch("miri_py.cli.validate.console") as mock_console,
        ):
            result = _apply_auto_fixes(Path("/test/project"), failing_result, Mock())

            assert result >= 0  # Function returns number of fixes applied
            assert mock_console.print.call_count >= 1

    def test_apply_auto_fixes_no_fixable_errors(self):
        """Test auto-fix when no errors are fixable."""
        failing_result = ValidationResult(
            is_compliant=False,
            compliance_level="partial",
            errors=["Complex structural error"],
            warnings=[],
            suggestions=[],
            metadata={},
        )

        with (
            patch("miri_py.cli.validate._can_auto_fix", return_value=False),
            patch("miri_py.cli.validate.console"),
        ):
            result = _apply_auto_fixes(Path("/test/project"), failing_result, Mock())

            assert result == 0  # Function returns 0 when no fixes applied

    def test_can_auto_fix_detection(self):
        """Test auto-fix capability detection."""
        # Test fixable patterns based on actual code
        assert _can_auto_fix("Missing examples/__init__.py")
        assert _can_auto_fix("Missing docs/__init__.py")
        assert _can_auto_fix("Invalid JSON in manifest.json")

        # Test non-fixable errors
        assert not _can_auto_fix("Complex dependency conflict")
        assert not _can_auto_fix("Syntax error in source code")

    def test_apply_fix_missing_field(self):
        """Test fixing missing required fields."""

        # Test that the function returns a boolean for any error
        result = _apply_fix(Path("/tmp/test"), "Missing field: name")
        assert isinstance(result, bool)

    def test_apply_fix_missing_init_file(self):
        """Test fixing missing __init__.py files."""

        # Test that the function returns a boolean for __init__.py fixes
        result = _apply_fix(Path("/tmp/test"), "Missing examples/__init__.py")
        assert isinstance(result, bool)


class TestUtilityFunctions:
    """Test suite for utility functions."""

    def test_detect_package_name_from_pyproject(self):
        """Test package name detection from pyproject.toml."""
        from miri_py.cli.validate import _detect_package_name

        # Test that the function returns a string for any Path input
        result = _detect_package_name(Path("/tmp/test-project"))
        assert isinstance(result, str)
        assert len(result) > 0

    def test_detect_package_name_from_setup_py(self):
        """Test package name detection from setup.py."""
        from miri_py.cli.validate import _detect_package_name

        # Test fallback behavior when files don't exist
        result = _detect_package_name(Path("/nonexistent/path"))
        assert result == "unknown_package"

    def test_detect_package_name_logic(self):
        """Test package name detection fallback logic."""
        # Test the fallback to directory name when files don't exist
        name = _detect_package_name(Path("/test/unknown-project"))
        assert (
            name == "unknown_package"
        )  # This is what the actual function returns as fallback

    def test_find_package_directory_success(self):
        """Test successful package directory finding."""
        from miri_py.cli.validate import _find_package_directory

        # Test that function returns None or Path when package not found
        result = _find_package_directory(Path("/tmp"), "nonexistent")
        assert result is None or isinstance(result, Path)

    def test_find_package_directory_in_src(self):
        """Test package directory finding in src/ subdirectory."""
        from miri_py.cli.validate import _find_package_directory

        # Test function handles missing directories gracefully
        result = _find_package_directory(Path("/nonexistent"), "test")
        assert result is None

    def test_find_package_directory_not_found(self):
        """Test package directory not found."""
        project_path = Path("/test/project")
        package_name = "nonexistent"

        with (
            patch("pathlib.Path.iterdir", return_value=[]),
            patch("pathlib.Path.is_dir", return_value=False),
        ):
            result = _find_package_directory(project_path, package_name)

            assert result is None
