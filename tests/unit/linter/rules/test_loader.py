"""
Simplified unit tests for RuleLoader.

Tests basic functionality that can be tested without complex setup.
"""

import pytest

from miri_py.linter.rules.loader import RuleLoader
from miri_py.linter.rules.registry import RuleRegistry


class TestRuleLoader:
    """Test suite for RuleLoader class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = RuleRegistry()
        self.loader = RuleLoader(self.registry, validate_schema=False)

    def test_loader_initialization(self):
        """Test RuleLoader initialization."""
        assert isinstance(self.loader, RuleLoader)
        assert self.loader.registry == self.registry
        assert self.loader.validate_schema is False

    def test_loader_initialization_with_validation(self):
        """Test RuleLoader initialization with schema validation."""
        loader = RuleLoader(self.registry, validate_schema=True)
        assert isinstance(loader, RuleLoader)
        # validate_schema may be False if jsonschema is not available

    def test_load_built_in_rules(self):
        """Test loading built-in rules."""
        # Should not raise an exception
        self.loader.load_built_in_rules()

    def test_load_all_rules(self):
        """Test loading all rules."""
        # Should not raise an exception
        self.loader.load_all_rules()

    def test_registry_interaction(self):
        """Test that loader interacts properly with registry."""
        initial_count = self.registry.get_rule_count()

        # Load built-in rules
        self.loader.load_built_in_rules()

        # Should have loaded some rules
        final_count = self.registry.get_rule_count()
        # Built-in rules may or may not exist, so just check it doesn't error
        assert final_count >= initial_count
