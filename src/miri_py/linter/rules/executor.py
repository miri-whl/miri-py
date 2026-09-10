"""Rule executor for running validation rules against packages.

Coordinates the execution of validation rules and collects results
into structured validation issues.
"""

import contextlib
import importlib
import logging
from pathlib import Path
from typing import Any

from ..models.results import PackageInfo
from .models import Rule, RuleConfig, RuleSeverity, ValidationIssue
from .registry import RuleRegistry
from .validators.config import ValidatorConfig


class RuleExecutor:
    """Executes validation rules against packages.

    Manages the execution of individual rules and collection
    of validation results.
    """

    def __init__(self, registry: RuleRegistry) -> None:
        """Initialize the rule executor.

        Args:
            registry: Rule registry containing available rules
        """
        self.registry = registry
        self.logger = logging.getLogger(__name__)
        self._validator_cache: dict[str, Any] = {}

    def execute_rule(
        self,
        rule: Rule,
        package_path: Path,
        package_info: PackageInfo,
        config: RuleConfig | None = None,
    ) -> list[ValidationIssue]:
        """Execute a single rule against a package.

        Args:
            rule: Rule to execute
            package_path: Path to package being validated
            package_info: Package information
            config: Rule configuration

        Returns:
            List of validation issues found by the rule
        """
        try:
            validator = self._get_validator(rule)
            reported = validator.validate(
                package_path=package_path,
                package_info=package_info,
                config=self._get_rule_config(rule, config),
            )
            issues = [self._as_issue(rule, item) for item in reported]
        except Exception as error:
            # Deliberately broad: a validator is loaded by dotted path
            # and may fail in any way, and one broken rule must not stop
            # the others. The failure is reported as a finding so it is
            # visible rather than silently absent.
            self.logger.error(f"Error executing rule {rule.code}: {error}")
            return [
                rule.issue(
                    f"Rule execution failed: {error}",
                    severity=RuleSeverity.ERROR,
                    context={"execution_error": str(error)},
                )
            ]

        self.logger.debug(f"Rule {rule.code} found {len(issues)} issues")
        return issues

    def _as_issue(self, rule: Rule, reported: object) -> ValidationIssue:
        """One thing a validator reported, as a finding.

        Validators return `ValidationIssue` directly; the dict and bare
        string forms are older shapes still accepted here.

        Args:
            rule: The rule that reported it.
            reported: What the validator returned.

        Returns:
            The finding.
        """
        if isinstance(reported, ValidationIssue):
            return reported
        if isinstance(reported, dict):
            return self._create_validation_issue(rule, reported)
        return rule.issue(str(reported))

    def execute_rules(
        self,
        rules: list[Rule],
        package_path: Path,
        package_info: PackageInfo,
        config: RuleConfig | None = None,
    ) -> list[ValidationIssue]:
        """Execute multiple rules against a package.

        Args:
            rules: List of rules to execute
            package_path: Path to package being validated
            package_info: Package information dictionary
            config: Rule configuration

        Returns:
            Combined list of all validation issues
        """
        all_issues = []

        for rule in rules:
            # Check if rule applies to this package type
            if not self._rule_applies(rule, package_info):
                continue

            issues = self.execute_rule(rule, package_path, package_info, config)
            all_issues.extend(issues)

        self.logger.info(
            f"Executed {len(rules)} rules, found {len(all_issues)} total issues"
        )
        return all_issues

    def execute_all_rules(
        self,
        package_path: Path,
        package_info: PackageInfo,
        config: RuleConfig | None = None,
    ) -> list[ValidationIssue]:
        """Execute all enabled rules against a package.

        Args:
            package_path: Path to package being validated
            package_info: Package information dictionary
            config: Rule configuration

        Returns:
            List of all validation issues found
        """
        enabled_rules = self.registry.get_enabled_rules(config)
        return self.execute_rules(enabled_rules, package_path, package_info, config)

    def _get_validator(self, rule: Rule) -> Any:
        """Get or create a validator instance for a rule.

        Args:
            rule: Rule requiring a validator

        Returns:
            Validator instance
        """
        if rule.validator_class in self._validator_cache:
            return self._validator_cache[rule.validator_class]

        try:
            # Import the validator class
            module_path, class_name = rule.validator_class.rsplit(".", 1)
            module = importlib.import_module(module_path)
            validator_class = getattr(module, class_name)

            # Create validator instance
            validator = validator_class(
                ValidatorConfig.model_validate(rule.validator_config)
            )
            self._validator_cache[rule.validator_class] = validator

            return validator

        except Exception as e:
            raise ImportError(f"Failed to load validator {rule.validator_class}: {e}")

    def _get_rule_config(
        self, rule: Rule, config: RuleConfig | None
    ) -> ValidatorConfig:
        """Get effective configuration for a rule.

        Args:
            rule: Rule to get configuration for
            config: Global rule configuration

        Returns:
            Effective rule configuration
        """
        overrides = (
            config.rule_configs[rule.code]
            if config and rule.code in config.rule_configs
            else None
        )
        return ValidatorConfig.for_rule(rule, overrides)

    def _rule_applies(self, rule: Rule, package_info: PackageInfo) -> bool:
        """Check if a rule applies to a package.

        Args:
            rule: Rule to check
            package_info: Package information

        Returns:
            True if rule applies to this package
        """
        # `rule.python_versions` is not filtered on. The check read
        # `package_info.get("python_version")`, and `PackageInfo`
        # declares no such field — the dict this was handed came from
        # `PackageInfo.model_dump()`, so the key was never present and
        # the inner condition never once fired. Every rule has applied
        # to every Python version regardless of what it declared.
        #
        # Left unfiltered rather than repaired: starting to honour
        # `python_versions` would stop rules from firing that fire
        # today, which moves published scores.
        return "all" in rule.applies_to or package_info.package_type in rule.applies_to

    def _create_validation_issue(
        self, rule: Rule, issue_data: dict[str, Any]
    ) -> ValidationIssue:
        """Create a ValidationIssue from rule and issue data.

        Args:
            rule: Rule that generated the issue
            issue_data: Issue data dictionary

        Returns:
            ValidationIssue object
        """
        # Format message with context
        message = issue_data.get("message", rule.short_message)
        if "context" in issue_data:
            # If formatting fails, the original message stands.
            with contextlib.suppress(KeyError, ValueError):
                message = message.format(**issue_data["context"])

        return rule.issue(
            message,
            severity=issue_data.get("severity", rule.severity),
            description=issue_data.get("description", rule.long_message),
            fix_suggestion=issue_data.get("fix_suggestion", rule.fix_message),
            auto_fixable=issue_data.get("auto_fixable", rule.auto_fixable),
            file_path=issue_data.get("file_path"),
            line_number=issue_data.get("line_number"),
            column_number=issue_data.get("column_number"),
            context=issue_data.get("context", {}),
        )

    def clear_cache(self) -> None:
        """Clear the validator instance cache."""
        self._validator_cache.clear()
        self.logger.debug("Cleared validator cache")

    def get_validator_info(self) -> dict[str, Any]:
        """Get information about loaded validators.

        Returns:
            Dictionary with validator information
        """
        return {
            "cached_validators": len(self._validator_cache),
            "validator_classes": list(self._validator_cache.keys()),
        }
