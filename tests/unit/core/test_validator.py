"""
Unit tests for MiriValidator class.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from miri_py.core.models import LabelledMessages
from miri_py.features.validate.engine.validator import MiriValidator, ValidationResult
from tests.unit.linter.checks.test_implementations import VALID_MANIFEST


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

    @patch("miri_py.features.validate.engine.validator.MiriValidator._has_miri_config")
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
        with (
            patch.object(self.validator, "_has_miri_config", return_value=False),
            patch.object(self.validator, "_find_package_directory", return_value=None),
        ):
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

    @patch("miri_py.features.validate.engine.validator.MiriValidator._has_miri_config")
    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._validate_structure"
    )
    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._validate_metadata_files"
    )
    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._validate_examples"
    )
    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._validate_pyproject_config"
    )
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
        mock_validate_structure.return_value = LabelledMessages(
            warnings=["structure warning"]
        )
        mock_validate_metadata.return_value = LabelledMessages()
        mock_validate_examples.return_value = LabelledMessages(errors=["example error"])
        mock_validate_pyproject.return_value = LabelledMessages(
            warnings=["config warning"]
        )

        result = self.validator.validate_project(Path("/fake/path"))

        assert not result.is_compliant  # Has errors
        assert "example error" in result.errors
        assert "structure warning" in result.warnings
        assert "config warning" in result.warnings

    def test_validate_metadata_no_package_dir(self):
        """Test metadata validation when package directory not found."""
        with patch.object(self.validator, "_find_package_directory", return_value=None):
            result = self.validator.validate_metadata(Path("/fake/path"))
            assert (
                result.is_compliant
            )  # Method returns compliant when no package dir found
            assert result.compliance_level == "metadata-only"

    def test_validate_examples_no_package_dir(self):
        """Test examples validation when package directory not found."""
        with patch.object(self.validator, "_find_package_directory", return_value=None):
            result = self.validator.validate_examples(Path("/fake/path"))
            assert result.is_compliant  # No errors, just no examples to validate
            assert result.compliance_level == "examples-only"

    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    def test_validate_structure_no_package_dir(self, mock_find_package):
        """Test structure validation when package directory not found."""
        mock_find_package.return_value = None

        found = self.validator._validate_structure(Path("/fake/path"))
        errors, warnings = found.errors, found.warnings

        assert "Could not find package directory" in errors
        assert len(warnings) == 0

    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    @patch("pathlib.Path.exists")
    def test_validate_structure_missing_required_dirs(
        self, mock_exists, mock_find_package
    ):
        """Test structure validation with missing required directories."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False  # All directories missing

        found = self.validator._validate_structure(Path("/fake/path"))
        errors = found.errors

        assert any("Missing required directory: examples" in error for error in errors)

    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    @patch("pathlib.Path.exists")
    def test_validate_metadata_files_no_metadata_dir(
        self, mock_exists, mock_find_package
    ):
        """Test metadata validation when metadata directory doesn't exist."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False

        found = self.validator._validate_metadata_files(Path("/fake/path"))
        errors, warnings = found.errors, found.warnings

        assert len(errors) == 0  # No errors for missing optional metadata
        assert any(
            "No agent-metadata directory found" in warning for warning in warnings
        )

    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    @patch("pathlib.Path.exists")
    def test_validate_examples_missing_examples_dir(
        self, mock_exists, mock_find_package
    ):
        """Test examples validation when examples directory is missing."""
        mock_find_package.return_value = Path("/fake/package")
        mock_exists.return_value = False

        found = self.validator._validate_examples(Path("/fake/path"))
        errors = found.errors

        assert "Missing examples directory" in errors

    @patch("pathlib.Path.exists")
    def test_validate_pyproject_config_no_file(self, mock_exists):
        """Test pyproject.toml validation when file doesn't exist."""
        mock_exists.return_value = False

        found = self.validator._validate_pyproject_config(Path("/fake/path"))
        errors = found.errors

        assert "Missing pyproject.toml" in errors

    def test_find_package_directory_src_layout(self):
        """Test finding package directory in src/ layout.

        The fixture now writes `__init__.py`. It did not, which meant the
        test passed under a policy where any directory counted as a
        package — the policy that let `src/<pkg>.egg-info/` be a
        candidate and made this method answer with `src` itself.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            src_dir = temp_path / "src"
            src_dir.mkdir()
            package_dir = src_dir / "my_package"
            package_dir.mkdir()
            (package_dir / "__init__.py").write_text("")

            result = self.validator._find_package_directory(temp_path)
            assert result == package_dir

    def test_find_package_directory_flat_layout(self):
        """Test finding package directory in flat layout."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            package_dir = temp_path / "my_package"
            package_dir.mkdir()
            (package_dir / "__init__.py").write_text("")

            result = self.validator._find_package_directory(temp_path)
            assert result == package_dir

    def test_a_directory_without_an_init_is_not_a_package(self):
        """The distinction the old policy could not make.

        Without it, a build artefact beside the real package defeats the
        search — which is how metadata ended up written to a path that
        never enters the wheel.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            (temp_path / "src" / "not_a_package").mkdir(parents=True)

            assert self.validator._find_package_directory(temp_path) is None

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

    @patch(
        "miri_py.features.validate.engine.validator.MiriValidator._find_package_directory"
    )
    def test_determine_compliance_level_no_package(self, mock_find_package):
        """Test compliance level when package directory not found."""
        mock_find_package.return_value = None

        level = self.validator._determine_compliance_level(Path("/fake"), [], [])

        assert level == "none"

    def test_generate_suggestions_with_errors(self):
        """Test suggestion generation based on errors."""
        errors = [
            "Missing examples/__init__.py",
            "Missing required quickstart.py example",
            "No MIRI configuration found",
        ]
        warnings = []

        suggestions = self.validator._generate_suggestions(errors, warnings)

        assert any("Run 'miri init'" in suggestion for suggestion in suggestions)

    def test_generate_suggestions_with_warnings(self):
        """Test suggestion generation based on warnings."""
        errors = []
        warnings = [
            "No agent-metadata directory found (will be auto-generated)",
            "Package data not configured for MIRI files",
        ]

        suggestions = self.validator._generate_suggestions(errors, warnings)

        assert any("Update pyproject.toml" in suggestion for suggestion in suggestions)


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


class TestMiriValidatorAdvanced:
    """Advanced test cases for MiriValidator methods."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = MiriValidator()

    def test_validate_file_against_schema_method(self):
        """Test file validation against schema method exists."""
        assert hasattr(self.validator, "validate_file_against_schema")
        assert callable(self.validator.validate_file_against_schema)

    def test_generate_validation_report_method(self):
        """Test validation report generation method exists."""
        assert hasattr(self.validator, "generate_validation_report")
        assert callable(self.validator.generate_validation_report)

    def test_suggest_auto_fixes_method(self):
        """Test auto-fix suggestions method exists."""
        assert hasattr(self.validator, "suggest_auto_fixes")
        assert callable(self.validator.suggest_auto_fixes)

    def test_private_methods_exist(self):
        """Test that all expected private methods exist."""
        private_methods = [
            "_has_miri_config",
            "_validate_structure",
            "_validate_metadata_files",
            "_validate_examples",
            "_validate_pyproject_config",
            "_find_package_directory",
            "_determine_compliance_level",
            "_generate_console_report",
            "_generate_markdown_report",
            "_generate_file_template",
            "_generate_suggestions",
        ]

        for method_name in private_methods:
            assert hasattr(self.validator, method_name)
            assert callable(getattr(self.validator, method_name))

    def test_console_report_generation(self, tmp_path):
        """The report carries the result's messages, not just its shape.

        This built a ValidationResult and then asserted only that the
        method exists — the result was never passed to anything, so the
        report could have rendered empty and the test would still pass.
        """
        result = ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=["Test warning"],
            suggestions=["Test suggestion"],
        )

        # A real directory: the report re-derives auto-fix suggestions,
        # so it reaches the filesystem for the project it describes.
        report = self.validator._generate_console_report(result, tmp_path)

        assert "Test warning" in report
        assert "Test suggestion" in report
        assert "Level: FULL" in report
        assert "PASS" in report

    def test_markdown_report_generation(self):
        """Test markdown report generation."""
        # Test method exists and is callable
        assert hasattr(self.validator, "_generate_markdown_report")
        assert callable(self.validator._generate_markdown_report)

    def test_file_template_generation(self):
        """Test file template generation."""
        # Test method exists and is callable
        assert hasattr(self.validator, "_generate_file_template")
        assert callable(self.validator._generate_file_template)

    def test_suggestions_generation(self):
        """Test suggestions generation."""
        errors = ["Missing file: test.json"]
        warnings = ["Optional file missing: changelog.md"]

        suggestions = self.validator._generate_suggestions(errors, warnings)

        assert isinstance(suggestions, list)

    def test_compliance_level_determination(self):
        """Test compliance level determination logic."""
        # Test method exists and is callable
        assert hasattr(self.validator, "_determine_compliance_level")
        assert callable(self.validator._determine_compliance_level)

    @patch("miri_py.features.validate.engine.validator.Path.read_text")
    @patch("miri_py.features.validate.engine.validator.Path.exists")
    def test_pyproject_config_validation(self, mock_exists, mock_read):
        """Test pyproject.toml validation."""
        mock_exists.return_value = True
        mock_read.return_value = """
        [project]
        name = "test-package"
        version = "1.0.0"
        """

        found = self.validator._validate_pyproject_config(Path("/test"))
        errors, warnings = found.errors, found.warnings

        assert isinstance(errors, list)
        assert isinstance(warnings, list)

    def test_strict_mode_behavior(self):
        """Test strict mode validator behavior."""
        strict_validator = MiriValidator(strict=True)
        assert strict_validator.strict

    def test_method_signatures(self):
        """Test that methods have expected signatures."""
        import inspect

        sig = inspect.signature(self.validator.validate_project)
        assert "project_path" in sig.parameters

        sig = inspect.signature(self.validator.validate_metadata)
        assert "project_path" in sig.parameters

    @patch("miri_py.features.validate.engine.validator.Path.exists")
    def test_validate_schemas_with_existing_path(self, mock_exists):
        """Test schema validation with existing path."""
        mock_exists.return_value = True

        with patch.object(self.validator, "_find_package_directory") as mock_find:
            mock_find.return_value = Path("/test/package")

            result = self.validator.validate_schemas(Path("/test"))
            assert isinstance(result, ValidationResult)

    @patch("miri_py.features.validate.engine.validator.Path.exists")
    def test_validate_metadata_with_existing_path(self, mock_exists):
        """Test metadata validation with existing path."""
        mock_exists.return_value = True

        with patch.object(self.validator, "_find_package_directory") as mock_find:
            mock_find.return_value = Path("/test/package")

            result = self.validator.validate_metadata(Path("/test"))
            assert isinstance(result, ValidationResult)

    def test_validation_methods_return_results(self):
        """Test that validation methods return ValidationResult objects."""
        with patch.object(self.validator, "_find_package_directory") as mock_find:
            mock_find.return_value = None

            result = self.validator.validate_metadata(Path("/test"))
            assert isinstance(result, ValidationResult)

            result = self.validator.validate_schemas(Path("/test"))
            assert isinstance(result, ValidationResult)

    def test_generate_report_formats(self):
        """Test report generation in different formats."""
        # Test method exists and is callable
        assert hasattr(self.validator, "generate_validation_report")
        assert callable(self.validator.generate_validation_report)


