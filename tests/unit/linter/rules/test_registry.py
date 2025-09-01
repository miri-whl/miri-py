"""
Simplified unit tests for RuleRegistry.

Tests rule registration, retrieval, and basic functionality
that matches the actual implementation.
"""

import pytest

from miri_py.linter.rules.models import Rule, RuleCategory, RuleSeverity
from miri_py.linter.rules.registry import RuleRegistry


class TestRuleRegistry:
    """Test suite for RuleRegistry class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = RuleRegistry()

        # Create sample rules for testing
        self.metadata_rule = Rule(
            code="META-001",
            name="Metadata Rule",
            category=RuleCategory.METADATA,
            severity=RuleSeverity.ERROR,
            short_message="Metadata message",
            long_message="Detailed metadata message",
            fix_message="Fix metadata issue",
            pep_reference="PEP 566",
            pep_section="Metadata fields",
            validator_class="test.validator.MetadataValidator",
            applies_to=["wheel"],
            tags=["metadata", "test"],
        )

        self.security_rule = Rule(
            code="SEC-001",
            name="Security Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.CRITICAL,
            short_message="Security message",
            long_message="Detailed security message",
            fix_message="Fix security issue",
            pep_reference="PEP 566",
            pep_section="Security fields",
            validator_class="test.validator.SecurityValidator",
            applies_to=["wheel", "source"],
            tags=["security", "test"],
        )

    def test_registry_initialization(self):
        """Test RuleRegistry initialization."""
        assert isinstance(self.registry, RuleRegistry)
        assert len(self.registry.get_enabled_rules()) == 0
        assert self.registry.get_rule_count() == 0

    def test_register_single_rule(self):
        """Test registering a single rule."""
        self.registry.register_rule(self.metadata_rule)

        assert self.registry.get_rule_count() == 1

        retrieved_rule = self.registry.get_rule("META-001")
        assert retrieved_rule == self.metadata_rule
        assert retrieved_rule.code == "META-001"
        assert retrieved_rule.name == "Metadata Rule"

    def test_register_multiple_rules(self):
        """Test registering multiple rules."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        assert self.registry.get_rule_count() == 2

        # Check all rules are retrievable
        assert self.registry.get_rule("META-001") == self.metadata_rule
        assert self.registry.get_rule("SEC-001") == self.security_rule

    def test_register_duplicate_rule_code(self):
        """Test registering rules with duplicate codes raises error."""
        self.registry.register_rule(self.metadata_rule)

        # Create different rule with same code
        duplicate_rule = Rule(
            code="META-001",  # Same code as metadata_rule
            name="Different Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.WARNING,
            short_message="Different message",
            long_message="Different detailed message",
            fix_message="Different fix message",
            pep_reference="PEP 566",
            pep_section="Different fields",
            validator_class="test.validator.DifferentValidator",
            applies_to=["source"],
            tags=["different"],
        )

        with pytest.raises(ValueError, match="Rule code 'META-001' already registered"):
            self.registry.register_rule(duplicate_rule)

    def test_get_rule_existing(self):
        """Test getting an existing rule."""
        self.registry.register_rule(self.metadata_rule)

        retrieved_rule = self.registry.get_rule("META-001")

        assert retrieved_rule is not None
        assert retrieved_rule == self.metadata_rule
        assert retrieved_rule.code == "META-001"

    def test_get_rule_nonexistent(self):
        """Test getting a non-existent rule returns None."""
        result = self.registry.get_rule("NONEXISTENT-001")

        assert result is None

    def test_get_all_enabled_rules_empty(self):
        """Test getting all rules from empty registry."""
        rules = self.registry.get_enabled_rules()

        assert isinstance(rules, list)
        assert len(rules) == 0

    def test_get_all_enabled_rules_populated(self):
        """Test getting all rules from populated registry."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        rules = self.registry.get_enabled_rules()

        assert len(rules) == 2

        rule_codes = {rule.code for rule in rules}
        assert "META-001" in rule_codes
        assert "SEC-001" in rule_codes

    def test_get_rules_by_category_single_category(self):
        """Test getting rules by specific category."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        # Get metadata rules
        metadata_rules = self.registry.get_rules_by_category(RuleCategory.METADATA)
        assert len(metadata_rules) == 1
        assert metadata_rules[0].code == "META-001"

        # Get security rules
        security_rules = self.registry.get_rules_by_category(RuleCategory.SECURITY)
        assert len(security_rules) == 1
        assert security_rules[0].code == "SEC-001"

    def test_get_rules_by_severity_single_severity(self):
        """Test getting rules by specific severity."""
        self.registry.register_rule(self.metadata_rule)  # ERROR
        self.registry.register_rule(self.security_rule)  # CRITICAL

        # Get error rules
        error_rules = self.registry.get_rules_by_severity(RuleSeverity.ERROR)
        assert len(error_rules) == 1
        assert error_rules[0].code == "META-001"

        # Get critical rules
        critical_rules = self.registry.get_rules_by_severity(RuleSeverity.CRITICAL)
        assert len(critical_rules) == 1
        assert critical_rules[0].code == "SEC-001"

    def test_get_rule_count_empty(self):
        """Test getting rule count from empty registry."""
        assert self.registry.get_rule_count() == 0

    def test_get_rule_count_populated(self):
        """Test getting rule count from populated registry."""
        self.registry.register_rule(self.metadata_rule)
        assert self.registry.get_rule_count() == 1

        self.registry.register_rule(self.security_rule)
        assert self.registry.get_rule_count() == 2

    def test_clear_rules(self):
        """Test clearing all rules from registry."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        assert self.registry.get_rule_count() == 2

        self.registry.clear()

        assert self.registry.get_rule_count() == 0
        assert len(self.registry.get_enabled_rules()) == 0
        assert self.registry.get_rule("META-001") is None

    def test_get_categories(self):
        """Test getting all categories represented in the registry."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        categories = self.registry.get_categories()

        assert RuleCategory.METADATA in categories
        assert RuleCategory.SECURITY in categories

    def test_registry_contains(self):
        """Test the __contains__ method."""
        self.registry.register_rule(self.metadata_rule)

        assert "META-001" in self.registry
        assert "NONEXISTENT-001" not in self.registry

    def test_registry_len(self):
        """Test the __len__ method."""
        assert len(self.registry) == 0

        self.registry.register_rule(self.metadata_rule)
        assert len(self.registry) == 1

        self.registry.register_rule(self.security_rule)
        assert len(self.registry) == 2

    def test_get_rule_codes(self):
        """Test getting all rule codes."""
        self.registry.register_rule(self.metadata_rule)
        self.registry.register_rule(self.security_rule)

        codes = self.registry.get_rule_codes()

        assert "META-001" in codes
        assert "SEC-001" in codes
        assert len(codes) == 2
