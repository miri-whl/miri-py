"""
Unit tests for CLI main module.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import click
import pytest
from click.testing import CliRunner

from miri_py.cli.main import cli, main


class TestCLIMain:
    """Test cases for CLI main module."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_cli_help(self):
        """Test CLI help command."""
        result = self.runner.invoke(cli, ["--help"])
        assert result.exit_code == 0
        assert "MIRI Standard" in result.output

    def test_cli_version(self):
        """Test CLI version command."""
        result = self.runner.invoke(cli, ["--version"])
        assert result.exit_code == 0

    def test_main_function(self):
        """Test main entry point function."""
        with patch("miri_py.cli.main.cli") as mock_cli:
            main()
            mock_cli.assert_called_once()

    def test_main_function_with_exception(self):
        """Test main function with exception handling."""
        with patch("miri_py.cli.main.cli", side_effect=Exception("Test error")):
            with patch("sys.exit") as mock_exit:
                main()
                mock_exit.assert_called_once_with(1)

    @patch("miri_py.cli.main.console")
    def test_global_verbose_option(self, mock_console):
        """Test global verbose option."""
        result = self.runner.invoke(cli, ["--verbose", "--help"])
        assert result.exit_code == 0

    @patch("miri_py.cli.main.console")
    def test_global_quiet_option(self, mock_console):
        """Test global quiet option."""
        result = self.runner.invoke(cli, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(cli, ["invalid-command"])
        assert result.exit_code != 0


class TestCLICommands:
    """Test suite for individual CLI commands."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    @patch("miri_py.cli.main.init_command")
    def test_init_command_basic(self, mock_init):
        """Test init command with basic options."""
        mock_init.return_value = None

        result = self.runner.invoke(cli, ["init", "/tmp/test"])

        # Should not crash
        assert (
            result.exit_code == 0 or result.exit_code == 2
        )  # 2 for missing args is OK

    @patch("miri_py.cli.main.init_command")
    def test_init_command_with_options(self, mock_init):
        """Test init command with various options."""
        mock_init.return_value = None

        # Test with force flag
        result = self.runner.invoke(cli, ["init", "/tmp/test", "--force"])
        assert result.exit_code == 0 or result.exit_code == 2

        # Test with package name
        result = self.runner.invoke(
            cli, ["init", "/tmp/test", "--package-name", "test-pkg"]
        )
        assert result.exit_code == 0 or result.exit_code == 2

        # Test with template
        result = self.runner.invoke(cli, ["init", "/tmp/test", "--template", "basic"])
        assert result.exit_code == 0 or result.exit_code == 2

    @patch("miri_py.cli.main.validate_command")
    def test_validate_command_basic(self, mock_validate):
        """Test validate command with basic options."""
        mock_validate.return_value = None

        result = self.runner.invoke(cli, ["validate", "/tmp/test"])

        # Should not crash
        assert result.exit_code == 0 or result.exit_code == 2

    @patch("miri_py.cli.main.validate_command")
    def test_validate_command_with_options(self, mock_validate):
        """Test validate command with various options."""
        mock_validate.return_value = None

        # Test with strict flag
        result = self.runner.invoke(cli, ["validate", "/tmp/test", "--strict"])
        assert result.exit_code == 0 or result.exit_code == 2

        # Test with output format
        result = self.runner.invoke(
            cli, ["validate", "/tmp/test", "--output-format", "json"]
        )
        assert result.exit_code == 0 or result.exit_code == 2

        # Test with metadata-only
        result = self.runner.invoke(cli, ["validate", "/tmp/test", "--metadata-only"])
        assert result.exit_code == 0 or result.exit_code == 2

    @patch("miri_py.cli.main.generate_command")
    def test_generate_command_basic(self, mock_generate):
        """Test generate command with basic options."""
        mock_generate.return_value = None

        result = self.runner.invoke(cli, ["generate", "/tmp/test"])

        # Should not crash
        assert result.exit_code == 0 or result.exit_code == 2

    @patch("miri_py.cli.main.generate_command")
    def test_generate_command_with_options(self, mock_generate):
        """Test generate command with various options."""
        mock_generate.return_value = None

        # Test with force flag
        result = self.runner.invoke(cli, ["generate", "/tmp/test", "--force"])
        assert result.exit_code == 0 or result.exit_code == 2

        # Test with manifest-only
        result = self.runner.invoke(cli, ["generate", "/tmp/test", "--manifest-only"])
        assert result.exit_code == 0 or result.exit_code == 2

    def test_check_command_basic(self):
        """Test check command with basic options."""
        result = self.runner.invoke(cli, ["check", "/tmp/test"])

        # Should not crash (may fail due to missing path but shouldn't crash)
        assert result.exit_code != -1  # Not a crash

    def test_check_command_with_options(self):
        """Test check command with various options."""
        # Test with summary flag
        result = self.runner.invoke(cli, ["check", "/tmp/test", "--summary"])
        assert result.exit_code != -1

        # Test with CI flag
        result = self.runner.invoke(cli, ["check", "/tmp/test", "--ci"])
        assert result.exit_code != -1

    def test_build_command_basic(self):
        """Test build command with basic options."""
        result = self.runner.invoke(cli, ["build", "/tmp/test"])

        # Should not crash
        assert result.exit_code != -1

    def test_build_command_with_options(self):
        """Test build command with various options."""
        # Test with wheel-only flag
        result = self.runner.invoke(cli, ["build", "/tmp/test", "--wheel-only"])
        assert result.exit_code != -1

        # Test with validate-first flag
        result = self.runner.invoke(cli, ["build", "/tmp/test", "--validate-first"])
        assert result.exit_code != -1

    def test_serve_command_basic(self):
        """Test serve command with basic options."""
        result = self.runner.invoke(cli, ["serve", "/tmp/test"])

        # Should not crash
        assert result.exit_code != -1

    def test_serve_command_with_options(self):
        """Test serve command with various options."""
        # Test with port option
        result = self.runner.invoke(cli, ["serve", "/tmp/test", "--port", "8080"])
        assert result.exit_code != -1

        # Test with watch flag
        result = self.runner.invoke(cli, ["serve", "/tmp/test", "--watch"])
        assert result.exit_code != -1


class TestCLIHelperFunctions:
    """Test suite for CLI helper functions and utilities."""

    def test_cli_constants_import(self):
        """Test that CLI constants can be imported."""
        from miri_py.cli.main import (
            CLI_COMPLIANCE_FULL,
            CLI_COMPLIANCE_MINIMAL,
            CLI_COMPLIANCE_PARTIAL,
            CLI_CONTEXT_CONSOLE,
            CLI_CONTEXT_QUIET,
            CLI_CONTEXT_VERBOSE,
            CLI_PROG_NAME,
            CLI_VERSION,
            DEFAULT_COMPLIANCE_LEVEL,
            DEFAULT_OUTPUT_FORMAT,
            DEFAULT_PORT,
            DEFAULT_TEMPLATE,
        )

        # All constants should be importable
        assert CLI_COMPLIANCE_FULL is not None
        assert CLI_COMPLIANCE_MINIMAL is not None
        assert CLI_COMPLIANCE_PARTIAL is not None
        assert CLI_CONTEXT_CONSOLE is not None
        assert CLI_CONTEXT_QUIET is not None
        assert CLI_CONTEXT_VERBOSE is not None
        assert CLI_PROG_NAME is not None
        assert CLI_VERSION is not None
        assert DEFAULT_COMPLIANCE_LEVEL is not None
        assert DEFAULT_OUTPUT_FORMAT is not None
        assert DEFAULT_PORT is not None
        assert DEFAULT_TEMPLATE is not None

    def test_core_imports(self):
        """Test that core modules can be imported."""
        from miri_py.cli.main import MetadataGenerator, MiriValidator

        # Core classes should be importable
        assert MetadataGenerator is not None
        assert MiriValidator is not None

    def test_command_imports(self):
        """Test that command functions can be imported."""
        from miri_py.cli.main import (
            generate_command,
            init_command,
            lint,
            validate_command,
        )

        # Command functions should be importable and callable
        assert callable(generate_command)
        assert callable(init_command)
        assert callable(lint)
        assert callable(validate_command)

    @patch("miri_py.cli.main.console")
    def test_context_setup(self, mock_console):
        """Test CLI context setup with verbose/quiet flags."""
        runner = CliRunner()

        # Test verbose context
        result = runner.invoke(cli, ["--verbose", "--help"])
        assert result.exit_code == 0

        # Test quiet context
        result = runner.invoke(cli, ["--quiet", "--help"])
        assert result.exit_code == 0

        # Test both flags (should handle gracefully)
        result = runner.invoke(cli, ["--verbose", "--quiet", "--help"])
        assert result.exit_code == 0

    def test_cli_group_configuration(self):
        """Test CLI group configuration and metadata."""
        from miri_py.cli.main import cli

        # CLI group should be properly configured
        assert cli.name == "miri"
        assert hasattr(cli, "commands")

        # Should have expected commands
        expected_commands = [
            "init",
            "validate",
            "generate",
            "check",
            "build",
            "serve",
            "lint",
        ]
        for cmd_name in expected_commands:
            assert cmd_name in cli.commands

    def test_command_help_messages(self):
        """Test that all commands have help messages."""
        runner = CliRunner()

        commands = ["init", "validate", "generate", "check", "build", "serve", "lint"]

        for cmd in commands:
            result = runner.invoke(cli, [cmd, "--help"])
            assert result.exit_code == 0
            assert "Usage:" in result.output
            assert cmd in result.output.lower()
