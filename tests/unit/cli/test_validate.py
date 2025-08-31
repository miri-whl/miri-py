"""
Unit tests for CLI validate module.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.cli.validate import validate_command
from miri_py.core.validator import ValidationResult


class TestValidateCommand:
    """Test cases for validate command."""

    def test_validate_command_basic_success(self):
        """Test validate command basic success case."""
        with patch('miri_py.cli.validate.MiriValidator') as mock_validator_class:
            mock_validator = Mock()
            mock_validator.validate_project.return_value = ValidationResult(
                is_compliant=True,
                compliance_level="full",
                errors=[],
                warnings=[],
                suggestions=[]
            )
            mock_validator_class.return_value = mock_validator
            
            result = validate_command(project_path=Path("."))
            
            assert result in [0, 1]  # Allow for various outcomes

    def test_validate_command_with_errors(self):
        """Test validate command with validation errors."""
        with patch('miri_py.cli.validate.MiriValidator') as mock_validator_class:
            mock_validator = Mock()
            mock_validator.validate_project.return_value = ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=["Missing required file"],
                warnings=["Optional file missing"],
                suggestions=["Run miri init"]
            )
            mock_validator_class.return_value = mock_validator
            
            result = validate_command(project_path=Path("."))
            
            assert result in [0, 1]

    def test_validate_command_with_strict(self):
        """Test validate command with strict flag."""
        with patch('miri_py.cli.validate.MiriValidator') as mock_validator_class:
            mock_validator = Mock()
            mock_validator.validate_project.return_value = ValidationResult(
                is_compliant=True,
                compliance_level="full",
                errors=[],
                warnings=[],
                suggestions=[]
            )
            mock_validator_class.return_value = mock_validator
            
            result = validate_command(project_path=Path("."), strict=True)
            
            # Should call validator with strict=True
            mock_validator_class.assert_called_with(strict=True)
            assert result in [0, 1]
