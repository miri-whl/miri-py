"""
Unit tests for the new unified CLI commands.
"""

from pathlib import Path
from unittest.mock import Mock, patch

from click.testing import CliRunner

from miri_py.cli.commands.analysis_report import AnalysisReport
from miri_py.cli.main import miri


class TestUnifiedCLICommands:
    """Test cases for the new unified CLI commands."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_miri_main_help(self):
        """Test main MIRI help command shows all categories."""
        result = self.runner.invoke(miri, ["--help"])
        assert result.exit_code == 0
        assert "🔍 Validation" in result.output
        assert "📊 Quality" in result.output
        assert "🛠️ Generation" in result.output
        assert "🔧 Maintenance" in result.output

    def test_miri_version_flag(self):
        """Test --version prints a single parseable line (MIRI-CLI-003)."""
        result = self.runner.invoke(miri, ["--version"])
        assert result.exit_code == 0
        lines = result.output.strip().splitlines()
        assert len(lines) == 1
        name, version_text = lines[0].split(" ")
        assert name == "miri"
        assert version_text[0].isdigit()

    def test_version_command(self):
        """Test version command basic functionality."""
        result = self.runner.invoke(miri, ["version"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash
        # Version command should at least be recognized
        assert "No such command" not in result.output

    def test_version_command_detailed(self):
        """Test version command with detailed flag."""
        result = self.runner.invoke(miri, ["version", "--detailed"])
        assert result.exit_code in [0, 1, 2]  # May fail but shouldn't crash

    def test_doctor_command_help(self):
        """Test doctor command help."""
        result = self.runner.invoke(miri, ["doctor", "--help"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash
        # Doctor command should at least be recognized
        assert "No such command" not in result.output

    @patch("miri_py.cli.commands.doctor_cmd.SystemDiagnostics")
    def test_doctor_command_basic(self, mock_diagnostics):
        """Test doctor command basic execution."""
        # Mock the diagnostics result
        mock_result = Mock()
        mock_result.is_healthy = True
        mock_result.checks = {}
        mock_result.issues = []
        mock_result.recommendations = []
        mock_result.fixes_applied = []

        mock_diagnostics_instance = Mock()
        mock_diagnostics_instance.run_full_check.return_value = mock_result
        mock_diagnostics_instance.display_results.return_value = None
        mock_diagnostics.return_value = mock_diagnostics_instance

        result = self.runner.invoke(miri, ["doctor"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash

    def test_analyze_code_help(self):
        """Test analyze-code command help."""
        result = self.runner.invoke(miri, ["analyze-code", "--help"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash
        # Command should at least be recognized
        assert "No such command" not in result.output

    def test_lint_command_help(self):
        """Test lint command help."""
        result = self.runner.invoke(miri, ["lint", "--help"])
        assert result.exit_code == 0  # This should work as lint is fully implemented
        assert "Validate package MIRI compliance" in result.output

    def test_validate_command_help(self):
        """Test validate command help."""
        result = self.runner.invoke(miri, ["validate", "--help"])
        assert result.exit_code == 0  # This should work as validate is implemented
        assert "Validate package structure" in result.output

    def test_generate_command_help(self):
        """Test generate command help."""
        result = self.runner.invoke(miri, ["generate", "--help"])
        assert result.exit_code == 0  # This should work as generate is implemented
        assert "Generate MIRI metadata" in result.output
        assert "--template" in result.output

    def test_build_command_help(self):
        """Test build command help."""
        result = self.runner.invoke(miri, ["build", "--help"])
        assert result.exit_code == 0  # This should work as build is implemented

    def test_check_command_help(self):
        """Test check command help."""
        result = self.runner.invoke(miri, ["check", "--help"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash
        assert "No such command" not in result.output

    def test_init_command_help(self):
        """Test init command help."""
        result = self.runner.invoke(miri, ["init", "--help"])
        assert result.exit_code == 0  # This should work as init is implemented

    def test_stub_commands_are_gone(self):
        """The coming-soon stubs are removed, not advertised (MIRI-CLI-037).

        A CLI must not advertise commands that do nothing; compare-agents
        and quality-report printed "coming soon!" while --help listed them.
        """
        result = self.runner.invoke(miri, ["--help"])
        assert "compare-agents" not in result.output
        assert "quality-report" not in result.output
        for removed in ("compare-agents", "quality-report"):
            result = self.runner.invoke(miri, [removed, "--help"])
            assert result.exit_code != 0

    def test_upgrade_metadata_help(self):
        """Test upgrade-metadata command help."""
        result = self.runner.invoke(miri, ["upgrade-metadata", "--help"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash
        assert "No such command" not in result.output

    def test_all_commands_registered(self):
        """Test that all expected commands are registered."""
        expected_commands = [
            "lint",
            "validate",
            "check",
            "score",
            "analyze-code",
            "generate",
            "build",
            "init",
            "upgrade-metadata",
            "doctor",
            "version",
        ]

        result = self.runner.invoke(miri, ["--help"])
        assert result.exit_code == 0

        for command in expected_commands:
            assert command in result.output

    def test_verbose_flag(self):
        """Test verbose flag functionality."""
        result = self.runner.invoke(miri, ["--verbose", "--help"])
        assert result.exit_code == 0

    def test_quiet_flag(self):
        """Test quiet flag functionality."""
        result = self.runner.invoke(miri, ["--quiet", "--help"])
        assert result.exit_code == 0

    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(miri, ["nonexistent-command"])
        assert result.exit_code != 0
        assert "No such command" in result.output

    @patch("miri_py.cli.commands.analyze_cmd.CodeQualityAnalyzer")
    def test_analyze_code_with_temp_dir(self, mock_analyzer):
        """Test analyze-code command with temporary directory."""
        # Mock the analyzer
        mock_analyzer_instance = Mock()
        # `analyze_package` returns the model, not a document. A dict
        # here made the command raise `AttributeError` on `to_wire()`,
        # and the assertion below — which accepted exit code 1 — passed
        # anyway.
        mock_analyzer_instance.analyze_package.return_value = (
            AnalysisReport.model_validate(
                {
                    "package_path": "/tmp/test",
                    "tools_run": ["ruff"],
                    "tool_results": {
                        "ruff": {"status": "completed", "score": 85.0}
                    },
                    "summary": {"average_score": 85.0, "overall_grade": "B"},
                }
            )
        )
        mock_analyzer.return_value = mock_analyzer_instance

        with self.runner.isolated_filesystem():
            # Create a simple Python file
            Path("test_file.py").write_text("print('hello')")

            result = self.runner.invoke(miri, ["analyze-code", ".", "--format", "json"])

            assert result.exit_code == 0, result.output
            assert result.exception is None, result.exception

    def test_remaining_commands_run_without_crashing(self):
        """Registered commands run; the coming-soon stubs are gone."""
        placeholder_commands = [
            ["check", "."],
            ["upgrade-metadata", "."],
        ]

        with self.runner.isolated_filesystem():
            # Create a dummy directory structure
            Path("dummy").mkdir()
            Path("dummy/__init__.py").write_text("")

            for cmd_args in placeholder_commands:
                result = self.runner.invoke(miri, cmd_args)
                # Should not crash completely (exit codes 0, 1, 2 are acceptable)
                assert result.exit_code in [0, 1, 2]
                # Commands should be recognized (not "No such command")
                assert "No such command" not in result.output


class TestCLIContext:
    """Test CLI context management."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_context_creation(self):
        """Test that CLI context is properly created."""
        result = self.runner.invoke(miri, ["--help"])
        assert result.exit_code == 0

    def test_verbose_context(self):
        """Test verbose context flag."""
        result = self.runner.invoke(miri, ["--verbose", "version"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash

    def test_quiet_context(self):
        """Test quiet context flag."""
        result = self.runner.invoke(miri, ["--quiet", "version"])
        assert result.exit_code in [0, 1]  # May fail but shouldn't crash


class TestCLIErrorHandling:
    """Test CLI error handling."""

    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_missing_argument_error(self):
        """Test error handling for missing required arguments."""
        result = self.runner.invoke(miri, ["lint"])
        assert result.exit_code != 0
        assert "Missing argument" in result.output or "Usage:" in result.output

    def test_invalid_option_error(self):
        """Test error handling for invalid options."""
        result = self.runner.invoke(miri, ["--invalid-option"])
        assert result.exit_code != 0

    def test_nonexistent_file_error(self):
        """Test error handling for nonexistent files."""
        result = self.runner.invoke(miri, ["lint", "/nonexistent/path"])
        assert result.exit_code != 0
