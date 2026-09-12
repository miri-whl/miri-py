"""Typed models for the generated API index.

The API index is produced by the metadata generator from AST analysis and
consumed by the manifest builder, the agent README, and the quick
reference. These models are the internal contract between those
components; raw dicts appear only at the JSON boundary.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ..parsers.analysis.nodes import AnalyzedParameter


class ApiComponentType(StrEnum):
    """The sdk-manifest schema's closed set of API component types."""

    CLASS = "class"
    FUNCTION = "function"
    MODULE = "module"
    CONSTANT = "constant"


class ComplexityLevel(StrEnum):
    """The closed set of complexity labels used across metadata documents."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


# `ApiParameter` and the parser's `AnalyzedParameter` declared the same
# five fields with the same defaults — one model written twice, on either
# side of the boundary, free to drift apart. It is the parser's shape, so
# it is named there and used here.
ApiParameter = AnalyzedParameter


class ApiMethodEntry(BaseModel):
    """One public method of a class in the API index."""

    model_config = ConfigDict(frozen=True)

    purpose: str = Field(default="")
    parameters: list[ApiParameter] = Field(default_factory=list)
    returns: str = Field(default="Any")


class ApiIndexEntry(BaseModel):
    """One public component (class or function) in the API index.

    Class entries carry `methods`; function entries carry `parameters`
    and `returns`. `complexity` appears when analysis was requested.
    """

    model_config = ConfigDict(frozen=True)

    type: ApiComponentType = Field(default=ApiComponentType.FUNCTION)
    purpose: str = Field(default="")
    file: str = Field(default="")
    methods: dict[str, ApiMethodEntry] = Field(default_factory=dict)
    parameters: list[ApiParameter] = Field(default_factory=list)
    returns: str | None = Field(default=None)
    complexity: ComplexityLevel | None = Field(default=None)

    @property
    def is_class(self) -> bool:
        """Whether this entry describes a class.

        Returns:
            True for class components.
        """
        return self.type is ApiComponentType.CLASS

    @property
    def is_function(self) -> bool:
        """Whether this entry describes a function.

        Returns:
            True for function components.
        """
        return self.type is ApiComponentType.FUNCTION


def parse_api_index(
    raw: Mapping[str, ApiIndexEntry | JsonValue],
) -> dict[str, ApiIndexEntry]:
    """Normalise an api_index mapping into typed entries.

    Takes either — which is what it has always done, and what
    `dict[str, Any]` hid. `ManifestBuilder.build_manifest` hands over
    entries it has already typed; a document read off disk hands over
    raw JSON. Narrowing this to `JsonValue` alone made the
    already-typed branch provably unreachable, which is how the second
    caller surfaced.

    Args:
        raw: The api_index, as typed entries, as raw JSON, or mixed.

    Returns:
        The entries keyed by component name; entries that do not fit the
        model are skipped rather than crashing on foreign documents.
    """
    entries: dict[str, ApiIndexEntry] = {}
    for name, value in raw.items():
        if isinstance(value, ApiIndexEntry):
            entries[name] = value
            continue
        if not isinstance(value, dict):
            continue
        try:
            entries[name] = ApiIndexEntry.model_validate(value)
        except ValueError:
            continue
    return entries
