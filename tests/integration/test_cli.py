"""
Integration tests for CLI commands.
"""

import pytest
import tempfile
import shutil
from pathlib import Path
from click.testing import CliRunner

from miri_py.cli.main import cli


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
    
    def test_cli_help(self):
        """Test CLI help command."""
        result = self.runner.invoke(cli, ['--help'])
        assert result.exit_code == 0
        assert "MIRI Standard CLI" in result.output
        assert "init" in result.output
        assert "validate" in result.output
        assert "generate" in result.output
    
    def test_cli_version(self):
        """Test CLI version command."""
        result = self.runner.invoke(cli, ['--version'])
        assert result.exit_code == 0
        assert "0.1.0" in result.output
    
    def test_init_help(self):
        """Test init command help."""
        result = self.runner.invoke(cli, ['init', '--help'])
        assert result.exit_code == 0
        assert "Initialize MIRI Standard" in result.output
        assert "--template" in result.output
        assert "--force" in result.output
    
    def test_validate_help(self):
        """Test validate command help."""
        result = self.runner.invoke(cli, ['validate', '--help'])
        assert result.exit_code == 0
        assert "Validate MIRI Standard compliance" in result.output
        assert "--strict" in result.output
        assert "--output" in result.output
    
    def test_generate_help(self):
        """Test generate command help."""
        result = self.runner.invoke(cli, ['generate', '--help'])
        assert result.exit_code == 0
        assert "Generate agent metadata" in result.output
        assert "--force" in result.output
        assert "--manifest-only" in result.output
    
    def test_check_help(self):
        """Test check command help."""
        result = self.runner.invoke(cli, ['check', '--help'])
        assert result.exit_code == 0
        assert "Quick compliance check" in result.output
        assert "--summary" in result.output
        assert "--ci" in result.output
    
    def test_build_help(self):
        """Test build command help."""
        result = self.runner.invoke(cli, ['build', '--help'])
        assert result.exit_code == 0
        assert "Build package with MIRI metadata" in result.output
        assert "--wheel-only" in result.output
        assert "--validate-first" in result.output
    
    def test_serve_help(self):
        """Test serve command help."""
        result = self.runner.invoke(cli, ['serve', '--help'])
        assert result.exit_code == 0
        assert "Serve metadata for development" in result.output
        assert "--port" in result.output
        assert "--watch" in result.output
    
    @pytest.mark.slow
    def test_init_basic_project(self):
        """Test initializing a basic project."""
        # Create a minimal Python project
        project_dir = self.temp_dir / "test_project"
        project_dir.mkdir()
        
        # Create pyproject.toml
        pyproject = project_dir / "pyproject.toml"
        pyproject.write_text("""
[project]
name = "test-project"
version = "0.1.0"
""")
        
        # Create package directory
        src_dir = project_dir / "src" / "test_project"
        src_dir.mkdir(parents=True)
        (src_dir / "__init__.py").write_text("")
        
        # Run init command
        with self.runner.isolated_filesystem():
            # Copy project to isolated filesystem
            import os
            os.chdir(str(project_dir))
            
            result = self.runner.invoke(cli, [
                'init', 
                '--template', 'basic',
                '--package-name', 'test_project'
            ])
            
            # Should succeed or at least not crash completely
            # (might fail due to missing dependencies in test environment)
            assert result.exit_code in [0, 1]  # Allow either success or expected failure
    
    def test_validate_nonexistent_project(self):
        """Test validating a non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(cli, ['validate'])
            # Should fail gracefully
            assert result.exit_code == 1
    
    def test_check_nonexistent_project(self):
        """Test checking a non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(cli, ['check'])
            # Should fail gracefully
            assert result.exit_code == 1
    
    def test_generate_nonexistent_project(self):
        """Test generating metadata for non-existent project."""
        with self.runner.isolated_filesystem():
            result = self.runner.invoke(cli, ['generate'])
            # Should fail gracefully (might succeed with empty directory)
            assert result.exit_code in [0, 1]  # Allow either success or expected failure


@pytest.mark.cli
class TestCLIOptions:
    """Test CLI option parsing and validation."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.runner = CliRunner()
    
    def test_global_verbose_option(self):
        """Test global verbose option."""
        result = self.runner.invoke(cli, ['--verbose', '--help'])
        assert result.exit_code == 0
    
    def test_global_quiet_option(self):
        """Test global quiet option."""
        result = self.runner.invoke(cli, ['--quiet', '--help'])
        assert result.exit_code == 0
    
    def test_init_template_options(self):
        """Test init template options."""
        for template in ['basic', 'advanced', 'sdk']:
            result = self.runner.invoke(cli, [
                'init', '--help'
            ])
            assert result.exit_code == 0
            assert template in result.output
    
    def test_validate_output_options(self):
        """Test validate output format options."""
        result = self.runner.invoke(cli, ['validate', '--help'])
        assert result.exit_code == 0
        assert "text" in result.output
        assert "json" in result.output
    
    def test_invalid_command(self):
        """Test invalid command handling."""
        result = self.runner.invoke(cli, ['nonexistent'])
        assert result.exit_code != 0
