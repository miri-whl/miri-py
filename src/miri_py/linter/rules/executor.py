"""Rule executor for running validation rules against packages.

Coordinates the execution of validation rules and collects results
into structured validation issues.
"""

import importlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Type

from .models import Rule, RuleConfig, ValidationIssue
from .registry import RuleRegistry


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
        self._validator_cache: Dict[str, Any] = {}

    def execute_rule(
        self,
        rule: Rule,
        package_path: Path,
        package_info: Dict[str, Any],
        config: Optional[RuleConfig] = None,
    ) -> List[ValidationIssue]:
        """Execute a single rule against a package.

        Args:
            rule: Rule to execute
            package_path: Path to package being validated
            package_info: Package information dictionary
            config: Rule configuration

        Returns:
            List of validation issues found by the rule
        """
        try:
            # Get or create validator instance
            validator = self._get_validator(rule)

            # Apply rule-specific configuration
            rule_config = self._get_rule_config(rule, config)

            # Execute validation
            issues = validator.validate(
                package_path=package_path, package_info=package_info, config=rule_config
            )

            # Convert to ValidationIssue objects if needed
            validation_issues = []
            for issue in issues:
                if isinstance(issue, ValidationIssue):
                    validation_issues.append(issue)
                elif isinstance(issue, dict):
                    validation_issues.append(self._create_validation_issue(rule, issue))
                else:
                    # Handle string or other simple issue formats
                    validation_issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity=rule.severity,
                            message=str(issue),
                            auto_fixable=rule.auto_fixable,
                        )
                    )

            self.logger.debug(f"Rule {rule.code} found {len(validation_issues)} issues")
            return validation_issues

        except Exception as e:
            self.logger.error(f"Error executing rule {rule.code}: {e}")

            # Return error as validation issue
            return [
                ValidationIssue(
                    rule_code=rule.code,
                    rule_name=rule.name,
                    category=rule.category,
                    severity="error",
                    message=f"Rule execution failed: {e}",
                    context={"execution_error": str(e)},
                )
            ]

    def execute_rules(
        self,
        rules: List[Rule],
        package_path: Path,
        package_info: Dict[str, Any],
        config: Optional[RuleConfig] = None,
    ) -> List[ValidationIssue]:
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
        package_info: Dict[str, Any],
        config: Optional[RuleConfig] = None,
    ) -> List[ValidationIssue]:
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
            validator = validator_class(rule.validator_config)
            self._validator_cache[rule.validator_class] = validator

            return validator

        except Exception as e:
            raise ImportError(f"Failed to load validator {rule.validator_class}: {e}")

    def _get_rule_config(
        self, rule: Rule, config: Optional[RuleConfig]
    ) -> Dict[str, Any]:
        """Get effective configuration for a rule.

        Args:
            rule: Rule to get configuration for
            config: Global rule configuration

        Returns:
            Effective rule configuration
        """
        # Start with rule's default config
        rule_config = rule.validator_config.copy()

        # Always include rule identification in config
        rule_config["rule_code"] = rule.code
        rule_config["rule_name"] = rule.name
        rule_config["severity"] = rule.severity
        rule_config["category"] = rule.category

        # Apply global config overrides
        if config and rule.code in config.rule_configs:
            rule_config.update(config.rule_configs[rule.code])

        return rule_config

    def _rule_applies(self, rule: Rule, package_info: Dict[str, Any]) -> bool:
        """Check if a rule applies to a package.

        Args:
            rule: Rule to check
            package_info: Package information

        Returns:
            True if rule applies to this package
        """
        # Check package type
        package_type = package_info.get("package_type", "unknown")
        if "all" not in rule.applies_to and package_type not in rule.applies_to:
            return False

        # Check Python version (if specified)
        if rule.python_versions:
            python_version = package_info.get("python_version")
            if python_version and python_version not in rule.python_versions:
                return False

        return True

    def _create_validation_issue(
        self, rule: Rule, issue_data: Dict[str, Any]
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
            try:
                message = message.format(**issue_data["context"])
            except (KeyError, ValueError):
                # If formatting fails, use original message
                pass

        return ValidationIssue(
            rule_code=rule.code,
            rule_name=rule.name,
            category=rule.category,
            severity=issue_data.get("severity", rule.severity),
            message=message,
            description=issue_data.get("description", rule.long_message),
            fix_suggestion=issue_data.get("fix_suggestion", rule.fix_message),
            file_path=issue_data.get("file_path"),
            line_number=issue_data.get("line_number"),
            column_number=issue_data.get("column_number"),
            context=issue_data.get("context", {}),
            auto_fixable=issue_data.get("auto_fixable", rule.auto_fixable),
        )

    def clear_cache(self) -> None:
        """Clear the validator instance cache."""
        self._validator_cache.clear()
        self.logger.debug("Cleared validator cache")

    def get_validator_info(self) -> Dict[str, Any]:
        """Get information about loaded validators.

        Returns:
            Dictionary with validator information
        """
        return {
            "cached_validators": len(self._validator_cache),
            "validator_classes": list(self._validator_cache.keys()),
        }
