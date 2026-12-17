"""
Unit tests for CLI functions to boost coverage.
"""

from pathlib import Path
from unittest.mock import Mock, patch

from miri_py.core.models import ValidationResult
from miri_py.features.validate.cli.run import validate_command


class TestCLIFunctions:
    """Test cases for CLI functions."""

    @patch("miri_py.features.validate.service.validate.MiriValidator")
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

    @patch("miri_py.features.validate.service.validate.MiriValidator")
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

    @patch("miri_py.features.validate.service.validate.MiriValidator")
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

    @patch("miri_py.features.validate.service.validate.MiriValidator")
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
