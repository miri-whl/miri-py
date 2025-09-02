"""
Simple unit tests for MIRI linter rule system components.

These tests focus on basic functionality that can be tested without
complex mocking or external dependencies.
"""

import pytest

from miri_py.linter.rules.models import Rule, RuleCategory, RuleSeverity
from miri_py.linter.rules.registry import RuleRegistry


class TestRuleModelsSimple:
    """Simple tests for rule models."""

    def test_rule_creation(self):
        """Test basic rule creation."""
        rule = Rule(
            code="TEST-001",
            name="Test Rule",
            category=RuleCategory.METADATA,
            severity=RuleSeverity.ERROR,
            short_message="Test message",
            long_message="Detailed test message",
            fix_message="Fix test issue",
            validator_class="test.validator.TestValidator",
            applies_to=["wheel"],
            tags=["test"],
        )

        assert rule.code == "TEST-001"
        assert rule.name == "Test Rule"
        assert rule.category == RuleCategory.METADATA
        assert rule.severity == RuleSeverity.ERROR

    def test_rule_serialization(self):
        """Test rule serialization."""
        rule = Rule(
            code="TEST-002",
            name="Test Rule 2",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.CRITICAL,
            short_message="Security message",
            long_message="Detailed security message",
            fix_message="Fix security issue",
            validator_class="test.validator.SecurityValidator",
            applies_to=["wheel", "source"],
            tags=["security", "critical"],
        )

        # Test dictionary conversion
        rule_dict = rule.model_dump()
        assert rule_dict["code"] == "TEST-002"
        assert rule_dict["category"] == "security"
        assert rule_dict["severity"] == "critical"


class TestRuleRegistrySimple:
    """Simple tests for rule registry."""

    def setup_method(self):
        """Set up test fixtures."""
        self.registry = RuleRegistry()

        self.sample_rule = Rule(
            code="REG-001",
            name="Registry Test Rule",
            category=RuleCategory.METADATA,
            severity=RuleSeverity.ERROR,
            short_message="Registry test message",
            long_message="Detailed registry test message",
            fix_message="Fix registry test issue",
            validator_class="test.validator.RegistryValidator",
            applies_to=["wheel"],
            tags=["registry", "test"],
        )

    def test_registry_initialization(self):
        """Test registry initialization."""
        assert isinstance(self.registry, RuleRegistry)
        assert len(self.registry.get_enabled_rules()) == 0

    def test_register_and_get_rule(self):
        """Test registering and retrieving a rule."""
        self.registry.register_rule(self.sample_rule)

        assert self.registry.get_rule_count() == 1
        retrieved_rule = self.registry.get_rule("REG-001")
        assert retrieved_rule == self.sample_rule

    def test_get_nonexistent_rule(self):
        """Test getting a non-existent rule."""
        result = self.registry.get_rule("NONEXISTENT-001")
        assert result is None

    def test_register_duplicate_rule(self):
        """Test registering duplicate rule codes."""
        self.registry.register_rule(self.sample_rule)

        duplicate_rule = Rule(
            code="REG-001",  # Same code
            name="Different Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.WARNING,
            short_message="Different message",
            long_message="Different long message",
            fix_message="Different fix",
            validator_class="test.validator.DifferentValidator",
            applies_to=["source"],
            tags=["different"],
        )

        with pytest.raises(ValueError, match="Rule code 'REG-001' already registered"):
            self.registry.register_rule(duplicate_rule)

    def test_get_rules_by_category(self):
        """Test getting rules by category."""
        # Add rules with different categories
        metadata_rule = Rule(
            code="META-001",
            name="Metadata Rule",
            category=RuleCategory.METADATA,
            severity=RuleSeverity.ERROR,
            short_message="Metadata message",
            long_message="Detailed metadata message",
            fix_message="Fix metadata issue",
            validator_class="test.validator.MetadataValidator",
            applies_to=["wheel"],
            tags=["metadata"],
        )

        security_rule = Rule(
            code="SEC-001",
            name="Security Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.CRITICAL,
            short_message="Security message",
            long_message="Detailed security message",
            fix_message="Fix security issue",
            validator_class="test.validator.SecurityValidator",
            applies_to=["wheel"],
            tags=["security"],
        )

        self.registry.register_rule(metadata_rule)
        self.registry.register_rule(security_rule)

        # Test category filtering
        metadata_rules = self.registry.get_rules_by_category(RuleCategory.METADATA)
        assert len(metadata_rules) == 1
        assert metadata_rules[0].code == "META-001"

        security_rules = self.registry.get_rules_by_category(RuleCategory.SECURITY)
        assert len(security_rules) == 1
        assert security_rules[0].code == "SEC-001"

    def test_get_all_rules(self):
        """Test getting all rules."""
        # Start with empty registry
        assert len(self.registry.get_enabled_rules()) == 0

        # Add some rules
        self.registry.register_rule(self.sample_rule)

        rule2 = Rule(
            code="REG-002",
            name="Second Rule",
            category=RuleCategory.SECURITY,
            severity=RuleSeverity.WARNING,
            short_message="Second message",
            long_message="Detailed second message",
            fix_message="Fix second issue",
            validator_class="test.validator.SecondValidator",
            applies_to=["source"],
            tags=["second"],
        )
        self.registry.register_rule(rule2)

        all_rules = self.registry.get_enabled_rules()
        assert len(all_rules) == 2

        rule_codes = {rule.code for rule in all_rules}
        assert "REG-001" in rule_codes
        assert "REG-002" in rule_codes

    def test_rule_count(self):
        """Test rule counting."""
        assert self.registry.get_rule_count() == 0

        self.registry.register_rule(self.sample_rule)
        assert self.registry.get_rule_count() == 1

        # Add another rule
        rule2 = Rule(
            code="COUNT-001",
            name="Count Rule",
            category=RuleCategory.PERFORMANCE,
            severity=RuleSeverity.INFO,
            short_message="Count message",
            long_message="Detailed count message",
            fix_message="Fix count issue",
            validator_class="test.validator.CountValidator",
            applies_to=["wheel"],
            tags=["count"],
        )
        self.registry.register_rule(rule2)
        assert self.registry.get_rule_count() == 2


class TestRuleSeverityAndCategory:
    """Test rule severity and category enums."""

    def test_severity_values(self):
        """Test severity enum values."""
        assert RuleSeverity.CRITICAL == "critical"
        assert RuleSeverity.ERROR == "error"
        assert RuleSeverity.WARNING == "warning"
        assert RuleSeverity.INFO == "info"
        assert RuleSeverity.HINT == "hint"

    def test_category_values(self):
        """Test category enum values."""
        assert RuleCategory.METADATA == "metadata"
        assert RuleCategory.WHEEL_STRUCTURE == "wheel"
        assert RuleCategory.SECURITY == "security"
        assert RuleCategory.PERFORMANCE == "performance"
        assert RuleCategory.MIRI_METADATA == "miri-metadata"

    def test_enum_iteration(self):
        """Test that enums can be iterated."""
        severities = list(RuleSeverity)
        assert len(severities) == 5
        assert RuleSeverity.CRITICAL in severities

        categories = list(RuleCategory)
        assert len(categories) == 13
        assert RuleCategory.METADATA in categories
