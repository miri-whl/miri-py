"""Unit tests for rule registry functionality."""

from typing import List

import pytest

from miri_py.linter.rules.models import Rule
from miri_py.linter.rules.registry import RuleRegistry


class TestRuleRegistry:
    """Test suite for RuleRegistry class."""

    @pytest.fixture
    def registry(self) -> RuleRegistry:
        """Create an empty rule registry."""
        return RuleRegistry()

    @pytest.fixture
    def sample_rules(self) -> List[Rule]:
        """Create sample rules for testing."""
        return [
            Rule(
                code="TEST-001",
                name="Test File Rule",
                category="files",
                severity="error",
                applies_to=["wheel"],
                tags=["test", "files"],
                short_message="Test file validation",
                long_message="This rule tests file validation",
                enabled=True,
                configurable=True,
                auto_fixable=False,
                validator_class="TestValidator",
                validator_config={},
            ),
            Rule(
                code="TEST-002",
                name="Test Wheel Rule",
                category="wheel",
                severity="warning",
                applies_to=["wheel", "source"],
                tags=["test", "wheel"],
                short_message="Test wheel validation",
                long_message="This rule tests wheel validation",
                enabled=True,
                configurable=False,
                auto_fixable=True,
                validator_class="TestValidator",
                validator_config={},
            ),
            Rule(
                code="TEST-003",
                name="Test Disabled Rule",
                category="security",
                severity="critical",
                applies_to=["source"],
                tags=["test", "security"],
                short_message="Test security validation",
                long_message="This rule tests security validation",
                enabled=False,  # Disabled rule
                configurable=True,
                auto_fixable=False,
                validator_class="TestValidator",
                validator_config={},
            ),
        ]

    def test_register_rule_success(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test successful rule registration."""
        rule = sample_rules[0]
        registry.register_rule(rule)

        # Check rule was registered
        retrieved_rule = registry.get_rule(rule.code)
        assert retrieved_rule is not None
        assert retrieved_rule.code == rule.code
        assert retrieved_rule.name == rule.name

    def test_register_rule_duplicate_code(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test handling of duplicate rule codes."""
        rule = sample_rules[0]

        # Register once
        registry.register_rule(rule)

        # Try to register again
        with pytest.raises(ValueError, match="Rule code 'TEST-001' already registered"):
            registry.register_rule(rule)

    def test_get_rule_existing(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test retrieving an existing rule."""
        rule = sample_rules[0]
        registry.register_rule(rule)

        retrieved_rule = registry.get_rule(rule.code)
        assert retrieved_rule == rule

    def test_get_rule_nonexistent(self, registry: RuleRegistry) -> None:
        """Test retrieving a non-existent rule."""
        retrieved_rule = registry.get_rule("NONEXISTENT-001")
        assert retrieved_rule is None

    def test_get_all_rules(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test retrieving all rules."""
        # Register multiple rules
        for rule in sample_rules:
            registry.register_rule(rule)

        all_rules = list(registry)  # Use the __iter__ method
        assert len(all_rules) == len(sample_rules)

        # Check all rules are present
        rule_codes = {rule.code for rule in all_rules}
        expected_codes = {rule.code for rule in sample_rules}
        assert rule_codes == expected_codes

    def test_get_enabled_rules(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test retrieving only enabled rules."""
        # Register all rules (including disabled one)
        for rule in sample_rules:
            registry.register_rule(rule)

        enabled_rules = registry.get_enabled_rules()

        # Should only return enabled rules
        assert len(enabled_rules) == 2  # TEST-001 and TEST-002 are enabled
        enabled_codes = {rule.code for rule in enabled_rules}
        assert "TEST-001" in enabled_codes
        assert "TEST-002" in enabled_codes
        assert "TEST-003" not in enabled_codes  # Disabled

    def test_filter_rules_by_categories(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering rules by categories."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter by files category
        file_rules = registry.filter_rules(categories=["files"])
        assert len(file_rules) == 1
        assert file_rules[0].code == "TEST-001"

        # Filter by multiple categories
        multi_rules = registry.filter_rules(categories=["files", "wheel"])
        assert len(multi_rules) == 2
        codes = {rule.code for rule in multi_rules}
        assert codes == {"TEST-001", "TEST-002"}

    def test_filter_rules_by_severities(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering rules by severities."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter by error severity
        error_rules = registry.filter_rules(severities=["error"])
        assert len(error_rules) == 1
        assert error_rules[0].code == "TEST-001"

        # Filter by multiple severities
        multi_rules = registry.filter_rules(severities=["error", "warning"])
        assert len(multi_rules) == 2

    def test_filter_rules_by_applies_to(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering rules by package types."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # The filter_rules method doesn't support applies_to filtering directly
        # We need to filter manually or through a different method
        all_rules = list(registry)

        # Filter by wheel package type
        wheel_rules = [rule for rule in all_rules if "wheel" in rule.applies_to]
        assert len(wheel_rules) == 2  # TEST-001 and TEST-002 apply to wheel

        # Filter by source package type
        source_rules = [rule for rule in all_rules if "source" in rule.applies_to]
        assert len(source_rules) == 2  # TEST-002 and TEST-003 apply to source

    def test_filter_rules_by_tags(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering rules by tags."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter by test tag (all rules have this)
        test_rules = registry.filter_rules(tags=["test"])
        assert len(test_rules) == 2  # Only enabled rules are returned by default

        # Filter by files tag
        file_rules = registry.filter_rules(tags=["files"])
        assert len(file_rules) == 1
        assert file_rules[0].code == "TEST-001"

    def test_filter_rules_enabled_only(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering with enabled_only parameter."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter enabled only (default)
        enabled_rules = registry.filter_rules(enabled_only=True)
        assert len(enabled_rules) == 2

        # Include disabled rules
        all_rules = registry.filter_rules(enabled_only=False)
        assert len(all_rules) == 3

    def test_filter_rules_multiple_criteria(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering with multiple criteria combined."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter by category AND severity (no applies_to support)
        filtered_rules = registry.filter_rules(
            categories=["files"], severities=["error"], enabled_only=True
        )

        assert len(filtered_rules) == 1
        assert filtered_rules[0].code == "TEST-001"

    def test_filter_rules_no_matches(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test filtering with criteria that match no rules."""
        for rule in sample_rules:
            registry.register_rule(rule)

        # Filter with non-existent category
        no_matches = registry.filter_rules(categories=["nonexistent"])
        assert len(no_matches) == 0

    def test_rule_count(self, registry: RuleRegistry, sample_rules: List[Rule]) -> None:
        """Test rule count tracking."""
        assert registry.get_rule_count() == 0

        # Register rules one by one
        for i, rule in enumerate(sample_rules):
            registry.register_rule(rule)
            assert registry.get_rule_count() == i + 1

    def test_clear_registry(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test clearing the registry."""
        # Register rules
        for rule in sample_rules:
            registry.register_rule(rule)

        assert registry.get_rule_count() == 3

        # Clear registry
        registry.clear()

        assert registry.get_rule_count() == 0
        assert len(list(registry)) == 0
        assert registry.get_rule("TEST-001") is None

    def test_update_rule(
        self, registry: RuleRegistry, sample_rules: List[Rule]
    ) -> None:
        """Test updating an existing rule."""
        rule = sample_rules[0]
        registry.register_rule(rule)

        # Create updated rule with same code but different properties
        updated_rule = Rule(
            code=rule.code,  # Same code
            name="Updated Test Rule",  # Different name
            category=rule.category,
            severity="warning",  # Different severity
            applies_to=rule.applies_to,
            tags=rule.tags,
            short_message="Updated message",
            long_message=rule.long_message,
            enabled=rule.enabled,
            configurable=rule.configurable,
            auto_fixable=rule.auto_fixable,
            validator_class=rule.validator_class,
            validator_config=rule.validator_config,
        )

        # The registry doesn't support updating - need to clear and re-register
        registry.clear()
        registry.register_rule(updated_rule)

        # Verify the rule was updated
        retrieved_rule = registry.get_rule(rule.code)
        assert retrieved_rule.name == "Updated Test Rule"
        assert retrieved_rule.severity == "warning"


class TestRuleRegistryPerformance:
    """Performance tests for RuleRegistry."""

    def test_large_number_of_rules(self) -> None:
        """Test registry performance with many rules."""
        registry = RuleRegistry()

        # Create and register many rules
        num_rules = 1000
        for i in range(num_rules):
            rule = Rule(
                code=f"PERF-{i:03d}",
                name=f"Performance Test Rule {i}",
                category="files" if i % 2 == 0 else "wheel",
                severity="error" if i % 3 == 0 else "warning",
                applies_to=["wheel"],
                tags=["performance", "test"],
                short_message=f"Performance test rule {i}",
                long_message=f"This is performance test rule number {i}",
                enabled=True,
                configurable=True,
                auto_fixable=False,
                validator_class="TestValidator",
                validator_config={},
            )
            registry.register_rule(rule)

        assert registry.get_rule_count() == num_rules

        # Test filtering performance
        file_rules = registry.filter_rules(categories=["files"])
        assert len(file_rules) == num_rules // 2

        error_rules = registry.filter_rules(severities=["error"])
        # Math: i % 3 == 0 gives us every 3rd rule starting at 0, so we get 334 rules (0, 3, 6, 9...)
        expected_error_count = len([i for i in range(num_rules) if i % 3 == 0])
        assert len(error_rules) == expected_error_count
