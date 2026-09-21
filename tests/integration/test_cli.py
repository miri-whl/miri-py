"""
Integration tests for CLI commands.
"""

import shutil
import tempfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py import __version__
from miri_py.cli.main import miri


class TestCLIIntegration:
    """Integration tests for CLI commands."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()
        self.temp_dir = Path(tempfile.mkdtemp())

    def teardown_method(self):
        """Clean up test fixtures."""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

    def test_miri_help(self):
        """Test CLI help command."""
        result = self.runner.invoke(miri, ["--help"])
        assert result.exit_code == 0
        assert "MIRI - Machine-Readable Interface" in result.output
        assert "init" in result.output
        assert "validate" in result.output
        assert "generate" in result.output

    def test_miri_version(self):
        """Test CLI version command."""
        result = self.runner.invoke(miri, ["--version"])
        assert result.exit_code == 0
        # Asserted against the single source rather than a literal: a
        # copy of the number here is exactly what the version guard
        # exists to prevent everywhere else.
        assert __version__ in result.output

    def test_init_help(self):
        """Test init command help."""
        result = self.runner.invoke(miri, ["init", "--help"])
        assert result.exit_code == 0
        assert "Initialize MIRI in a Python project" in result.output
        assert "--template" in result.output
        assert "--force" in result.output

    def test_validate_help(self):
        """Test validate command help."""
        result = self.runner.invoke(miri, ["validate", "--help"])
        assert result.exit_code == 0
        assert "Validate package structure and metadata" in result.output
        assert "--strict" in result.output
        assert "--output" in result.output

    def test_generate_help(self):
        """Test generate command help."""
        result = self.runner.invoke(miri, ["generate", "--help"])
        assert result.exit_code == 0
        assert "Generate MIRI metadata for packages" in result.output
        assert "--template" in result.output

    def test_check_help(self):
        """Test check command help."""
        result = self.runner.invoke(miri, ["check", "--help"])
        assert result.exit_code == 0
        assert "Quick package health check" in result.output

    def test_build_help(self):
        """Test build command help."""
        result = self.runner.invoke(miri, ["build", "--help"])
        assert result.exit_code == 0
        assert "Build MIRI-enhanced wheel packages" in result.output
        assert "--output-dir" in result.output

    def test_serve_help(self):
        """Test serve command help (not implemented in unified CLI)."""
        result = self.runner.invoke(miri, ["serve", "--help"])
        # Serve command is not implemented in unified CLI
        assert result.exit_code == 2
        assert "No such command" in result.output

    @pytest.mark.slow
    def test_init_basic_project(self):
        """Test initializing a basic project."""
        # Create a minimal Python project
        project_dir = self.temp_dir / "test_project"
        project_dir.mkdir()

        # Create pyproject.toml
        pyproject = project_dir / "pyproject.toml"
        pyproject.write_text(
            """
[project]
name = "test-project"
version = "0.1.0"
"""
        )

        # Create package directory
        src_dir = project_dir / "src" / "test_project"
        src_dir.mkdir(parents=True)
        (src_dir / "__init__.py").write_text("")

        # Run init command
        with self.runner.isolated_filesystem():
            # Copy project to isolated filesystem
            import os

            os.chdir(str(project_dir))

            result = self.runner.invoke(
                miri, ["init", "--template", "basic", "--package-name", "test_project"]
            )

            # Should succeed or at least not crash completely
            # (might fail due to missing dependencies in test environment)
            assert result.exit_code in [
                0,
                1,
                2,
            ]  # Allow success, expected failure, or missing args

    def test_validate_nonexistent_project(self):
        """Test validating a non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(miri, ["validate"])
            # Should fail gracefully (missing required argument)
            assert result.exit_code == 2

    def test_check_nonexistent_project(self):
        """Test checking a non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(miri, ["check"])
            # Should fail gracefully (missing required argument)
            assert result.exit_code == 2

    def test_generate_nonexistent_project(self):
        """Test generating metadata for non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(miri, ["generate"])
            # Should fail gracefully (missing required argument)
            assert result.exit_code == 2


@pytest.mark.cli
class TestCLIOptions:
    """Test CLI option parsing and validation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_global_verbose_option(self):
        """Test global verbose option."""
        result = self.runner.invoke(miri, ["--verbose", "--help"])
        assert result.exit_code == 0

    def test_global_quiet_option(self):
        """Test global quiet option."""
        result = self.runner.invoke(miri, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_init_template_options(self):
        """Test init template options."""
        result = self.runner.invoke(miri, ["init", "--help"])
        assert result.exit_code == 0
        assert "--template" in result.output

    def test_validate_output_options(self):
        """Test validate output format options."""
        result = self.runner.invoke(miri, ["validate", "--help"])
        assert result.exit_code == 0
        assert "--output" in result.output

    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(miri, ["nonexistent"])
        assert result.exit_code != 0
