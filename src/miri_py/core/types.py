"""
Type definitions for MIRI-py.

This module contains TypedDict classes and other type definitions
for structured data used throughout the application.
"""

from pathlib import Path
from typing import Any

from typing_extensions import TypedDict


class APIParameter(TypedDict, total=False):
    """One parameter of a documented callable.

    Was `dict[str, Any]` in the two places that list parameters.

    Attributes:
        name: The parameter's name.
        type: Its annotation, as written.
        default: Its default, as written.
        description: What it is for.
        required: Whether a caller must supply it.
    """

    name: str
    type: str
    default: str
    description: str
    required: bool


class APIMethodInfo(TypedDict, total=False):
    """Type definition for API method information."""

    purpose: str
    parameters: list[APIParameter]
    returns: str


class APIClassInfo(TypedDict, total=False):
    """Type definition for API class information."""

    type: str  # Always "class"
    purpose: str
    file: str
    methods: dict[str, APIMethodInfo]


class APIFunctionInfo(TypedDict, total=False):
    """Type definition for API function information."""

    type: str  # Always "function"
    purpose: str
    file: str
    parameters: list[APIParameter]
    returns: str


class ExamplePattern(TypedDict, total=False):
    """Type definition for example pattern information."""

    id: str
    name: str
    description: str
    examples: list["ExampleMetadata"]
    complexity: str
    category: str
    tags: list[str]
    estimated_time: str | None
    prerequisites: list[str]


class CodeSection(TypedDict, total=False):
    """Type definition for code section information."""

    code: str
    language: str
    title: str
    executable: bool
    line_start: int | None
    line_end: int | None


class ExampleMetadata(TypedDict, total=False):
    """Type definition for example metadata."""

    title: str
    description: str
    code_sections: list[CodeSection]
    complexity: str
    tags: list[str]
    use_case: str
    source_file: str
    validation_status: str
    estimated_time: str | None
    prerequisites: list[str]


class ManifestSchema(TypedDict, total=False):
    """Type definition for SDK manifest structure."""

    schema: str  # "$schema" field
    sdk_version: str
    generated_at: str
    miri_version: str
    # `QuickReference`, `ErrorHandling` and `Configuration` are declared
    # below in this same module; these four fields pointed at
    # `dict[str, Any]` anyway, so the shapes were written twice and
    # linked nowhere.
    quick_reference: "QuickReference"
    api_index: dict[str, "APIItem"]
    error_handling: "ErrorHandling"
    configuration: "Configuration"


class QuickReference(TypedDict, total=False):
    """Type definition for quick reference section."""

    primary_classes: list[str]
    key_methods: list[str]
    common_imports: list[str]
    typical_workflow: list[str]


class ErrorHandling(TypedDict, total=False):
    """Type definition for error handling section."""

    common_exceptions: list[str]
    error_codes: dict[str, str]
    troubleshooting: dict[str, str]


class Configuration(TypedDict, total=False):
    """Type definition for configuration section."""

    environment_variables: dict[str, str]
    config_files: dict[str, str]


class PatternSchema(TypedDict, total=False):
    """Type definition for usage patterns schema."""

    schema: str  # "$schema" field
    patterns: list[ExamplePattern]
    categories: list[str]
    complexity_levels: list[str]
    generated_at: str


class APIGraphNode(TypedDict, total=False):
    """Type definition for API graph node."""

    id: str
    type: str
    name: str
    file: str
    dependencies: list[str]
    dependents: list[str]


class APIGraphSchema(TypedDict, total=False):
    """Type definition for API graph schema."""

    schema: str  # "$schema" field
    nodes: list[APIGraphNode]
    edges: list[dict[str, str]]
    generated_at: str


class MigrationStep(TypedDict, total=False):
    """Type definition for migration step."""

    version: str
    description: str
    breaking_changes: list[str]
    migration_steps: list[str]
    code_examples: dict[str, str]


class MigrationSchema(TypedDict, total=False):
    """Type definition for migration guide schema."""

    schema: str  # "$schema" field
    migrations: list[MigrationStep]
    generated_at: str


# Union types for API items
# A manifest's api_index entry is one or the other.
APIItem = APIClassInfo | APIFunctionInfo
APIIndex = dict[str, APIItem]

# Aliases for commonly used types
JSONDict = dict[str, Any]
StringDict = dict[str, str]
StringList = list[str]
OptionalString = str | None

# File path types
FilePath = Path
DirectoryPath = Path

# Validation types
ErrorList = list[str]
WarningList = list[str]
SuggestionList = list[str]

# Metadata types
MetadataDict = dict[str, Any]
ConfigDict = dict[str, Any]
EnvironmentDict = dict[str, str]
