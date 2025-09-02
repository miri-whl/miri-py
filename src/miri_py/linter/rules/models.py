"""Rule system data models.

Defines the core data structures for the MIRI linter rule system,
including rules, categories, severity levels, and validation issues.
"""

from enum import StrEnum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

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
    pep_reference: Optional[str] = Field(
        None, description="PEP number this rule validates (e.g., 'PEP 566')"
    )
    pep_section: Optional[str] = Field(
        None, description="Specific PEP section (e.g., 'Required Fields')"
    )
    pep_url: Optional[str] = Field(None, description="Direct link to PEP section")
    standard_reference: Optional[str] = Field(
        None, description="Other standard reference (RFC, ISO, etc.)"
    )

    # Rule documentation
    short_message: str = Field(..., description="Brief issue description")
    long_message: str = Field(..., description="Detailed issue explanation")
    fix_message: Optional[str] = Field(None, description="How to fix the issue")
    documentation_url: Optional[str] = Field(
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
    validator_config: Dict[str, Any] = Field(
        default_factory=dict, description="Validator configuration"
    )

    # Applicability
    applies_to: List[str] = Field(
        default_factory=lambda: ["all"],
        description="Package types this rule applies to",
    )
    python_versions: List[str] = Field(
        default_factory=list, description="Python versions this rule applies to"
    )

    # Related information
    related_rules: List[str] = Field(
        default_factory=list, description="Related rule codes"
    )
    tags: List[str] = Field(
        default_factory=list, description="Additional tags for filtering"
    )

    model_config = ConfigDict(
        validate_assignment=True, extra="forbid", use_enum_values=True
    )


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
    description: Optional[str] = Field(None, description="Detailed description")
    fix_suggestion: Optional[str] = Field(None, description="How to fix this issue")

    # Location information
    file_path: Optional[Path] = Field(None, description="File where issue was found")
    line_number: Optional[int] = Field(None, description="Line number (if applicable)")
    column_number: Optional[int] = Field(
        None, description="Column number (if applicable)"
    )

    # Context
    context: Dict[str, Any] = Field(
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
    rules: List[Rule] = Field(..., description="Rules in this set")

    # Metadata
    author: Optional[str] = Field(None, description="Rule set author")
    license: Optional[str] = Field(None, description="Rule set license")
    homepage: Optional[str] = Field(None, description="Rule set homepage")

    # PEP-specific metadata (optional)
    pep_reference: Optional[str] = Field(None, description="Related PEP reference")
    pep_url: Optional[str] = Field(None, description="PEP URL")

    model_config = ConfigDict(
        validate_assignment=True, extra="ignore"  # Allow extra fields for flexibility
    )


class RuleConfig(BaseModel):
    """Configuration for rule execution.

    Allows users to customize rule behavior, enable/disable rules,
    and set custom severity levels.
    """

    # Global settings
    enabled_categories: List[RuleCategory] = Field(
        default_factory=lambda: list(RuleCategory),
        description="Enabled rule categories",
    )
    disabled_rules: List[str] = Field(
        default_factory=list, description="Disabled rule codes"
    )

    # Severity overrides
    severity_overrides: Dict[str, RuleSeverity] = Field(
        default_factory=dict, description="Custom severity levels for specific rules"
    )

    # Rule-specific configuration
    rule_configs: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict, description="Custom configuration for specific rules"
    )

    # Filtering
    include_patterns: List[str] = Field(
        default_factory=list, description="File patterns to include"
    )
    exclude_patterns: List[str] = Field(
        default_factory=list, description="File patterns to exclude"
    )

    model_config = ConfigDict(
        validate_assignment=True, extra="forbid", use_enum_values=True
    )
