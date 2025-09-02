"""
Pydantic models for MIRI-py data structures.

This module contains all the Pydantic models used throughout the application
for data validation, serialization, and configuration management.
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings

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
    VALID_LOG_LEVELS,
)
from miri_py.constants.metadata import (
    COMPLEXITY_ADVANCED,
    COMPLEXITY_BEGINNER,
    COMPLEXITY_COMPLEX,
    COMPLEXITY_INTERMEDIATE,
    COMPLEXITY_MODERATE,
    COMPLEXITY_SIMPLE,
    COMPLEXITY_UNKNOWN,
    FIELD_AUTHOR,
    FIELD_AUTHORS,
    FIELD_DESCRIPTION,
    FIELD_HOMEPAGE,
    FIELD_KEYWORDS,
    FIELD_LICENSE,
    FIELD_NAME,
    FIELD_REPOSITORY,
    FIELD_VERSION,
)
from miri_py.constants.validation import ComplianceLevel, ValidationLevel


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
    description: Optional[str] = Field(
        None, max_length=500, description="Package description"
    )
    author: Optional[str] = Field(
        None, max_length=100, description="Primary package author"
    )
    authors: List[str] = Field(
        default_factory=list, description="List of package authors"
    )
    license: Optional[str] = Field(None, max_length=50, description="Package license")
    homepage: Optional[str] = Field(
        None, description="Package homepage URL", pattern=r"^https?://.*"
    )
    repository: Optional[str] = Field(
        None, description="Package repository URL", pattern=r"^https?://.*"
    )
    keywords: List[str] = Field(
        default_factory=list, max_items=20, description="Package keywords"
    )
    python_requires: Optional[str] = Field(None, description="Required Python version")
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
    def validate_keywords(cls, v: List[str]) -> List[str]:
        """Validate individual keywords."""
        for keyword in v:
            if len(keyword) > 30:
                raise ValueError("Keywords must be 30 characters or less")
        return [keyword.lower().strip() for keyword in v]

    @model_validator(mode="before")
    @classmethod
    def validate_package(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        """Validate complete package information."""
        name = values.get("name")
        description = values.get("description")

        if name and description and name.lower() in description.lower():
            raise ValueError("Description should not just repeat the package name")

        return values

    class Config:
        """Pydantic configuration."""

        validate_assignment = True
        extra = "forbid"
        schema_extra = {
            "example": {
                "name": "my-awesome-package",
                "version": "1.0.0",
                "description": "An awesome Python package for doing great things",
                "author": "Jane Developer",
                "license": "MIT",
                "keywords": ["python", "awesome", "package"],
            }
        }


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
    cache_dir: Optional[Path] = Field(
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
    ignored_patterns: List[str] = Field(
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

    # @validator("validation_level")
    def validate_validation_level(cls, v: str) -> str:
        """Validate validation level."""
        valid_levels = ["basic", "standard", "strict"]
        if v not in valid_levels:
            raise ValueError(f"Validation level must be one of: {valid_levels}")
        return v

    # @root_validator
    def validate_paths(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        """Validate path configurations."""
        cache_dir = values.get("cache_dir")
        enable_caching = values.get("enable_caching")

        if enable_caching and not cache_dir:
            # Set default cache directory if caching is enabled
            app_name = values.get("app_name", DEFAULT_APP_NAME)
            values["cache_dir"] = Path.home() / ".cache" / app_name

        return values

    class Config:
        """Pydantic configuration."""

        env_file = ".env"
        env_prefix = ENV_PREFIX
        case_sensitive = False
        validate_assignment = True
        extra = "forbid"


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
    errors: List[str] = Field(
        default_factory=list, description="List of validation errors that must be fixed"
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="List of validation warnings that should be addressed",
    )
    suggestions: List[str] = Field(
        default_factory=list, description="List of suggestions for improving compliance"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict, description="Additional validation metadata"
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

    # @validator("is_compliant")
    def validate_compliance_consistency(cls, v: bool, values: Dict[str, Any]) -> bool:
        """Ensure compliance status is consistent with errors."""
        errors = values.get("errors", [])
        if v and errors:
            raise ValueError("Cannot be compliant if there are errors")
        return v

    @property
    def has_issues(self) -> bool:
        """Check if there are any errors or warnings."""
        return bool(self.errors or self.warnings)

    @property
    def total_issues(self) -> int:
        """Get total count of errors and warnings."""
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

    class Config:
        """Pydantic configuration."""

        validate_assignment = True
        extra = "forbid"
        schema_extra = {
            "example": {
                "is_compliant": True,
                "compliance_level": "partial",
                "errors": [],
                "warnings": ["Missing optional documentation"],
                "suggestions": ["Consider adding more examples"],
                "metadata": {"analysis_duration": 1.23},
            }
        }


class CodeComplexity(BaseModel):
    """Code complexity analysis result."""

    level: str = Field(
        ...,
        description="Complexity level",
        pattern="^(simple|moderate|complex|beginner|intermediate|advanced|unknown)$",
    )
    score: Optional[float] = Field(
        None, ge=0.0, le=100.0, description="Complexity score (0-100)"
    )
    metrics: Dict[str, Any] = Field(
        default_factory=dict, description="Detailed complexity metrics"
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

    class Config:
        """Pydantic configuration."""

        validate_assignment = True
        extra = "forbid"


class ExampleMetadata(BaseModel):
    """Metadata for code examples."""

    name: str = Field(..., min_length=1, description="Example name")
    description: str = Field(..., min_length=1, description="Example description")
    complexity: str = Field(
        default=COMPLEXITY_UNKNOWN, description="Example complexity level"
    )
    tags: List[str] = Field(default_factory=list, description="Example tags")
    estimated_time: Optional[str] = Field(
        None, description="Estimated time to complete"
    )
    prerequisites: List[str] = Field(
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
        if len(v) > 20:
            raise ValueError("Tags must be 20 characters or less")
        return v.lower().strip()

    class Config:
        """Pydantic configuration."""

        validate_assignment = True
        extra = "forbid"
