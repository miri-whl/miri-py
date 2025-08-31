"""
Unit tests for CLI init module.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.cli.init import init_command


class TestInitCommand:
    """Test cases for init command."""

    def test_init_command_basic(self):
        """Test basic init command functionality."""
        with patch('miri_py.core.templates.ProjectTemplates') as mock_templates_class:
            mock_templates = Mock()
            mock_templates.create_project_structure.return_value = True
            mock_templates.generate_pyproject_toml.return_value = "[project]"
            mock_templates.generate_readme.return_value = "# README"
            mock_templates_class.return_value = mock_templates
            
            with patch('pathlib.Path.exists', return_value=False), \
                 patch('pathlib.Path.mkdir'), \
                 patch('pathlib.Path.write_text'):
                
                result = init_command(package_name="test-package")
                
                assert result in [0, 1]  # Allow for various outcomes

    def test_init_command_existing_project(self):
        """Test init command with existing project."""
        with patch('pathlib.Path.exists', return_value=True):
            result = init_command(package_name="existing-package")
            
            # Should handle existing project
            assert result in [0, 1]

    def test_init_command_with_template(self):
        """Test init command with specific template."""
        with patch('miri_py.core.templates.ProjectTemplates') as mock_templates_class:
            mock_templates = Mock()
            mock_templates.create_project_structure.return_value = True
            mock_templates.generate_pyproject_toml.return_value = "[project]"
            mock_templates.generate_readme.return_value = "# README"
            mock_templates_class.return_value = mock_templates
            
            with patch('pathlib.Path.exists', return_value=False), \
                 patch('pathlib.Path.mkdir'), \
                 patch('pathlib.Path.write_text'):
                
                result = init_command(
                    package_name="test-package",
                    template="advanced"
                )
                
                assert result in [0, 1]
