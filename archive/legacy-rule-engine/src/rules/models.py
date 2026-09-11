"""Rule system data models.

Defines the core data structures for the MIRI linter rule system,
including rules, categories, severity levels, and validation issues.
"""

from __future__ import annotations

import contextlib
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RuleSeverity(StrEnum):
    """Rule severity levels following industry standards."""

    CRITICAL = "critical"  # Blocks distribution/deployment
    ERROR = "error"  # Must be fixed
    WARNING = "warning"  # Should be fixed
    INFO = "info"  # Informational/suggestion
    HINT = "hint"  # Style/optimization suggestion


class RuleCategory(StrEnum):
    """Rule categories for organization and filtering."""

    # Standard compliance categories
    METADATA = "metadata"  # PEP 566 metadata compliance
    WHEEL_STRUCTURE = "wheel"  # PEP 427 wheel format
    PYPROJECT = "pyproject"  # PEP 621/517/518 pyproject.toml
    FILE_STRUCTURE = "files"  # File layout and standards

    # Quality categories
    SECURITY = "security"  # Security vulnerabilities
    PERFORMANCE = "performance"  # Performance issues
    STYLE = "style"  # Code style (PEP 8)
    TYPING = "typing"  # Type annotations
    DOCUMENTATION = "docs"  # Documentation quality
    TESTING = "testing"  # Test coverage and quality

    # MIRI-specific categories
    MIRI_METADATA = "miri-metadata"  # MIRI standard files
    MIRI_API = "miri-api"  # API documentation
    MIRI_PATTERNS = "miri-patterns"  # Usage patterns


def _every_category() -> list[RuleCategory]:
    """Every rule category, as the default enabled set.

    Written as `lambda: list(RuleCategory)`, which types as `list[str]`
    because the members are strings.

    Returns:
        All the categories.
    """
    return list(RuleCategory)


class ValidatorCacheInfo(BaseModel):
    """What the rule executor has loaded.

    A dict literal with two keys, returned as `dict[str, Any]`.

    Attributes:
        cached_validators: How many validator instances are held.
        validator_classes: Their dotted paths.
    """

    model_config = ConfigDict(frozen=True)

    cached_validators: int = Field(default=0)
    validator_classes: list[str] = Field(default_factory=list)


class ValidatorReference(BaseModel):
    """Where a rule's validator class lives.

    Attributes:
        module_path: The module to import.
        class_name: The class to take from it.
        dotted: The two joined, as the rule definition wrote them —
            which is what the executor caches by.
    """

    model_config = ConfigDict(frozen=True)

    module_path: str = Field(default="")
    class_name: str = Field(default="")
    dotted: str = Field(default="")


