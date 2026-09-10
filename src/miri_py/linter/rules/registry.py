"""Rule registry for managing validation rules.

The registry provides centralized management of all validation rules,
including loading, filtering, and execution coordination.
"""

import logging
from collections.abc import Iterator

from ...constants.mappings import PepTally
from .models import Rule, RuleCategory, RuleConfig, RuleSet, RuleSeverity


class RuleRegistry:
    """Central registry for all validation rules.

    Manages rule loading, filtering, and provides access to rules
    for validation execution.
    """

    def __init__(self) -> None:
        """Initialize the rule registry."""
        self.logger = logging.getLogger(__name__)
        self._rules: dict[str, Rule] = {}
        self._rule_sets: dict[str, RuleSet] = {}
        self._categories: dict[RuleCategory, list[str]] = {}

        # Initialize category mapping
        for category in RuleCategory:
            self._categories[category] = []

    def register_rule(self, rule: Rule) -> None:
        """Register a single rule.

        Args:
            rule: Rule to register

        Raises:
            ValueError: If rule code already exists
        """
        if rule.code in self._rules:
            raise ValueError(f"Rule code '{rule.code}' already registered")

        self._rules[rule.code] = rule
        self._categories[rule.category].append(rule.code)

        self.logger.debug(f"Registered rule {rule.code}: {rule.name}")

    def register_rule_set(self, rule_set: RuleSet) -> None:
        """Register a complete rule set.

        Args:
            rule_set: Rule set to register
        """
        self._rule_sets[rule_set.name] = rule_set

        for rule in rule_set.rules:
            self.register_rule(rule)

        self.logger.info(
            f"Registered rule set '{rule_set.name}' with {len(rule_set.rules)} rules"
        )

    def get_rule(self, code: str) -> Rule | None:
        """Get a rule by code.

        Args:
            code: Rule code to lookup

        Returns:
            Rule if found, None otherwise
        """
        return self._rules.get(code)

    def get_rules_by_category(self, category: RuleCategory) -> list[Rule]:
        """Get all rules in a category.

        Args:
            category: Category to filter by

        Returns:
            List of rules in the category
        """
        rule_codes = self._categories.get(category, [])
        return [self._rules[code] for code in rule_codes]

    def get_rules_by_severity(self, severity: RuleSeverity) -> list[Rule]:
        """Get all rules with a specific severity.

        Args:
            severity: Severity level to filter by

        Returns:
            List of rules with the specified severity
        """
        return [rule for rule in self._rules.values() if rule.severity == severity]

    def get_enabled_rules(self, config: RuleConfig | None = None) -> list[Rule]:
        """Get all enabled rules based on configuration.

        Args:
            config: Rule configuration (uses defaults if None)

        Returns:
            List of enabled rules
        """
        if config is None:
            return [rule for rule in self._rules.values() if rule.enabled]

        enabled_rules = []

        for rule in self._rules.values():
            # Check if rule is explicitly disabled
            if rule.code in config.disabled_rules:
                continue

            # Check if rule category is enabled
            if rule.category not in config.enabled_categories:
                continue

            # Check if rule is enabled by default or explicitly enabled
            if rule.enabled or rule.code not in config.disabled_rules:
                enabled_rules.append(rule)

        return enabled_rules

    def filter_rules(
        self,
        categories: list[RuleCategory] | None = None,
        severities: list[RuleSeverity] | None = None,
        tags: list[str] | None = None,
        enabled_only: bool = True,
        config: RuleConfig | None = None,
    ) -> list[Rule]:
        """Filter rules by multiple criteria.

        Args:
            categories: Categories to include (None for all)
            severities: Severities to include (None for all)
            tags: Tags to include (None for all)
            enabled_only: Whether to only include enabled rules
            config: Rule configuration for enabled/disabled status

        Returns:
            Filtered list of rules
        """
        rules = list(self._rules.values())

        # Filter by enabled status
        if enabled_only:
            rules = self.get_enabled_rules(config)

        # Filter by categories
        if categories:
            rules = [rule for rule in rules if rule.category in categories]

        # Filter by severities
        if severities:
            rules = [rule for rule in rules if rule.severity in severities]

        # Filter by tags
        if tags:
            rules = [rule for rule in rules if any(tag in rule.tags for tag in tags)]

        return rules

    def get_rule_codes(self) -> set[str]:
        """Get all registered rule codes.

        Returns:
            Set of all rule codes
        """
        return set(self._rules.keys())

    def get_categories(self) -> list[RuleCategory]:
        """Get all categories with registered rules.

        Returns:
            List of categories that have rules
        """
        return [
            category for category, rule_codes in self._categories.items() if rule_codes
        ]

    def get_rule_count(self) -> int:
        """Get total number of registered rules.

        Returns:
            Number of registered rules
        """
        return len(self._rules)

    def get_rule_count_by_category(self) -> dict[RuleCategory, int]:
        """Get rule count by category.

        Returns:
            Dictionary mapping categories to rule counts
        """
        return {
            category: len(rule_codes)
            for category, rule_codes in self._categories.items()
            if rule_codes
        }

    def get_rules_by_pep(self, pep_reference: str) -> list[Rule]:
        """Get all rules that validate a specific PEP.

        Args:
            pep_reference: PEP reference (e.g., 'PEP 566', 'PEP 427')

        Returns:
            List of rules that validate the specified PEP
        """
        return [
            rule for rule in self._rules.values() if rule.pep_reference == pep_reference
        ]

    def get_pep_references(self) -> list[str]:
        """Get all PEP references covered by registered rules.

        Returns:
            List of unique PEP references
        """
        pep_refs = set()
        for rule in self._rules.values():
            if rule.pep_reference:
                pep_refs.add(rule.pep_reference)
        return sorted(pep_refs)

    def get_rule_count_by_pep(self) -> PepTally:
        """Get rule count by PEP reference.

        Returns:
            Dictionary mapping PEP references to rule counts
        """
        pep_counts: dict[str, int] = {}
        for rule in self._rules.values():
            if rule.pep_reference:
                pep_counts[rule.pep_reference] = (
                    pep_counts.get(rule.pep_reference, 0) + 1
                )
        return pep_counts

    def validate_rule_codes(self, codes: list[str]) -> list[str]:
        """Validate that rule codes exist.

        Args:
            codes: Rule codes to validate

        Returns:
            List of invalid rule codes
        """
        return [code for code in codes if code not in self._rules]

    def clear(self) -> None:
        """Clear all registered rules."""
        self._rules.clear()
        self._rule_sets.clear()
        for category in RuleCategory:
            self._categories[category] = []

        self.logger.info("Cleared all registered rules")

    def __len__(self) -> int:
        """Get number of registered rules."""
        return len(self._rules)

    def __contains__(self, code: str) -> bool:
        """Check if rule code is registered."""
        return code in self._rules

    def __iter__(self) -> Iterator["Rule"]:
        """Iterate over all rules."""
        return iter(self._rules.values())
