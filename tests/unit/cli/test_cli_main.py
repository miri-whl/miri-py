"""
Unit tests for CLI main module.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import click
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
        with patch('miri_py.cli.main.cli') as mock_cli:
            main()
            mock_cli.assert_called_once()

    def test_main_function_with_exception(self):
        """Test main function with exception handling."""
        with patch('miri_py.cli.main.cli', side_effect=Exception("Test error")):
            with patch('sys.exit') as mock_exit:
                main()
                mock_exit.assert_called_once_with(1)

    @patch('miri_py.cli.main.console')
    def test_global_verbose_option(self, mock_console):
        """Test global verbose option."""
        result = self.runner.invoke(cli, ["--verbose", "--help"])
        assert result.exit_code == 0

    @patch('miri_py.cli.main.console')
    def test_global_quiet_option(self, mock_console):
        """Test global quiet option."""
        result = self.runner.invoke(cli, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(cli, ["invalid-command"])
        assert result.exit_code != 0
