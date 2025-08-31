"""
Type definitions for MIRI-py.

This module contains TypedDict classes and other type definitions
for structured data used throughout the application.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from typing_extensions import TypedDict


class APIMethodInfo(TypedDict, total=False):
    """Type definition for API method information."""

    purpose: str
    parameters: List[Dict[str, Any]]
    returns: str


class APIClassInfo(TypedDict, total=False):
    """Type definition for API class information."""

    type: str  # Always "class"
    purpose: str
    file: str
    methods: Dict[str, APIMethodInfo]


class APIFunctionInfo(TypedDict, total=False):
    """Type definition for API function information."""

    type: str  # Always "function"
    purpose: str
    file: str
    parameters: List[Dict[str, Any]]
    returns: str


class ExamplePattern(TypedDict, total=False):
    """Type definition for example pattern information."""

    id: str
    name: str
    description: str
    examples: List["ExampleMetadata"]
    complexity: str
    category: str
    tags: List[str]
    estimated_time: Optional[str]
    prerequisites: List[str]


class CodeSection(TypedDict, total=False):
    """Type definition for code section information."""

    code: str
    language: str
    title: str
    executable: bool
    line_start: Optional[int]
    line_end: Optional[int]


class ExampleMetadata(TypedDict, total=False):
    """Type definition for example metadata."""

    title: str
    description: str
    code_sections: List[CodeSection]
    complexity: str
    tags: List[str]
    use_case: str
    source_file: str
    validation_status: str
    estimated_time: Optional[str]
    prerequisites: List[str]


class ManifestSchema(TypedDict, total=False):
    """Type definition for SDK manifest structure."""

    schema: str  # "$schema" field
    sdk_version: str
    generated_at: str
    miri_version: str
    quick_reference: Dict[str, Any]
    api_index: Dict[str, Any]
    error_handling: Dict[str, Any]
    configuration: Dict[str, Any]


class QuickReference(TypedDict, total=False):
    """Type definition for quick reference section."""

    primary_classes: List[str]
    key_methods: List[str]
    common_imports: List[str]
    typical_workflow: List[str]


class ErrorHandling(TypedDict, total=False):
    """Type definition for error handling section."""

    common_exceptions: List[str]
    error_codes: Dict[str, str]
    troubleshooting: Dict[str, str]


class Configuration(TypedDict, total=False):
    """Type definition for configuration section."""

    environment_variables: Dict[str, str]
    config_files: Dict[str, str]


class PatternSchema(TypedDict, total=False):
    """Type definition for usage patterns schema."""

    schema: str  # "$schema" field
    patterns: List[ExamplePattern]
    categories: List[str]
    complexity_levels: List[str]
    generated_at: str


class APIGraphNode(TypedDict, total=False):
    """Type definition for API graph node."""

    id: str
    type: str
    name: str
    file: str
    dependencies: List[str]
    dependents: List[str]


class APIGraphSchema(TypedDict, total=False):
    """Type definition for API graph schema."""

    schema: str  # "$schema" field
    nodes: List[APIGraphNode]
    edges: List[Dict[str, str]]
    generated_at: str


class MigrationStep(TypedDict, total=False):
    """Type definition for migration step."""

    version: str
    description: str
    breaking_changes: List[str]
    migration_steps: List[str]
    code_examples: Dict[str, str]


class MigrationSchema(TypedDict, total=False):
    """Type definition for migration guide schema."""

    schema: str  # "$schema" field
    migrations: List[MigrationStep]
    generated_at: str


# Union types for API items
APIItem = Dict[str, Any]  # Can be APIClassInfo or APIFunctionInfo
APIIndex = Dict[str, APIItem]

# Aliases for commonly used types
JSONDict = Dict[str, Any]
StringDict = Dict[str, str]
StringList = List[str]
OptionalString = Optional[str]

# File path types
FilePath = Path
DirectoryPath = Path

# Validation types
ErrorList = List[str]
WarningList = List[str]
SuggestionList = List[str]

# Metadata types
MetadataDict = Dict[str, Any]
ConfigDict = Dict[str, Any]
EnvironmentDict = Dict[str, str]
