"""
Unit tests for CLI functions to boost coverage.
"""

from pathlib import Path
from unittest.mock import Mock, patch

from miri_py.cli.generate import generate_command
from miri_py.cli.init import init_command
from miri_py.cli.validate import validate_command
from miri_py.core.models import ValidationResult


class TestCLIFunctions:
    """Test cases for CLI functions."""

    @patch("miri_py.cli.validate.MiriValidator")
    def test_validate_command_basic(self, mock_validator_class):
        """Test basic validate command function."""
        # Mock the validator
        mock_validator = Mock()
        mock_validator.validate_project.return_value = ValidationResult(
            is_compliant=True,
            compliance_level="full",
        )
        mock_validator_class.return_value = mock_validator

        # Test the function directly
        result = validate_command(project_path=Path("."))

        # Should call validator and return success
        mock_validator.validate_project.assert_called_once()
        assert result == 0

    @patch("miri_py.cli.validate.MiriValidator")
    def test_validate_command_with_errors(self, mock_validator_class):
        """Test validate command with validation errors."""
        # Mock the validator with errors
        mock_validator = Mock()
        mock_validator.validate_project.return_value = ValidationResult(
            is_compliant=False,
            compliance_level="none",
            errors=["Missing required file"],
            warnings=["Optional file missing"],
            suggestions=["Add the missing file"],
        )
        mock_validator_class.return_value = mock_validator

        # Test the function
        result = validate_command(project_path=Path("."))

        # Should call validator and return error code
        mock_validator.validate_project.assert_called_once()
        assert result == 1

    @patch("miri_py.cli.validate.MiriValidator")
    def test_validate_command_strict_mode(self, mock_validator_class):
        """Test validate command in strict mode."""
        # Mock the validator
        mock_validator = Mock()
        mock_validator.validate_project.return_value = ValidationResult(
            is_compliant=True,
            compliance_level="full",
        )
        mock_validator_class.return_value = mock_validator

        # Test strict mode
        result = validate_command(strict=True, project_path=Path("."))

        # Should call validator with strict=True
        mock_validator_class.assert_called_with(strict=True)
        assert result == 0

    @patch("miri_py.cli.init.ProjectTemplates")
    @patch("miri_py.cli.init._detect_package_name")
    @patch("miri_py.cli.init.locate_named_package")
    @patch("pathlib.Path.write_text")
    @patch("pathlib.Path.exists")
    @patch("pathlib.Path.mkdir")
    def test_init_command_basic(
        self,
        mock_mkdir,
        mock_exists,
        mock_write_text,
        mock_find_pkg,
        mock_detect_name,
        mock_templates,
    ):
        """Test basic init command function."""
        mock_exists.return_value = False  # pyproject.toml doesn't exist
        mock_detect_name.return_value = "test-package"
        mock_find_pkg.return_value = Path("./test-package")
        mock_template_instance = Mock()
        mock_template_instance.create_project_structure.return_value = True
        mock_templates.return_value = mock_template_instance

        # Test the function with package name
        result = init_command(package_name="test-package")

        # Should not crash and return success
        assert result == 0

    @patch("miri_py.cli.init.ProjectTemplates")
    @patch("miri_py.cli.init._detect_package_name")
    @patch("miri_py.cli.init.locate_named_package")
    @patch("pathlib.Path.exists")
    def test_init_command_existing_project(
        self, mock_exists, mock_find_pkg, mock_detect_name, mock_templates
    ):
        """Test init command on existing project."""
        mock_exists.return_value = True  # pyproject.toml exists
        mock_detect_name.return_value = "test-package"
        mock_find_pkg.return_value = Path("./test-package")
        mock_template_instance = Mock()
        mock_templates.return_value = mock_template_instance

        # Test the function with package name
        result = init_command(package_name="test-package")

        # Should handle existing project (return 1 for existing config)
        assert result == 1

    @patch("miri_py.cli.generate.MetadataGenerator")
    def test_generate_command_basic(self, mock_generator_class):
        """Test basic generate command function."""
        # Mock the generator
        # The generator owns the plan AND its execution, so a double
        # has to supply both: generation now runs the plan rather than
        # re-listing the steps at the CLI layer.
        mock_generator = Mock()
        mock_generator.output_dir = Path("./agent-metadata")
        mock_generator.plan_metadata.return_value = _fake_plan()
        mock_generator.generate_all_metadata.return_value = {
            "sdk-manifest.json": True,
            "usage-patterns.json": True,
        }
        mock_generator_class.return_value = mock_generator

        # Test the function
        result = generate_command(project_path=Path("."))

        # Should call generator and return success
        mock_generator_class.assert_called_once()
        assert result == 0

    @patch("miri_py.cli.generate.MetadataGenerator")
    def test_generate_command_manifest_only(self, mock_generator_class):
        """Test generate command for manifest only."""
        # Mock the generator
        mock_generator = Mock()
        mock_generator.generate_sdk_manifest.return_value = {"name": "test"}
        mock_generator_class.return_value = mock_generator

        # Test manifest only
        result = generate_command(manifest_only=True, project_path=Path("."))

        # Should call generator
        mock_generator_class.assert_called_once()
        assert result == 0

    @patch("miri_py.cli.generate.MetadataGenerator")
    def test_generate_command_with_error(self, mock_generator_class):
        """Test generate command when generator raises error."""
        # Mock the generator to raise an error
        mock_generator = Mock()
        mock_generator.generate_all.side_effect = Exception("Generation failed")
        mock_generator_class.return_value = mock_generator

        # Test the function
        result = generate_command(project_path=Path("."))

        # Should handle error and return error code
        assert result == 1

    @patch("miri_py.cli.validate.MiriValidator")
    def test_validate_command_json_output(self, mock_validator_class):
        """Test validate command with JSON output."""
        # Mock the validator
        mock_validator = Mock()
        mock_validator.validate_project.return_value = ValidationResult(
            is_compliant=True,
            compliance_level="full",
        )
        mock_validator_class.return_value = mock_validator

        # Test JSON output
        result = validate_command(output="json", project_path=Path("."))

        # Should call validator
        mock_validator.validate_project.assert_called_once()
        assert result == 0

    @patch("miri_py.cli.generate.MetadataGenerator")
    def test_generate_command_force_mode(self, mock_generator_class):
        """Test generate command with force flag."""
        # Mock the generator
        mock_generator = Mock()
        mock_generator.output_dir = Path("./agent-metadata")
        mock_generator.plan_metadata.return_value = _fake_plan()
        mock_generator.generate_all_metadata.return_value = {
            "sdk-manifest.json": True,
            "usage-patterns.json": True,
        }
        mock_generator_class.return_value = mock_generator

        # Test force mode
        result = generate_command(force=True, project_path=Path("."))

        # Should call generator with force=True
        mock_generator_class.assert_called_with(
            project_path=Path("."), output_dir=None, force=True
        )
        assert result == 0


