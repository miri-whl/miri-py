"""Running the declarative rules and routing what they find.

The rule engine half of the linter: loading the shipped definitions,
deciding which apply to an artifact, dispatching each to the validator it
names, and folding the findings into the right layer result.

Split out of a 1275-line module. `_execute_single_rule` is 155 lines and
`_integrate_rule_issues` reaches nesting depth 7; both are noted in the
Phase 4.0 plan and neither is flattened here — moving them and changing
them at once is how a refactor stops being verifiable.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

from ..constants.rules import BUILTIN_RULES_DIR
from ..constants.validation import PACKAGE_TYPE_INSTALLED, PACKAGE_TYPE_WHEEL
from ..models.results import (
    BestPracticesResult,
    ExternalToolsResult,
    MIRIComplianceResult,
    PackageInfo,
    QualityAssessmentResult,
    StandardWHLResult,
)

if TYPE_CHECKING:
    # Imported for typing only: importing it at module level pulls
    # `validators.changelog_validator` in before `main` finishes, and
    # the cycle leaves LinterReport's forward references unresolved
    # when pydantic builds its schema.
    from ..rules import RuleLoader, RuleRegistry
    from ..rules.models import Rule, ValidationIssue
    from ..validators.changelog_validator import ChangelogValidationResult

logger = logging.getLogger(__name__)


class RuleExecution:
    """Loading, selecting and running the declarative rules.

    A mixin: MIRILinter constructs the two collaborators below, and they
    are annotated here rather than left implicit so the contract this
    half depends on is stated where it is used. Annotations only — an
    assignment would shadow what __init__ sets.

    Attributes:
        rule_loader: Reads rule definitions off disk.
        rule_registry: Holds the loaded rules and answers which apply.
    """

    rule_loader: RuleLoader
    rule_registry: RuleRegistry

    def _load_built_in_rules(self) -> None:
        """Load built-in validation rules from the rules directory."""
        try:
            # `.parent.parent`: this module moved into `linting/`, and
            # BUILTIN_RULES_DIR is relative to the linter package. A
            # single `.parent` here resolves to `linting/rules/definitions`,
            # which does not exist — and `_load_built_in_rules` swallows a
            # missing directory with a warning, so the move would have
            # silently returned every rule to zero.
            rules_dir = Path(__file__).parent.parent / BUILTIN_RULES_DIR
            if rules_dir.exists():
                rules = self.rule_loader.load_rules_from_directory(rules_dir)
                # Register each rule (skip duplicates)
                registered_count = 0
                for rule in rules:
                    try:
                        self.rule_registry.register_rule(rule)
                        registered_count += 1
                    except ValueError as e:
                        if "already registered" in str(e):
                            logger.debug(f"Skipping duplicate rule {rule.code}")
                        else:
                            raise
                logger.info(
                    f"Loaded {registered_count} built-in validation rules ({len(rules)} total found)"
                )
            else:
                logger.warning("Built-in rules directory not found")
        except Exception as e:
            logger.warning(f"Failed to load built-in rules: {e}")

    def _execute_rules(self, package_info: PackageInfo) -> list[ValidationIssue]:
        """Execute all applicable rules against the package.

        Args:
            package_info: Package information for rule execution

        Returns:
            List of validation issues found by rules
        """

        # Get all enabled rules
        enabled_rules = self.rule_registry.get_enabled_rules()

        if not enabled_rules:
            logger.info("No rules loaded, skipping rule-based validation")
            return []

        logger.info(f"Executing {len(enabled_rules)} validation rules")
        logger.info(f"Package type: {package_info.package_type}")

        # Execute rules and collect issues
        all_issues = []
        applicable_rules = 0

        for rule in enabled_rules:
            try:
                # Check if rule applies to this package type
                logger.debug(
                    f"Checking rule {rule.code}: applies_to={rule.applies_to}, package_type={package_info.package_type}"
                )

                if not package_info.matches(rule.applies_to):
                    logger.debug(
                        f"Skipping rule {rule.code} - doesn't apply to {package_info.package_type}"
                    )
                    continue

                applicable_rules += 1
                logger.debug(f"Executing rule {rule.code}: {rule.name}")

                # Execute rule (simplified - in real implementation would use validators)
                issues = self._execute_single_rule(rule, package_info)
                logger.debug(f"Rule {rule.code} found {len(issues)} issues")
                all_issues.extend(issues)

            except Exception as e:
                logger.warning(f"Failed to execute rule {rule.code}: {e}")

        logger.info(
            f"Applied {applicable_rules} rules to package type {package_info.package_type}"
        )
        logger.info(f"Found {len(all_issues)} rule violations")
        return all_issues

    def _execute_single_rule(
        self, rule: Rule, package_info: PackageInfo
    ) -> list[ValidationIssue]:
        """Execute a single rule against the package.

        Args:
            rule: Rule to execute
            package_info: Package information

        Returns:
            List of validation issues found by this rule
        """
        from ..rules.models import ValidationIssue

        # Every shipped rule declares the validator that implements it,
        # in `validator_class`. This method used to ignore that field and
        # branch on `category` with inline heuristics instead — and the
        # `files`/`pyproject` branch emitted an issue unconditionally,
        # without looking at the package at all. With all sixteen rules
        # loading, that meant eight guaranteed false positives on every
        # package: run against this repository, which has a README, a
        # LICENSE and a pyproject.toml, it reported each of them missing.
        #
        # Dispatch to the declared validator when there is one. The
        # category branches below remain for rules that declare none.
        delegated = self._delegate_to_validator(rule, package_info)
        if delegated is not None:
            return delegated

        issues = []

        if rule.category == "metadata":
            # Metadata validation rules - be more aggressive in finding issues
            if "version" in rule.code.lower():
                if package_info.version == "unknown" or not package_info.version:
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity=rule.severity,
                            message=f"[{rule.code}] Package version is unknown or missing",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )
                else:
                    # Check version format for installed packages
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity="warning",
                            message=f"[{rule.code}] Version format validation: {package_info.version}",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )

            elif "required" in rule.code.lower():
                # Always flag required metadata checks for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Required metadata validation: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

            elif "email" in rule.code.lower():
                # Email format validation - always flag for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Email format validation: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "security":
            # Security validation rules - always flag for installed packages
            if package_info.package_type == PACKAGE_TYPE_INSTALLED:
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Security check: {rule.name} for {package_info.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "wheel":
            # Wheel structure validation
            if package_info.package_type == PACKAGE_TYPE_WHEEL:
                if package_info.size_bytes < 1000:
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity=rule.severity,
                            message=f"[{rule.code}] Wheel file appears to be very small ({package_info.size_bytes} bytes)",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )
            elif package_info.package_type == PACKAGE_TYPE_INSTALLED:
                # Check wheel compliance for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Wheel compliance check: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category in ["files", "pyproject"]:
            # File structure and pyproject.toml validation
            issues.append(
                ValidationIssue(
                    rule_code=rule.code,
                    rule_name=rule.name,
                    category=rule.category,
                    severity=rule.severity,
                    message=f"[{rule.code}] File structure check: {rule.name}",
                    description=rule.long_message,
                    fix_suggestion=rule.fix_message,
                    file_path=package_info.path,
                )
            )

        return issues

    def _integrate_rule_issues(
        self,
        rule_issues: list[ValidationIssue],
        standard_whl_result: StandardWHLResult,
        external_tools_result: ExternalToolsResult,
        miri_compliance_result: MIRIComplianceResult,
        quality_assessment_result: QualityAssessmentResult,
        best_practices_result: BestPracticesResult,
        changelog_result: ChangelogValidationResult,
    ) -> None:
        """Integrate rule-based validation issues into layer results.

        Args:
            rule_issues: Issues found by rule-based validation
            standard_whl_result: Standard WHL validation result to update
            external_tools_result: External tools validation result to update
            miri_compliance_result: MIRI compliance result to update
            quality_assessment_result: Quality assessment result to update
            best_practices_result: Best practices result to update
            changelog_result: Changelog validation result to update
        """
        if not rule_issues:
            logger.info("No rule issues to integrate")
            return

        logger.info(f"Integrating {len(rule_issues)} rule issues into layer results")

        # Group issues by category
        issues_by_category: dict[str, list[ValidationIssue]] = {}
        for issue in rule_issues:
            category = (
                issue.category
                if isinstance(issue.category, str)
                else issue.category.value
            )
            if category not in issues_by_category:
                issues_by_category[category] = []
            issues_by_category[category].append(issue)

        logger.info(f"Issues grouped by category: {list(issues_by_category.keys())}")

        # Integrate into appropriate layers
        for category, issues in issues_by_category.items():
            logger.info(f"Processing {len(issues)} issues in category '{category}'")

            if category in ["metadata", "wheel", "files", "pyproject"]:
                # Add to standard WHL layer
                standard_whl_result.record_issues(issues)

            elif category in [
                "external_tools",
                "twine",
                "check_wheel_contents",
                "pydistcheck",
                "pyroma",
            ]:
                # Add to external tools layer
                external_tools_result.record_issues(issues)

            elif category in ["miri-metadata", "miri-api", "miri-patterns", "miri"]:
                # Add to MIRI compliance layer
                miri_compliance_result.record_issues(issues)

            elif category in [
                "performance",
                "style",
                "typing",
                "docs",
                "testing",
                "quality",
                "documentation",
            ]:
                # Add to quality assessment layer
                # This layer never invalidated on its own errors. Preserved
                # rather than corrected: changing it moves scores.
                quality_assessment_result.record_issues(
                    issues, invalidates_on_error=False
                )

            elif category in ["security", "best_practices"]:
                # Add to best practices layer
                # This layer never invalidated on its own errors. Preserved
                # rather than corrected: changing it moves scores.
                best_practices_result.record_issues(issues, invalidates_on_error=False)

            elif category in [
                "changelog",
                "documentation",
                "versioning",
                "miri_compatibility",
                "maintenance",
            ]:
                # Add to changelog validation layer
                changelog_result.record_issues(issues)

        logger.info("Rule issue integration completed")

        logger.info(f"Integrated {len(rule_issues)} rule issues into validation layers")

    def _delegate_to_validator(
        self, rule: Rule, package_info: PackageInfo
    ) -> list[ValidationIssue] | None:
        """Run the validator a rule names, if it names one.

        Args:
            rule: The rule to execute.
            package_info: What was detected about the package.

        Returns:
            The issues that validator raised, or None when the rule
            declares no validator, or when the named class cannot be
            reached — in which case the caller falls back rather than
            reporting nothing, since a rule that silently produces no
            issues is indistinguishable from one that passed.
        """
        import importlib

        declared = getattr(rule, "validator_class", "") or ""
        if not declared:
            return None

        module_name, _, class_name = declared.rpartition(".")
        try:
            validator = getattr(importlib.import_module(module_name), class_name)()
        except (ImportError, AttributeError, TypeError) as error:
            logger.warning(
                f"Rule {rule.code} names validator {declared}, which could not "
                f"be loaded; falling back to category handling: {error}"
            )
            return None

        # The validators select which check to run from `rule_code` in the
        # config — `FileExistenceValidator._should_check_readme` and its
        # siblings read it directly — so a rule's identity has to travel
        # with it. Omitting it makes every check silently decline, which
        # is how the first cut of this dispatch turned eight false
        # positives into eight false negatives.
        config = dict(getattr(rule, "validator_config", None) or {})
        config.setdefault("rule_code", rule.code)
        config.setdefault("rule_name", rule.name)
        config.setdefault("category", str(rule.category))
        config.setdefault("severity", str(rule.severity))

        try:
            return list(
                validator.validate(
                    package_info.path,
                    package_info.model_dump()
                    if hasattr(package_info, "model_dump")
                    else {},
                    config,
                )
            )
        except Exception as error:
            # Loud, and empty rather than falling through to the category
            # placeholder: a broken validator must not be replaced by a
            # branch that reports a finding it never established.
            logger.warning(f"Rule {rule.code} validator raised: {error}")
            return []