class TestValidateSchemas:
    """`validate_schemas` reports what the schemas found, and nothing else."""

    @staticmethod
    def project(tmp_path: Path, manifest: str) -> Path:
        """A project whose only metadata document is `sdk-manifest.json`.

        Args:
            tmp_path: Where to write it.
            manifest: The document's text.

        Returns:
            The project directory.
        """
        metadata = tmp_path / "src" / "pkg" / "agent-metadata"
        metadata.mkdir(parents=True)
        (metadata.parent / "__init__.py").write_text("")
        (metadata / "sdk-manifest.json").write_text(manifest)
        return tmp_path

    def test_a_valid_document_is_compliant(self, tmp_path: Path) -> None:
        """The result object's own fields were reported as errors.

        Args:
            tmp_path: The project directory.
        """
        valid = json.dumps(VALID_MANIFEST)

        result = MiriValidator().validate_schemas(self.project(tmp_path, valid))

        assert result.errors == []
        assert result.is_compliant

    def test_an_invalid_document_says_what_is_wrong(self, tmp_path: Path) -> None:
        """Each error is the schema's message, under the document's name.

        Args:
            tmp_path: The project directory.
        """
        result = MiriValidator().validate_schemas(self.project(tmp_path, "{}"))

        assert not result.is_compliant
        assert result.errors
        for error in result.errors:
            assert error.startswith("sdk-manifest.json: ")
            assert "is_compliant" not in error