def _fake_plan() -> list:
    """A minimal generation plan for command-level doubles.

    Returns:
        Two planned documents — enough for the CLI layer, which reads
        only the plan's length and each entry's name.
    """
    from miri_py.core.generator import PlannedAction, PlannedDocument

    return [
        PlannedDocument(
            name="sdk-manifest.json",
            path="agent-metadata/sdk-manifest.json",
            action=PlannedAction.WRITE,
        ),
        PlannedDocument(
            name="usage-patterns.json",
            path="agent-metadata/usage-patterns.json",
            action=PlannedAction.WRITE,
        ),
    ]


class TestContextNarrowing:
    """`MIRIContext.of` — one answer to "how do I read ctx.obj".

    Commands narrowed it four ways: `ctx.obj` bare (which raises when a
    command is invoked directly, as tests do), `getattr(ctx.obj, "x",
    default)` with a per-site default, `ctx.obj is not None and
    ctx.obj.x`, and `getattr(ctx.obj, "console", None) or Console()`.
    Whether a command survived direct invocation depended on which shape
    its author copied.
    """

    def test_a_command_invoked_without_the_group_gets_defaults(self):
        """The direct path must not raise.

        `ctx.obj` is None whenever a command is invoked outside the
        group, which is every `CliRunner().invoke(command, …)` in this
        suite.
        """
        import click

        from miri_py.cli.main import MIRIContext

        settings = MIRIContext.of(click.Context(click.Command("x")))

        assert settings.verbose is False
        assert settings.json_output is False
        assert settings.console is not None

    def test_the_group_s_context_passes_through(self):
        """A real context must not be replaced by a default one."""
        import click

        from miri_py.cli.main import MIRIContext

        ctx = click.Context(click.Command("x"))
        ctx.obj = MIRIContext()
        ctx.obj.json_output = True

        assert MIRIContext.of(ctx).json_output is True

    def test_narrowing_survives_the_dash_m_double_import(self):
        """`python -m miri_py.cli.main` makes this module `__main__`.

        `__main__.MIRIContext` and `miri_py.cli.main.MIRIContext` are then
        two distinct classes. An `isinstance` narrowing fails there and
        hands back a default — which dropped `--json` and made the
        machine channel emit prose. Simulated with a stand-in carrying
        the same attributes.
        """
        import click

        from miri_py.cli.main import MIRIContext

        class Impostor:
            """A MIRIContext from a differently-imported module."""

            def __init__(self) -> None:
                self.console = None
                self.verbose = False
                self.quiet = False
                self.json_output = True
                self.config: dict = {}

        ctx = click.Context(click.Command("x"))
        ctx.obj = Impostor()

        assert MIRIContext.of(ctx).json_output is True, (
            "narrowing rejected a context from a second import of its own "
            "module and substituted defaults"
        )
