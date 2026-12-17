"""What a generated document reports about itself.

Split out of `core/generation/documents.py` when it crossed the
~700-line cap. These are read models over documents already written:
they summarise, and they generate nothing, so they are the part of that
module with no stake in the writing.

Re-exported from `documents.py`, so any existing dotted path keeps
resolving.
"""

from __future__ import annotations

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
)

from .....constants.metadata import VERSION_UNKNOWN
from .....core.json_types import JsonObject
from ..api_index import ApiIndexEntry, parse_api_index


class ManifestSummary(BaseModel):
    """The slice of sdk-manifest.json the agent README reports.

    Read with three `.get()` calls and two `isinstance` guards against
    a document that may have been hand-edited since it was generated.
    The guards are the model's job: a key of the wrong type reads as
    absent rather than reaching the arithmetic below it.

    Attributes:
        version: The SDK version the manifest declares.
        api_index: The component index, entries keyed by name.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    version: str = Field(default=VERSION_UNKNOWN, alias="sdk_version")
    api_index: JsonObject = Field(default_factory=dict)

    @classmethod
    def of(cls, document: JsonObject | None) -> ManifestSummary:
        """The summary of one manifest document, or an empty one.

        Args:
            document: The parsed manifest, or None when absent.

        Returns:
            The summary. An unreadable document summarises as empty
            rather than raising: the README reports what is there, and
            a malformed manifest is reported by the linter, not here.
        """
        if document is None:
            return cls()
        try:
            return cls.model_validate(document)
        except ValidationError:
            return cls()

    def entries(self) -> dict[str, ApiIndexEntry]:
        """The index as typed entries.

        Returns:
            Entries keyed by component name, skipping any that do not
            fit the model.
        """
        return parse_api_index(dict(self.api_index))

    def class_count(self) -> int:
        """How many classes the index declares.

        Returns:
            The count.
        """
        return sum(1 for entry in self.entries().values() if entry.is_class)

    def function_count(self) -> int:
        """How many functions the index declares.

        Returns:
            The count.
        """
        return sum(1 for entry in self.entries().values() if entry.is_function)


class PatternsSummary(BaseModel):
    """The slice of usage-patterns.json the agent README reports.

    Attributes:
        patterns: The declared patterns, unread beyond their number.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    patterns: list[JsonValue] = Field(default_factory=list)

    @classmethod
    def of(cls, document: JsonObject | None) -> PatternsSummary:
        """The summary of one patterns document, or an empty one.

        Args:
            document: The parsed document, or None when absent.

        Returns:
            The summary.
        """
        if document is None:
            return cls()
        try:
            return cls.model_validate(document)
        except ValidationError:
            return cls()

    def count(self) -> int:
        """How many patterns the document declares.

        Returns:
            The count.
        """
        return len(self.patterns)