class Rule(BaseModel):
    """A validation rule definition.

    This model defines a complete validation rule with metadata,
    configuration, and execution logic.
    """

    # Rule identification
    code: str = Field(..., description="Unique rule code (e.g., 'M001', 'STD042')")
    name: str = Field(..., description="Human-readable rule name")
    category: RuleCategory = Field(..., description="Rule category")
    severity: RuleSeverity = Field(..., description="Default severity level")

    # PEP and standards references
    pep_reference: str | None = Field(
        None, description="PEP number this rule validates (e.g., 'PEP 566')"
    )
    pep_section: str | None = Field(
        None, description="Specific PEP section (e.g., 'Required Fields')"
    )
    pep_url: str | None = Field(None, description="Direct link to PEP section")
    standard_reference: str | None = Field(
        None, description="Other standard reference (RFC, ISO, etc.)"
    )

    # Rule documentation
    short_message: str = Field(..., description="Brief issue description")
    long_message: str = Field(..., description="Detailed issue explanation")
    fix_message: str | None = Field(None, description="How to fix the issue")
    documentation_url: str | None = Field(
        None, description="Link to additional documentation"
    )

    # Rule configuration
    enabled: bool = Field(True, description="Whether rule is enabled by default")
    configurable: bool = Field(True, description="Whether rule can be configured")
    auto_fixable: bool = Field(False, description="Whether rule can be auto-fixed")

    # Validation logic
    validator_class: str = Field(
        ..., description="Python class that implements validation"
    )
    validator_config: dict[str, Any] = Field(
        default_factory=dict, description="Validator configuration"
    )

    # Applicability
    applies_to: list[str] = Field(
        default_factory=lambda: ["all"],
        description="Package types this rule applies to",
    )
    python_versions: list[str] = Field(
        default_factory=list, description="Python versions this rule applies to"
    )

    # Related information
    related_rules: list[str] = Field(
        default_factory=list, description="Related rule codes"
    )
    tags: list[str] = Field(
        default_factory=list, description="Additional tags for filtering"
    )

    model_config = ConfigDict(
        validate_assignment=True, extra="forbid", use_enum_values=True
    )

    def validator_reference(self) -> ValidatorReference:
        """Where this rule's validator is declared.

        `validator_class` is a dotted path, and the executor read it
        five times in one method — once to check the cache, once to
        split, once to import, once to store, once to name in the error.

        Returns:
            The reference.

        Raises:
            ValueError: When the field is not a dotted path, which is
                the case `rsplit(".", 1)` answered with a module path of
                "" and an `ImportError` naming an empty module.
        """
        module_path, separator, class_name = self.validator_class.rpartition(".")
        if not separator or not module_path or not class_name:
            raise ValueError(
                f"Rule {self.code} names a validator that is not a dotted "
                f"path: {self.validator_class!r}"
            )
        return ValidatorReference(
            module_path=module_path,
            class_name=class_name,
            dotted=self.validator_class,
        )

    def is_enabled_under(self, config: RuleConfig) -> bool:
        """Whether this rule runs under a configuration.

        The registry asked this in three steps, and the third read:

            if rule.enabled or rule.code not in config.disabled_rules:

        — where the first step had already `continue`d for every rule in
        `disabled_rules`, so the right-hand side was always true and
        `rule.enabled` was never consulted. A rule shipped disabled ran
        anyway, as long as its category was on. The no-config path did
        honour `enabled`, so the two paths disagreed about the same
        rule.

        Args:
            config: The rule configuration.

        Returns:
            True when the rule is enabled, its category is on, and it is
            not explicitly disabled.
        """
        if self.code in config.disabled_rules:
            return False
        if self.category not in config.enabled_categories:
            return False
        return self.enabled

    def matches(
        self,
        categories: list[RuleCategory] | None = None,
        severities: list[RuleSeverity] | None = None,
        tags: list[str] | None = None,
    ) -> bool:
        """Whether this rule passes a set of filters.

        The three tests were three separate list comprehensions in
        `RuleRegistry.filter_rules`, each rebuilding the list.

        Args:
            categories: Categories to include; None for all.
            severities: Severities to include; None for all.
            tags: Tags to include; None for all. A rule matches when it
                carries any of them.

        Returns:
            True when every supplied filter admits this rule.
        """
        if categories and self.category not in categories:
            return False
        if severities and self.severity not in severities:
            return False
        return not (tags and not any(tag in self.tags for tag in tags))

    def issue(
        self,
        message: str,
        *,
        severity: RuleSeverity | None = None,
        description: str | None = None,
        fix_suggestion: str | None = None,
        file_path: Path | None = None,
        line_number: int | None = None,
        column_number: int | None = None,
        context: dict[str, Any] | None = None,
        auto_fixable: bool | None = None,
    ) -> ValidationIssue:
        """One finding attributed to this rule.

        Eleven call sites wrote the same six fields out by hand —
        `rule_code=rule.code, rule_name=rule.name,
        category=rule.category, severity=rule.severity,
        description=rule.long_message,
        fix_suggestion=rule.fix_message` — before adding whatever was
        specific to the finding. Six chances per site to attribute a
        finding to the wrong rule, and eleven places to fix if the
        attribution ever changes.

        Args:
            message: What to tell the caller.
            severity: Overrides this rule's severity, for a finding
                that is milder or worse than the rule's default.
            description: Overrides the rule's long message.
            fix_suggestion: Overrides the rule's fix message.
            file_path: Where the finding is.
            line_number: Which line.
            column_number: Which column.
            context: Anything else worth carrying.
            auto_fixable: Overrides whether this rule can auto-fix.

        Returns:
            The finding, attributed to this rule.
        """
        return ValidationIssue(
            rule_code=self.code,
            rule_name=self.name,
            category=self.category,
            severity=self.severity if severity is None else severity,
            message=message,
            description=self.long_message if description is None else description,
            fix_suggestion=(
                self.fix_message if fix_suggestion is None else fix_suggestion
            ),
            file_path=file_path,
            line_number=line_number,
            column_number=column_number,
            context={} if context is None else context,
            auto_fixable=(self.auto_fixable if auto_fixable is None else auto_fixable),
        )


