"""
Pydantic models for MIRI-py data structures.

This module contains all the Pydantic models used throughout the application
for data validation, serialization, and configuration management.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from miri_py.constants.config import (
    DEFAULT_APP_NAME,
    DEFAULT_AUTO_FIX,
    DEFAULT_CACHE_DIR,
    DEFAULT_DEBUG,
    DEFAULT_ENABLE_CACHING,
    DEFAULT_LOG_LEVEL,
    DEFAULT_MAX_ERRORS,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SCHEMA_DIR,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_VALIDATION_LEVEL,
    ENV_PREFIX,
)
from miri_py.constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_COMPLEX,
    COMPLEXITY_INTERMEDIATE,
    COMPLEXITY_MODERATE,
    COMPLEXITY_SIMPLE,
    COMPLEXITY_UNKNOWN,
)

# Each limit was written twice: once in the comparison and once
# into the message the caller reads.
MAX_KEYWORD_LENGTH: Final[int] = 30
MAX_TAG_LENGTH: Final[int] = 20


class PackageInfo(BaseModel):
    """Package information model with validation."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Package name",
        pattern="^[a-zA-Z0-9][a-zA-Z0-9._-]*$",
    )
    version: str = Field(
        ...,
        description="Package version (semantic versioning)",
        pattern=r"^\d+\.\d+\.\d+(?:[-+][a-zA-Z0-9._-]+)*$",
    )
    description: str | None = Field(
        None, max_length=500, description="Package description"
    )
    author: str | None = Field(
        None, max_length=100, description="Primary package author"
    )
    authors: list[str] = Field(
        default_factory=list, description="List of package authors"
    )
    license: str | None = Field(None, max_length=50, description="Package license")
    homepage: str | None = Field(
        None, description="Package homepage URL", pattern=r"^https?://.*"
    )
    repository: str | None = Field(
        None, description="Package repository URL", pattern=r"^https?://.*"
    )
    security_policy: str | None = Field(
        None,
        description=(
            "URL of the project's security policy, from a [project.urls] "
            "entry naming one. Feeds support.security_policy in "
            "lifecycle.json (MIRI-PY-027), which is how an agent finds "
            "where to report a vulnerability without guessing."
        ),
        pattern=r"^https?://.*",
    )
    keywords: list[str] = Field(
        default_factory=list, max_length=20, description="Package keywords"
    )
    python_requires: str | None = Field(None, description="Required Python version")
    created_at: datetime = Field(
        default_factory=datetime.now, description="Package creation timestamp"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate package name format."""
        if not v.replace("-", "").replace("_", "").replace(".", "").isalnum():
            raise ValueError(
                "Package name must be alphanumeric with hyphens, underscores, or dots"
            )
        return v.lower()

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, v: list[str]) -> list[str]:
        """Validate individual keywords."""
        for keyword in v:
            if len(keyword) > MAX_KEYWORD_LENGTH:
                raise ValueError(
                    f"Keywords must be {MAX_KEYWORD_LENGTH} characters or less"
                )
        return [keyword.lower().strip() for keyword in v]

    @model_validator(mode="after")
    def validate_package(self) -> PackageInfo:
        """A description must say more than the name already says.

        Ran `mode="before"` over the raw input, reading `name` and
        `description` out of it with string keys — so the rule was
        stated against two keys that no longer had to exist, and a
        renamed field would have turned it off rather than failing.
        After parsing, both are declared fields and the rule is about
        them.

        Returns:
            The validated model.

        Raises:
            ValueError: When the description merely repeats the name.
        """
        if not self.description:
            return self
        if self.name.lower() in self.description.lower():
            raise ValueError("Description should not just repeat the package name")
        return self

    model_config = ConfigDict(
        validate_assignment=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "name": "my-awesome-package",
                "version": "1.0.0",
                "description": "An awesome Python package for doing great things",
                "author": "Jane Developer",
                "license": "MIT",
                "keywords": ["python", "awesome", "package"],
            }
        },
    )


class AppConfig(BaseSettings):
    """Application configuration using Pydantic BaseSettings.

    Automatically loads configuration from environment variables
    with MIRI_ prefix and validates all settings.
    """

    # Basic settings
    app_name: str = Field(default=DEFAULT_APP_NAME, description="Application name")
    debug: bool = Field(default=DEFAULT_DEBUG, description="Enable debug mode")
    log_level: str = Field(default=DEFAULT_LOG_LEVEL, description="Logging level")
    verbose: bool = Field(default=False, description="Enable verbose output")
    quiet: bool = Field(default=False, description="Suppress non-error output")

    # File paths
    config_file: Path = Field(
        default=Path("pyproject.toml"), description="Configuration file path"
    )
    schema_dir: Path = Field(default=DEFAULT_SCHEMA_DIR, description="Schema directory")
    output_dir: Path = Field(default=DEFAULT_OUTPUT_DIR, description="Output directory")
    cache_dir: Path | None = Field(
        default=DEFAULT_CACHE_DIR, description="Cache directory"
    )

    # Validation settings
    validation_level: str = Field(
        default=DEFAULT_VALIDATION_LEVEL, description="Default validation level"
    )
    max_errors: int = Field(
        default=DEFAULT_MAX_ERRORS, ge=1, le=100, description="Maximum errors to report"
    )
    timeout_seconds: int = Field(
        default=DEFAULT_TIMEOUT_SECONDS,
        ge=1,
        le=300,
        description="Operation timeout in seconds",
    )
    strict_mode: bool = Field(
        default=False, description="Enable strict validation mode"
    )

    # Feature settings
    enable_caching: bool = Field(
        default=DEFAULT_ENABLE_CACHING, description="Enable result caching"
    )
    auto_fix: bool = Field(
        default=DEFAULT_AUTO_FIX, description="Enable automatic fixes"
    )
    include_examples: bool = Field(
        default=True, description="Include examples in analysis"
    )
    analyze_complexity: bool = Field(
        default=False, description="Enable complexity analysis"
    )
    generate_api_graph: bool = Field(
        default=False, description="Generate API relationship graph"
    )

    # Pattern configuration
    ignored_patterns: list[str] = Field(
        default_factory=list, description="Patterns to ignore during analysis"
    )

    # TODO: Convert to pydantic v2
    # @field_validator("log_level")
    # @classmethod
    # def validate_log_level(cls, v: str) -> str:
    #     """Validate log level."""
    #     if v.upper() not in VALID_LOG_LEVELS:
    #         raise ValueError(f"Log level must be one of: {VALID_LOG_LEVELS}")
    #     return v.upper()

    # `validate_validation_level` and `validate_paths` stood here with
    # their decorators commented out, so pydantic never called either.
    # The first listed three profiles where the CLI offers four —
    # `miri-full` was selectable and absent from the list meant to
    # check it. The second set a default cache directory, which the
    # `cache_dir` field default now does.

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix=ENV_PREFIX,
        case_sensitive=False,
        validate_assignment=True,
        extra="forbid",
    )


class MessageSeverity(StrEnum):
    """The severities a validation result reports, most severe first.

    Declaration order is the report order — `message_groups` iterates
    the enum rather than restating the sequence, so there is one place
    that says errors come before warnings.
    """

    ERRORS = "Errors"
    WARNINGS = "Warnings"
    SUGGESTIONS = "Suggestions"

    @property
    def icon(self) -> str:
        """The marker for this severity.

        It lives with the severity rather than in a renderer so a second
        renderer cannot pair a different icon with the same heading.
        Colour and bullet syntax stay the renderer's business.

        Returns:
            The icon.
        """
        return SEVERITY_ICONS[self]


SEVERITY_ICONS: Final[dict[MessageSeverity, str]] = {
    MessageSeverity.ERRORS: "❌",
    MessageSeverity.WARNINGS: "⚠",
    MessageSeverity.SUGGESTIONS: "💡",
}


class MessageGroup(BaseModel):
    """One severity's messages, ready for a report.

    Attributes:
        severity: Which severity these messages are. The heading and the
            icon both derive from it, so the two cannot disagree.
        messages: The messages themselves, in the order recorded.
    """

    model_config = ConfigDict(frozen=True)

    severity: MessageSeverity = Field(default=MessageSeverity.ERRORS)
    messages: list[str] = Field(default_factory=list)

    @property
    def label(self) -> str:
        """The heading, without decoration or count.

        Returns:
            The severity's name; a renderer appends the count in
            whatever form its output takes.
        """
        return self.severity.value

    @property
    def icon(self) -> str:
        """The marker for this group's severity.

        Returns:
            The icon.
        """
        return self.severity.icon

    def count(self) -> int:
        """How many messages this group holds.

        Returns:
            The message count, which a renderer puts in the heading.
        """
        return len(self.messages)

    def numbered(self) -> tuple[tuple[int, str], ...]:
        """The messages paired with their 1-based position.

        Renderers were calling ``enumerate(..., 1)`` themselves, which
        is where an accidental 0-based list comes from.

        Returns:
            (position, message) pairs, positions starting at 1.
        """
        return tuple(enumerate(self.messages, start=1))


class LabelledMessages(BaseModel):
    """Validation messages tagged with the source that produced them."""

    model_config = ConfigDict(frozen=True)

    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IssueCounts(BaseModel):
    """How many findings of each kind a result carries.

    Attributes:
        errors: How many must be fixed.
        warnings: How many should be addressed.
        suggestions: How many would improve things.
    """

    model_config = ConfigDict(frozen=True)

    errors: int = Field(default=0)
    warnings: int = Field(default=0)
    suggestions: int = Field(default=0)


class SchemaValidationContext(BaseModel):
    """Which schema a validation ran against.

    `ValidationResult.metadata` was `dict[str, Any]`, written at exactly
    one site with two keys and read at none. One of those keys,
    `total_issues`, was `len(errors) + len(warnings)` — a derivation
    from the result's own fields, stored beside them; it is a method on
    the result now. The other names the schema, which is a fact about
    the run and belongs in a field.

    Attributes:
        schema_name: The schema the data was validated against.
    """

    # `extra="forbid"`, because the field this replaced was a bag and
    # callers had filled it with whatever they liked. Ignoring an
    # unrecognised key would silently drop it — which is exactly what
    # happened to three CLI test fixtures passing `files_validated` and
    # friends into a context that declares one field. A caller writing
    # somewhere that is not read should hear about it.
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_name: str = Field(default="")


class ValidationResult(BaseModel):
    """Result of MIRI compliance validation.

    Provides structured validation results with automatic validation
    and helpful methods for result processing.
    """

    is_compliant: bool = Field(
        ..., description="Whether the project passes MIRI compliance validation"
    )
    compliance_level: str = Field(
        ...,
        description="Level of MIRI compliance achieved",
        pattern="^(none|minimal|basic|partial|full|enhanced|metadata-only|schema-only|examples-only)$",
    )
    errors: list[str] = Field(
        default_factory=list, description="List of validation errors that must be fixed"
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="List of validation warnings that should be addressed",
    )
    suggestions: list[str] = Field(
        default_factory=list, description="List of suggestions for improving compliance"
    )

    def error_messages(self) -> tuple[str, ...]:
        """This result's errors, as an immutable copy.

        A tuple rather than the list: a caller handed the list can append
        to it, and handing out an immutable copy makes that impossible
        rather than discouraged.

        Returns:
            The error messages, in the order recorded.
        """
        return tuple(self.errors)

    def warning_messages(self) -> tuple[str, ...]:
        """This result's warnings, as an immutable copy.

        Returns:
            The warning messages, in the order recorded.
        """
        return tuple(self.warnings)

    def labelled(
        self, source: str, *, errors_as_warnings: bool = False
    ) -> LabelledMessages:
        """This result's messages, each prefixed with where it came from.

        Callers were doing this by hand: three loops over `errors`,
        `warnings` and `suggestions`, prefixing each with a filename and
        folding them into their own lists. It was written twice in
        `validator.py`, and the two copies had already diverged — one
        put schema errors into the caller's errors, the other into its
        warnings, because an optional file's schema failure is not fatal.

        That divergence was correct and invisible. Making it a named
        argument puts it in the signature where a reader meets it,
        instead of in the difference between two blocks forty lines
        apart.

        Args:
            source: What produced these messages — a filename, usually.
            errors_as_warnings: Downgrade errors to warnings, for a
                source whose failure is not fatal.

        Returns:
            The labelled messages. Suggestions always arrive as
            warnings: they are advice, and no caller has ever wanted
            them separately.
        """
        labelled_errors = [f"{source}: {message}" for message in self.errors]
        labelled_warnings = [f"{source}: {message}" for message in self.warnings]
        labelled_warnings.extend(
            f"{source} suggestion: {message}" for message in self.suggestions
        )
        if errors_as_warnings:
            return LabelledMessages(
                errors=[], warnings=labelled_errors + labelled_warnings
            )
        return LabelledMessages(errors=labelled_errors, warnings=labelled_warnings)

    def message_groups(self) -> list[MessageGroup]:
        """This result's messages grouped by severity, empties omitted.

        The renderer was running the same block three times: test the
        list, print a heading with its count, then enumerate it from 1.
        Which severities exist and what order they come in are
        properties of the result, not of a report, so they live here.
        Skipping the empty ones is part of that — otherwise a clean run
        prints three headings over nothing.

        Returns:
            The non-empty groups, most severe first.
        """
        by_severity = {
            MessageSeverity.ERRORS: self.errors,
            MessageSeverity.WARNINGS: self.warnings,
            MessageSeverity.SUGGESTIONS: self.suggestions,
        }
        return [
            MessageGroup(severity=severity, messages=list(by_severity[severity]))
            for severity in MessageSeverity
            if by_severity[severity]
        ]

    metadata: SchemaValidationContext | None = Field(
        default=None, description="Which schema produced this result, when one did"
    )
    # Declared rather than stashed under `metadata["file_path"]`, which
    # was the only write into that bag and had no reader anywhere — a
    # value with no home, so nothing could find it to use it.
    file_path: str = Field(
        default="", description="The file this result is about, when it is about one"
    )

    # @validator("compliance_level")
    def validate_compliance_level(cls, v: str) -> str:
        """Validate compliance level is a known value."""
        valid_levels = {
            "none",
            "minimal",
            "basic",
            "partial",
            "full",
            "enhanced",
            "metadata-only",
            "schema-only",
            "examples-only",
        }
        if v not in valid_levels:
            raise ValueError(
                f"Invalid compliance level: {v}. Must be one of: {valid_levels}"
            )
        return v

    @model_validator(mode="after")
    def validate_compliance_consistency(self) -> ValidationResult:
        """A result cannot claim compliance while listing errors.

        This stood here with `# @validator("is_compliant")` commented
        out above it, so pydantic never called it and it was a plain
        method nothing invoked — the guarantee was written and not
        enforced. Every one of the eighteen construction sites derives
        `is_compliant` from `errors` (`not errors`, `len(errors) == 0`,
        or a literal False), so enabling it rejects nothing the codebase
        does today; it stops the next caller that sets the two
        independently.

        Returns:
            This result.

        Raises:
            ValueError: When a compliant result carries errors.
        """
        if self.is_compliant and self.errors:
            raise ValueError("Cannot be compliant if there are errors")
        return self

    def counts(self) -> IssueCounts:
        """How many of each kind this result carries.

        `len(result.errors)`, `len(result.warnings)` and
        `len(result.suggestions)` were written out at six sites in
        `cli/validate.py` alone — three for the summary table and three
        again for the machine payload's summary.

        Returns:
            The three counts.
        """
        return IssueCounts(
            errors=len(self.errors),
            warnings=len(self.warnings),
            suggestions=len(self.suggestions),
        )

    @property
    def has_issues(self) -> bool:
        """Check if there are any errors or warnings."""
        return bool(self.errors or self.warnings)

    @property
    def total_issues(self) -> int:
        """Get total count of errors and warnings.

        `schema_loader` stored this same expression into
        `metadata["total_issues"]` — a second copy of a value this
        model already computed, ninety lines above in the same class.
        The bag is a typed field now, and this is the one answer.
        """
        return len(self.errors) + len(self.warnings)

    @property
    def is_perfect(self) -> bool:
        """Check if validation passed with no issues at all."""
        return self.is_compliant and not self.has_issues

    def add_error(self, message: str) -> None:
        """Add an error message and mark as non-compliant."""
        self.errors.append(message)
        self.is_compliant = False

    def add_warning(self, message: str) -> None:
        """Add a warning message."""
        self.warnings.append(message)

    def add_suggestion(self, message: str) -> None:
        """Add a suggestion message."""
        self.suggestions.append(message)

    model_config = ConfigDict(
        validate_assignment=True,
        extra="forbid",
        json_schema_extra={
            "example": {
                "is_compliant": True,
                "compliance_level": "partial",
                "errors": [],
                "warnings": ["Missing optional documentation"],
                "suggestions": ["Consider adding more examples"],
                "metadata": {"analysis_duration": 1.23},
            }
        },
    )


class SourceComplexityCounts(BaseModel):
    """What an AST walk counted in one source file.

    These six were a dict literal built at `calculate_complexity`, keyed
    by strings that are field names in everything but declaration. Two
    of the six were renamed in transit — `ComplexityVisitor.complexity`
    is published as `cyclomatic_complexity` and `max_depth` as
    `max_nesting_depth` — so the walker's name and the published name
    already differed, with nothing recording that they were the same
    number.

    Nothing reads the bag back. It is written once and carried, which
    is the shape a class has and a dict does not.

    Attributes:
        cyclomatic_complexity: One plus the branch points on the walk.
        lines_of_code: Non-blank lines counted in the file.
        functions_count: Function definitions found.
        classes_count: Class definitions found.
        max_nesting_depth: The deepest block nesting reached.
        cognitive_complexity: Branch points weighted by nesting.
    """

    model_config = ConfigDict(frozen=True)

    cyclomatic_complexity: int = Field(default=0, ge=0)
    lines_of_code: int = Field(default=0, ge=0)
    functions_count: int = Field(default=0, ge=0)
    classes_count: int = Field(default=0, ge=0)
    max_nesting_depth: int = Field(default=0, ge=0)
    cognitive_complexity: int = Field(default=0, ge=0)


class CodeComplexity(BaseModel):
    """Code complexity analysis result."""

    level: str = Field(
        ...,
        description="Complexity level",
        pattern="^(simple|moderate|complex|beginner|intermediate|advanced|unknown)$",
    )
    score: float | None = Field(
        None, ge=0.0, le=100.0, description="Complexity score (0-100)"
    )
    metrics: SourceComplexityCounts = Field(
        default_factory=SourceComplexityCounts,
        description="Detailed complexity metrics",
    )

    # @validator("level")
    def validate_complexity_level(cls, v: str) -> str:
        """Validate complexity level."""
        valid_levels = {
            COMPLEXITY_SIMPLE,
            COMPLEXITY_MODERATE,
            COMPLEXITY_COMPLEX,
            COMPLEXITY_BEGINNER,
            COMPLEXITY_INTERMEDIATE,
            COMPLEXITY_ADVANCED,
            COMPLEXITY_UNKNOWN,
        }
        if v not in valid_levels:
            raise ValueError(
                f"Invalid complexity level: {v}. Must be one of: {valid_levels}"
            )
        return v

    model_config = ConfigDict(validate_assignment=True, extra="forbid")


class ExampleMetadata(BaseModel):
    """Metadata for code examples."""

    name: str = Field(..., min_length=1, description="Example name")
    description: str = Field(..., min_length=1, description="Example description")
    complexity: str = Field(
        default=COMPLEXITY_UNKNOWN, description="Example complexity level"
    )
    tags: list[str] = Field(default_factory=list, description="Example tags")
    estimated_time: str | None = Field(None, description="Estimated time to complete")
    prerequisites: list[str] = Field(
        default_factory=list, description="Required prerequisites"
    )

    # @validator("complexity")
    def validate_complexity(cls, v: str) -> str:
        """Validate complexity level."""
        valid_levels = {
            COMPLEXITY_SIMPLE,
            COMPLEXITY_MODERATE,
            COMPLEXITY_COMPLEX,
            COMPLEXITY_BEGINNER,
            COMPLEXITY_INTERMEDIATE,
            COMPLEXITY_ADVANCED,
            COMPLEXITY_UNKNOWN,
        }
        if v not in valid_levels:
            raise ValueError(f"Invalid complexity level: {v}")
        return v

    # @validator("tags", each_item=True)
    def validate_tags(cls, v: str) -> str:
        """Validate individual tags."""
        if len(v) > MAX_TAG_LENGTH:
            raise ValueError(f"Tags must be {MAX_TAG_LENGTH} characters or less")
        return v.lower().strip()

    model_config = ConfigDict(validate_assignment=True, extra="forbid")
