"""
Pydantic models for MIRI-py data structures.

This module contains all the Pydantic models used throughout the application
for data validation, serialization, and configuration management.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Final

from packaging.version import InvalidVersion, Version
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
    CodeComplexityLevel,
)

# Re-exported, not moved out of reach. These live in
# `core/validation_models.py` since this module crossed the ~700-line
# cap; `core.models.ValidationResult` and its siblings are in the
# published sdk-manifest, so a split must not move a name an agent has
# already been told about. `__all__` below is what keeps them here.
from .validation_models import (
    SEVERITY_ICONS,
    IssueCounts,
    LabelledMessages,
    MessageGroup,
    MessageSeverity,
    SchemaValidationContext,
    ValidationResult,
)

# Each limit was written twice: once in the comparison and once
# into the message the caller reads.
MAX_KEYWORD_LENGTH: Final[int] = 30
MAX_TAG_LENGTH: Final[int] = 20

__all__ = [
    "SEVERITY_ICONS",
    "AppConfig",
    "CodeComplexity",
    "ExampleMetadata",
    "IssueCounts",
    "LabelledMessages",
    "MessageGroup",
    "MessageSeverity",
    "PackageInfo",
    "SchemaValidationContext",
    "SourceComplexityCounts",
    "ValidationResult",
]


# Re-exported, not moved out of reach. These live in
# `core/validation_models.py` since this module crossed the ~700-line
# cap; `core.models.ValidationResult` and its siblings are in the
# published sdk-manifest, so the names stay reachable here.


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
        description="Package version (PEP 440)",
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
            "lifecycle.json — the security-policy check verifies it, and "
            "it is how an agent finds where to report a vulnerability "
            "without guessing."
        ),
        pattern=r"^https?://.*",
    )
    keywords: list[str] = Field(
        default_factory=list, max_length=20, description="Package keywords"
    )
    python_requires: str | None = Field(None, description="Required Python version")

    @field_validator("version")
    @classmethod
    def _version_is_pep_440(cls, value: str) -> str:
        """Reject a version Python packaging itself would not accept.

        This field carried a SemVer regex described as "semantic
        versioning", but the scheme the standard requires is PEP 440,
        and the two disagree about most of the real world: `2.1`,
        CalVer `2024.6`, `1.0.0.post1`, `1.0a1`, epochs and every
        `.devN` are valid PEP 440 and were all refused. Seven of ten
        valid versions tested were rejected, which made `miri generate`
        fail on packages the linter would have passed — MIRI-PY-003
        parses with this same function, so the generator disagreed with
        the checker about the same string.

        Parsed rather than pattern-matched: `packaging` is the reference
        implementation of PEP 440, so there is no regex here to drift
        away from the specification it is meant to encode.

        Args:
            value: The declared version.

        Returns:
            The value unchanged.

        Raises:
            ValueError: When it is not a valid PEP 440 version.
        """
        try:
            Version(value)
        except InvalidVersion as error:
            raise ValueError(f"{value!r} is not a valid PEP 440 version") from error
        return value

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

    # This was a `str` whose pattern admitted all seven `COMPLEXITY_*`
    # values, which is how a field about the *code* came to accept
    # `beginner` — a statement about the reader. The two scales were one
    # flat run of constants, so one regex covered both. The producers
    # (`parsers/analysis/complexity.py`) only ever emit these four.
    level: CodeComplexityLevel = Field(..., description="Complexity level")
    score: float | None = Field(
        None, ge=0.0, le=100.0, description="Complexity score (0-100)"
    )
    metrics: SourceComplexityCounts = Field(
        default_factory=SourceComplexityCounts,
        description="Detailed complexity metrics",
    )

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
