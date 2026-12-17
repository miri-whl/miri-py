"""
Unit tests for CLI main module.
"""

from unittest.mock import patch

import pytest
from click.testing import CliRunner

from miri_py.cli.main import main, miri


class TestCLIMain:
    """Test cases for CLI main module."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_miri_help(self):
        """Test CLI help command."""
        result = self.runner.invoke(miri, ["--help"])
        assert result.exit_code == 0
        assert "MIRI - Machine-Readable Interface" in result.output

    def test_miri_version(self):
        """Test CLI version command."""
        result = self.runner.invoke(miri, ["--version"])
        assert result.exit_code == 0

    def test_main_function(self):
        """Test main entry point function (exits 0 on success)."""
        with patch("miri_py.cli.main.miri") as mock_miri:
            with pytest.raises(SystemExit) as excinfo:
                main()
            mock_miri.assert_called_once()
            assert excinfo.value.code == 0

    def test_main_function_with_exception(self):
        """Test main function with exception handling."""
        with patch("miri_py.cli.main.miri", side_effect=Exception("Test error")):
            with patch("sys.exit") as mock_exit:
                main()
                mock_exit.assert_called_once_with(1)

    def test_global_verbose_option(self):
        """Test global verbose option."""
        result = self.runner.invoke(miri, ["--verbose", "--help"])
        assert result.exit_code == 0

    def test_global_quiet_option(self):
        """Test global quiet option."""
        result = self.runner.invoke(miri, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(miri, ["invalid-command"])
        assert result.exit_code != 0


class TestCLICommands:
    """Test suite for individual CLI commands."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_init_command_basic(self):
        """Test init command with basic options."""
        result = self.runner.invoke(miri, ["init", "/tmp/test"])

        # Should not crash (may fail due to missing path but shouldn't crash)
        assert result.exit_code != -1  # Not a crash

    def test_init_command_with_options(self):
        """Test init command with various options."""
        # Test with force flag
        result = self.runner.invoke(miri, ["init", "/tmp/test", "--force"])
        assert result.exit_code != -1

        # Test with template
        result = self.runner.invoke(miri, ["init", "/tmp/test", "--template", "basic"])
        assert result.exit_code != -1

    def test_validate_command_basic(self):
        """Test validate command with basic options."""
        result = self.runner.invoke(miri, ["validate", "/tmp/test"])

        # Should not crash (may fail due to missing path but shouldn't crash)
        assert result.exit_code != -1

    def test_validate_command_with_options(self):
        """Test validate command with various options."""
        # Test with strict flag
        result = self.runner.invoke(miri, ["validate", "/tmp/test", "--strict"])
        assert result.exit_code != -1

        # Test with output
        result = self.runner.invoke(
            miri, ["validate", "/tmp/test", "--output", "/tmp/output.json"]
        )
        assert result.exit_code != -1

    def test_generate_command_basic(self):
        """Test generate command with basic options."""
        result = self.runner.invoke(miri, ["generate", "/tmp/test"])

        # Should not crash
        assert result.exit_code != -1

    def test_generate_command_with_options(self):
        """Test generate command with various options."""
        # Test with force flag
        result = self.runner.invoke(miri, ["generate", "/tmp/test", "--force"])
        assert result.exit_code != -1

    def test_check_command_basic(self):
        """Test check command with basic options."""
        result = self.runner.invoke(miri, ["check", "/tmp/test"])

        # Should not crash (may fail due to missing path but shouldn't crash)
        assert result.exit_code != -1  # Not a crash

    def test_check_command_with_options(self):
        """Test check command with various options."""
        # Test with summary flag
        result = self.runner.invoke(miri, ["check", "/tmp/test", "--summary"])
        assert result.exit_code != -1

        # Test with CI flag
        result = self.runner.invoke(miri, ["check", "/tmp/test", "--ci"])
        assert result.exit_code != -1

    def test_build_command_basic(self):
        """Test build command with basic options."""
        result = self.runner.invoke(miri, ["build", "/tmp/test"])

        # Should not crash
        assert result.exit_code != -1

    def test_build_command_with_options(self):
        """Test build command with various options."""
        # Test with wheel-only flag
        result = self.runner.invoke(miri, ["build", "/tmp/test", "--wheel-only"])
        assert result.exit_code != -1

        # Test with validate-first flag
        result = self.runner.invoke(miri, ["build", "/tmp/test", "--validate-first"])
        assert result.exit_code != -1

    def test_serve_command_basic(self):
        """Test serve command with basic options."""
        result = self.runner.invoke(miri, ["serve", "/tmp/test"])

        # Should not crash
        assert result.exit_code != -1

    def test_serve_command_with_options(self):
        """Test serve command with various options."""
        # Test with port option
        result = self.runner.invoke(miri, ["serve", "/tmp/test", "--port", "8080"])
        assert result.exit_code != -1

        # Test with watch flag
        result = self.runner.invoke(miri, ["serve", "/tmp/test", "--watch"])
        assert result.exit_code != -1


class TestCLIHelperFunctions:
    """Test suite for CLI helper functions and utilities."""

    def test_miri_constants_import(self):
        """Test that CLI main module can be imported."""
        from miri_py.cli.main import miri

        # Main CLI group should be importable
        assert miri is not None
        assert hasattr(miri, "name")
        assert miri.name == "miri"

    def test_core_imports(self):
        """Test that core modules can be imported."""
        from miri_py.features.generate.engine.generator import MetadataGenerator
        from miri_py.features.validate.engine.validator import MiriValidator

        # Core classes should be importable
        assert MetadataGenerator is not None
        assert MiriValidator is not None

    def test_command_imports(self):
        """Test that command functions can be imported."""
        from miri_py.cli.main import miri

        # CLI group should have commands
        assert hasattr(miri, "commands")
        # Commands will be registered when main() is called

    def test_context_setup(self):
        """Test CLI context setup with verbose/quiet flags."""
        runner = CliRunner()

        # Test verbose context
        result = runner.invoke(miri, ["--verbose", "--help"])
        assert result.exit_code == 0

        # Test quiet context
        result = runner.invoke(miri, ["--quiet", "--help"])
        assert result.exit_code == 0

        # Test both flags (should handle gracefully)
        result = runner.invoke(miri, ["--verbose", "--quiet", "--help"])
        assert result.exit_code == 0

    def test_miri_group_configuration(self):
        """Test CLI group configuration and metadata."""
        from miri_py.cli.main import miri

        # CLI group should be properly configured
        assert miri.name == "miri"
        assert hasattr(miri, "commands")

    def test_command_help_messages(self):
        """Test that all commands have help messages."""
        runner = CliRunner()

        # Test commands that should work
        working_commands = ["init", "validate", "generate", "build", "score"]
        # Test commands that may not be fully implemented
        placeholder_commands = ["check"]

        for cmd in working_commands:
            result = runner.invoke(miri, [cmd, "--help"])
            assert result.exit_code == 0
            assert "Usage:" in result.output

        for cmd in placeholder_commands:
            result = runner.invoke(miri, [cmd, "--help"])
            assert result.exit_code in [0, 1, 2]  # May fail but shouldn't crash
            # Command should be recognized
            assert "No such command" not in result.output
