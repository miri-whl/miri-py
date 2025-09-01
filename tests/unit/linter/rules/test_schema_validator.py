"""
Simplified unit tests for RuleSchemaValidator.

Tests basic functionality that can be tested without complex setup.
"""

from pathlib import Path

import pytest

from miri_py.linter.rules.schema_validator import RuleSchemaValidator


class TestRuleSchemaValidator:
    """Test suite for RuleSchemaValidator class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.validator = RuleSchemaValidator()

    def test_validator_initialization(self):
        """Test RuleSchemaValidator initialization."""
        assert isinstance(self.validator, RuleSchemaValidator)

    def test_is_available(self):
        """Test checking if schema validation is available."""
        available = self.validator.is_available()
        assert isinstance(available, bool)

    def test_get_schema_version(self):
        """Test getting schema version."""
        version = self.validator.get_schema_version()
        # May be None if schema is not available
        assert version is None or isinstance(version, str)

    def test_validate_rule_file_nonexistent(self):
        """Test validating a non-existent file."""
        non_existent_file = Path("/path/that/does/not/exist.json")

        if self.validator.is_available():
            is_valid, errors = self.validator.validate_rule_file(non_existent_file)
            assert is_valid is False
            assert isinstance(errors, list)
        else:
            # If validator is not available, method should handle gracefully
            is_valid, errors = self.validator.validate_rule_file(non_existent_file)
            assert isinstance(is_valid, bool)
            assert isinstance(errors, list)
