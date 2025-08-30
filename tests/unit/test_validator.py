"""
Unit tests for MiriValidator class.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch

from miri_py.core.validator import MiriValidator, ValidationResult


class TestMiriValidator:
    """Test cases for MiriValidator."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.validator = MiriValidator()
    
    def test_validator_initialization(self):
        """Test validator initialization."""
        assert self.validator is not None
        assert not self.validator.strict
        
        strict_validator = MiriValidator(strict=True)
        assert strict_validator.strict
    
    def test_validation_result_creation(self):
        """Test ValidationResult creation."""
        result = ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=[],
            suggestions=[]
        )
        
        assert result.is_compliant
        assert result.compliance_level == "full"
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
        assert len(result.suggestions) == 0
    
    @patch('miri_py.core.validator.MiriValidator._has_miri_config')
    def test_validate_project_no_config(self, mock_has_config):
        """Test validation when no MIRI config exists."""
        mock_has_config.return_value = False
        
        result = self.validator.validate_project(Path("/fake/path"))
        
        assert not result.is_compliant
        assert result.compliance_level == "none"
        assert "No MIRI configuration found" in result.errors[0]
        assert "Run 'miri init'" in result.suggestions[0]
    
    def test_quick_check_basic(self):
        """Test basic quick check functionality."""
        # Mock both _has_miri_config and _find_package_directory
        with patch.object(self.validator, '_has_miri_config', return_value=False), \
             patch.object(self.validator, '_find_package_directory', return_value=None):
            result = self.validator.quick_check(Path("/fake/path"))
            assert not result.is_compliant
            assert result.compliance_level == "none"
    
    def test_has_miri_config_no_file(self):
        """Test _has_miri_config when pyproject.toml doesn't exist."""
        fake_path = Path("/nonexistent/path")
        result = self.validator._has_miri_config(fake_path)
        assert not result
    
    @patch('pathlib.Path.exists')
    @patch('pathlib.Path.read_text')
    def test_has_miri_config_with_config(self, mock_read_text, mock_exists):
        """Test _has_miri_config when MIRI config exists."""
        mock_exists.return_value = True
        mock_read_text.return_value = "[tool.miri]\nenabled = true"
        
        result = self.validator._has_miri_config(Path("/fake/path"))
        assert result
    
    @patch('pathlib.Path.exists')
    @patch('pathlib.Path.read_text')
    def test_has_miri_config_without_config(self, mock_read_text, mock_exists):
        """Test _has_miri_config when MIRI config doesn't exist."""
        mock_exists.return_value = True
        mock_read_text.return_value = "[tool.other]\nconfig = true"
        
        result = self.validator._has_miri_config(Path("/fake/path"))
        assert not result


class TestValidationResult:
    """Test cases for ValidationResult dataclass."""
    
    def test_compliant_result(self):
        """Test creating a compliant result."""
        result = ValidationResult(
            is_compliant=True,
            compliance_level="full",
            errors=[],
            warnings=["Minor warning"],
            suggestions=[]
        )
        
        assert result.is_compliant
        assert result.compliance_level == "full"
        assert len(result.errors) == 0
        assert len(result.warnings) == 1
        assert result.warnings[0] == "Minor warning"
    
    def test_non_compliant_result(self):
        """Test creating a non-compliant result."""
        result = ValidationResult(
            is_compliant=False,
            compliance_level="none",
            errors=["Critical error", "Another error"],
            warnings=["Warning"],
            suggestions=["Fix this", "Do that"]
        )
        
        assert not result.is_compliant
        assert result.compliance_level == "none"
        assert len(result.errors) == 2
        assert len(result.warnings) == 1
        assert len(result.suggestions) == 2
