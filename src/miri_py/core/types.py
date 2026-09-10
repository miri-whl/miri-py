"""
Type definitions for MIRI-py.

This module contains TypedDict classes and other type definitions
for structured data used throughout the application.

The example types are models rather than `TypedDict(total=False)`. A
total=False TypedDict types a dict without constraining it: every key is
optional, so a read type-checks and raises `KeyError`, and a producer
that omits a key is indistinguishable from one that sets it empty.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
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


class CodeSection(BaseModel):
    """One runnable block inside an example.

    Attributes:
        code: The block itself.
        language: What it is written in.
        title: What the block is called.
        executable: Whether it is meant to be run.
        line_start: Where it begins in its source, when known.
        line_end: Where it ends, when known.
    """

    model_config = ConfigDict(frozen=True)

    code: str = ""
    language: str = ""
    title: str = ""
    executable: bool = False
    line_start: int | None = None
    line_end: int | None = None


class ExampleMetadata(BaseModel):
    """One example, as the extractors produce it.

    A `TypedDict(total=False)`, which is a dict with an annotation: every
    key optional, so `example["use_case"]` type-checked and raised
    `KeyError` at runtime for any producer that had not set it, and
    `example["validation_status"] = ...` rebound a key rather than
    building a new record. Two of the three producers set nine of the
    ten keys and the third set six.

    Attributes:
        title: What the example is called.
        description: What it shows.
        code_sections: Its runnable blocks.
        complexity: How hard it is, as the assessor labelled it.
        tags: Free-form labels.
        use_case: What it is an example of.
        source_file: Where it came from.
        validation_status: Whether its code parses — "pending" until
            syntax checking runs.
        estimated_time: How long it takes to read, when estimated.
        prerequisites: What a reader needs first.
    """

    model_config = ConfigDict(frozen=True)

    title: str = ""
    description: str = ""
    code_sections: list[CodeSection] = Field(default_factory=list)
    complexity: str = ""
    tags: list[str] = Field(default_factory=list)
    use_case: str = ""
    source_file: str = ""
    validation_status: str = ""
    estimated_time: str | None = None
    prerequisites: list[str] = Field(default_factory=list)

    def validated(self, status: str) -> ExampleMetadata:
        """This example with its syntax verdict recorded.

        Args:
            status: The verdict.

        Returns:
            A new record; this one is unchanged.
        """
        return self.model_copy(update={"validation_status": status})

    def as_pattern_record(self) -> dict[str, Any]:
        """This example as the patterns builder receives it.

        `extract_from_directory` returns a mixed list — pattern records
        for source files, example metadata for documentation — and the
        builder validates whatever it gets into its own slice.
        Unifying those two shapes changes what lands in
        `usage-patterns.json`, which is a decision rather than a
        cleanup, so this reproduces the dict the model replaced:
        `exclude_unset` emits exactly the keys each producer set, and
        no more.

        Returns:
            The record.
        """
        return self.model_dump(mode="json", exclude_unset=True)


class ExamplePattern(BaseModel):
    """A group of examples that share a use case and a complexity.

    Attributes:
        id: The pattern's identifier.
        name: What the group is called.
        description: What it covers.
        examples: The examples in it.
        complexity: The complexity they share.
        category: The use case they share.
        tags: Every tag any member carries.
        estimated_time: How long the group takes to read.
        prerequisites: What a reader needs first.
    """

    model_config = ConfigDict(frozen=True)

    id: str = ""
    name: str = ""
    description: str = ""
    examples: list[ExampleMetadata] = Field(default_factory=list)
    complexity: str = ""
    category: str = ""
    tags: list[str] = Field(default_factory=list)
    estimated_time: str | None = None
    prerequisites: list[str] = Field(default_factory=list)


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
    quick_reference: QuickReference
    api_index: dict[str, APIItem]
    error_handling: ErrorHandling
    configuration: Configuration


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

# Metadata types.
#
# `ConfigDict = dict[str, Any]` stood here, one name away from
# pydantic's `ConfigDict`, which this codebase uses in some forty model
# definitions — including two in this module now. Nothing imported the
# alias; anything that had would have got a plain dict where it meant a
# model config, or shadowed the real one on a star import.
MetadataDict = dict[str, Any]
ConfigMapping = dict[str, Any]
EnvironmentDict = dict[str, str]
