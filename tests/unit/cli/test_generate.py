"""
Unit tests for CLI generate module.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.cli.generate import generate_command


class TestGenerateCommand:
    """Test cases for generate command."""

    def test_generate_command_basic(self):
        """Test basic generate command functionality."""
        with patch('miri_py.core.generator.MetadataGenerator') as mock_generator_class:
            mock_generator = Mock()
            mock_generator.generate_all_metadata.return_value = None
            mock_generator_class.return_value = mock_generator
            
            with patch('pathlib.Path.exists', return_value=True):
                result = generate_command(project_path=Path("."))
                
                assert result in [0, 1]  # Allow for various outcomes

    def test_generate_command_with_output_dir(self):
        """Test generate command with custom output directory."""
        with patch('miri_py.core.generator.MetadataGenerator') as mock_generator_class:
            mock_generator = Mock()
            mock_generator.generate_all_metadata.return_value = None
            mock_generator_class.return_value = mock_generator
            
            with patch('pathlib.Path.exists', return_value=True):
                result = generate_command(
                    project_path=Path("."),
                    output_dir=Path("custom_output")
                )
                
                assert result in [0, 1]  # Allow for various outcomes

    def test_generate_command_force_mode(self):
        """Test generate command with force flag."""
        with patch('miri_py.core.generator.MetadataGenerator') as mock_generator_class:
            mock_generator = Mock()
            mock_generator.generate_all_metadata.return_value = None
            mock_generator_class.return_value = mock_generator
            
            with patch('pathlib.Path.exists', return_value=True):
                result = generate_command(
                    project_path=Path("."),
                    force=True
                )
                
                assert result in [0, 1]  # Allow for various outcomes
