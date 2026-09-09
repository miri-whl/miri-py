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
from typing import TYPE_CHECKING, Final

from ..constants.validation import PACKAGE_TYPE_INSTALLED, PACKAGE_TYPE_WHEEL
from ..models.layers import (
    BestPracticesResult,
    ExternalToolsResult,
    MIRIComplianceResult,
    QualityAssessmentResult,
    StandardWHLResult,
)
from ..models.results import PackageInfo, ValidationResult
from ..rules.location import builtin_definitions_dir
from ..rules.models import RuleCategory, RuleSeverity
from ..rules.validators.config import ValidatorConfig
from .layer_routing import ValidationLayer, invalidates_on_error, layer_for

if TYPE_CHECKING:
    # Imported for typing only: importing it at module level pulls
    # `validators.changelog_validator` in before `main` finishes, and
    # the cycle leaves LinterReport's forward references unresolved
    # when pydantic builds its schema.
    from ..rules import RuleLoader, RuleRegistry
    from ..rules.models import Rule, ValidationIssue
    from ..validators.changelog_validator import ChangelogValidationResult
# Below this a wheel is too small to hold a real package.
SUSPICIOUSLY_SMALL_BYTES: Final[int] = 1000


logger = logging.getLogger(__name__)

# What the registry says when a rule's code is already taken. This
# was matched as a bare substring inside the loader.
DUPLICATE_RULE_MARKER: Final[str] = "already registered"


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
        # Resolved against this module's own `__file__` and a relative
        # constant, which is what silently returned every rule to zero
        # when this module moved into `linting/`. One resolver now
        # answers for the package that owns the data.
        rules_dir = builtin_definitions_dir()
        if not rules_dir.exists():
            logger.warning("Built-in rules directory not found")
            return

        try:
            rules = self.rule_loader.load_rules_from_directory(rules_dir)
        except Exception as error:
            # Deliberately broad, and narrowed once already in review:
            # this is the load boundary for shipped rule definitions, and
            # the linter running with no rules is a far better outcome
            # than the linter not starting. The loader handles per-file
            # failures itself, so reaching here means the directory scan
            # itself failed.
            logger.warning(f"Failed to load built-in rules: {error}")
            return

        registered = sum(self._register(rule) for rule in rules)
        logger.info(
            f"Loaded {registered} built-in validation rules "
            f"({len(rules)} total found)"
        )

    def _register(self, rule: Rule) -> bool:
        """Register one rule, tolerating a code already taken.

        Args:
            rule: The rule to register.

        Returns:
            True when it was registered, False when its code was already
            in the registry. Any other `ValueError` is a real problem
            with the rule and propagates.
        """
        try:
            self.rule_registry.register_rule(rule)
        except ValueError as error:
            if DUPLICATE_RULE_MARKER not in str(error):
                raise
            logger.debug(f"Skipping duplicate rule {rule.code}")
            return False
        return True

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
                        rule.issue(
                            f"[{rule.code}] Package version is unknown or missing",
                            file_path=package_info.path,
                        )
                    )
                else:
                    # Check version format for installed packages
                    issues.append(
                        rule.issue(
                            f"[{rule.code}] Version format validation: {package_info.version}",
                            severity=RuleSeverity.WARNING,
                            file_path=package_info.path,
                        )
                    )

            elif "required" in rule.code.lower():
                # Always flag required metadata checks for installed packages
                issues.append(
                    rule.issue(
                        f"[{rule.code}] Required metadata validation: {rule.name}",
                        file_path=package_info.path,
                    )
                )

            elif "email" in rule.code.lower():
                # Email format validation - always flag for installed packages
                issues.append(
                    rule.issue(
                        f"[{rule.code}] Email format validation: {rule.name}",
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "security":
            # Security validation rules - always flag for installed packages
            if package_info.package_type == PACKAGE_TYPE_INSTALLED:
                issues.append(
                    rule.issue(
                        f"[{rule.code}] Security check: {rule.name} for {package_info.name}",
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "wheel":
            # Wheel structure validation
            if package_info.package_type == PACKAGE_TYPE_WHEEL:
                if package_info.size_bytes < SUSPICIOUSLY_SMALL_BYTES:
                    issues.append(
                        rule.issue(
                            f"[{rule.code}] Wheel file appears to be very small ({package_info.size_bytes} bytes)",
                            file_path=package_info.path,
                        )
                    )
            elif package_info.package_type == PACKAGE_TYPE_INSTALLED:
                # Check wheel compliance for installed packages
                issues.append(
                    rule.issue(
                        f"[{rule.code}] Wheel compliance check: {rule.name}",
                        file_path=package_info.path,
                    )
                )

        elif rule.category in ["files", "pyproject"]:
            # File structure and pyproject.toml validation
            issues.append(
                rule.issue(
                    f"[{rule.code}] File structure check: {rule.name}",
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

        results: dict[ValidationLayer, ValidationResult] = {
            ValidationLayer.STANDARD_WHL: standard_whl_result,
            ValidationLayer.EXTERNAL_TOOLS: external_tools_result,
            ValidationLayer.MIRI_COMPLIANCE: miri_compliance_result,
            ValidationLayer.QUALITY_ASSESSMENT: quality_assessment_result,
            ValidationLayer.BEST_PRACTICES: best_practices_result,
            ValidationLayer.CHANGELOG: changelog_result,
        }

        # `category` is a RuleCategory, and RuleCategory is a StrEnum, so
        # the `isinstance(..., str)` test that stood here was true for
        # every value and its `.value` branch never ran.
        issues_by_category: dict[RuleCategory, list[ValidationIssue]] = {}
        for issue in rule_issues:
            issues_by_category.setdefault(issue.category, []).append(issue)

        logger.info(f"Issues grouped by category: {list(issues_by_category.keys())}")

        for category, issues in issues_by_category.items():
            logger.info(f"Processing {len(issues)} issues in category '{category}'")

            layer = layer_for(category)
            if layer is None:
                # The chain this replaced had no terminal branch, so an
                # unrouted category vanished without a line in the log.
                logger.warning(
                    f"no layer routes rule category '{category}'; "
                    f"{len(issues)} issue(s) were not recorded"
                )
                continue

            results[layer].record_issues(
                issues, invalidates_on_error=invalidates_on_error(layer)
            )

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
        #
        # This built the config a second way: `str(rule.category)` rather
        # than the member, and `setdefault` rather than assignment, so a
        # rule reaching a validator down this path did not get the config
        # it got down the executor's. `for_rule` is the one constructor.
        config = ValidatorConfig.for_rule(rule)

        try:
            return list(
                validator.validate(
                    package_info.path,
                    package_info,
                    config,
                )
            )
        except Exception as error:
            # Loud, and empty rather than falling through to the category
            # placeholder: a broken validator must not be replaced by a
            # branch that reports a finding it never established.
            logger.warning(f"Rule {rule.code} validator raised: {error}")
            return []