class ReportedIssue(BaseModel):
    """One finding a validator reported as a dict rather than a model.

    Every validator this package ships returns `list[ValidationIssue]`.
    A custom validator may return dicts instead — that is a documented
    extension point, and therefore a boundary — so the dict is parsed
    here once instead of being read back through nine `.get` calls with
    a `rule.*` fallback spelled out at each one.

    `Rule.issue` already falls back to the rule for every field, so a
    value left unset here simply does not override it. That is why every
    field is optional and why none of them repeats a default.

    Attributes:
        message: What to say, or None to use the rule's short message.
        severity: How bad, or None for the rule's own severity.
        description: The long form, or None for the rule's.
        fix_suggestion: How to repair it, or None for the rule's.
        auto_fixable: Whether a tool can repair it.
        file_path: Where the finding is.
        line_number: Which line.
        column_number: Which column.
        context: Values the message is formatted with.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    message: str | None = None
    severity: RuleSeverity | None = None
    description: str | None = None
    fix_suggestion: str | None = None
    auto_fixable: bool | None = None
    file_path: Path | None = None
    line_number: int | None = None
    column_number: int | None = None
    context: dict[str, Any] = Field(default_factory=dict)

    def as_issue(self, rule: Rule) -> ValidationIssue:
        """This report as a finding attributed to the rule that raised it.

        Args:
            rule: The rule whose validator reported it.

        Returns:
            The finding.
        """
        return rule.issue(
            self.formatted_message(rule),
            severity=self.severity,
            description=self.description,
            fix_suggestion=self.fix_suggestion,
            auto_fixable=self.auto_fixable,
            file_path=self.file_path,
            line_number=self.line_number,
            column_number=self.column_number,
            context=self.context,
        )

    def formatted_message(self, rule: Rule) -> str:
        """The message with its context substituted in.

        Args:
            rule: The rule, for its short message when none was reported.

        Returns:
            The message. A context that does not satisfy the template
            leaves the original standing, which is what the surrounding
            `suppress` did.
        """
        message = self.message if self.message is not None else rule.short_message
        if not self.context:
            return message

        with contextlib.suppress(KeyError, ValueError, IndexError):
            return message.format(**self.context)
        return message


class ValidationIssue(BaseModel):
    """A validation issue found by a rule.

    This represents a specific instance of a rule violation
    found during package validation.
    """

    # Rule information
    rule_code: str = Field(..., description="Rule code that generated this issue")
    rule_name: str = Field(..., description="Human-readable rule name")
    category: RuleCategory = Field(..., description="Issue category")
    severity: RuleSeverity = Field(..., description="Issue severity")

    # Issue details
    message: str = Field(..., description="Formatted issue message")
    description: str | None = Field(None, description="Detailed description")
    fix_suggestion: str | None = Field(None, description="How to fix this issue")

    # Location information
    file_path: Path | None = Field(None, description="File where issue was found")
    line_number: int | None = Field(None, description="Line number (if applicable)")
    column_number: int | None = Field(None, description="Column number (if applicable)")

    # Context
    context: dict[str, Any] = Field(
        default_factory=dict, description="Additional context"
    )
    auto_fixable: bool = Field(
        False, description="Whether this issue can be auto-fixed"
    )

    model_config = ConfigDict(
        validate_assignment=True, extra="forbid", use_enum_values=True
    )


class RuleSet(BaseModel):
    """A collection of rules with metadata.

    Represents a logical grouping of rules, such as all PEP 566
    metadata rules or all security rules.
    """

    name: str = Field(..., description="Rule set name")
    description: str = Field(..., description="Rule set description")
    version: str = Field(..., description="Rule set version")
    rules: list[Rule] = Field(..., description="Rules in this set")

    # Metadata
    author: str | None = Field(None, description="Rule set author")
    license: str | None = Field(None, description="Rule set license")
    homepage: str | None = Field(None, description="Rule set homepage")

    # PEP-specific metadata (optional)
    pep_reference: str | None = Field(None, description="Related PEP reference")
    pep_url: str | None = Field(None, description="PEP URL")

    model_config = ConfigDict(
        validate_assignment=True,
        extra="ignore",  # Allow extra fields for flexibility
    )


class RuleConfig(BaseModel):
    """Configuration for rule execution.

    Allows users to customize rule behavior, enable/disable rules,
    and set custom severity levels.
    """

    # Global settings
    enabled_categories: list[RuleCategory] = Field(
        default_factory=_every_category,
        description="Enabled rule categories",
    )
    disabled_rules: list[str] = Field(
        default_factory=list, description="Disabled rule codes"
    )

    # Severity overrides
    severity_overrides: dict[str, RuleSeverity] = Field(
        default_factory=dict, description="Custom severity levels for specific rules"
    )

    # Rule-specific configuration
    rule_configs: dict[str, dict[str, Any]] = Field(
        default_factory=dict, description="Custom configuration for specific rules"
    )

    # Filtering
    include_patterns: list[str] = Field(
        default_factory=list, description="File patterns to include"
    )
    exclude_patterns: list[str] = Field(
        default_factory=list, description="File patterns to exclude"
    )

    model_config = ConfigDict(
        validate_assignment=True, extra="forbid", use_enum_values=True
    )
