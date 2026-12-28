"""The agent-metadata documents a wheel ships, each read once.

`WheelContext` stays the single reader of the archive. This object is
what it hands a check that wants a document as a model rather than as
parsed JSON: one cached property per document, built from the context's
own `document()`, so a check never re-parses a file or re-checks its
shape. The examples index is the one document read out of dist-info,
through the context's `dist_info_text()`.
"""

from __future__ import annotations

from functools import cached_property
from typing import Protocol

from miri_framework.artifact import ArtifactContext
from miri_framework.documents import (
    ShippedChangelog,
    ShippedExampleIndex,
    ShippedLifecycle,
    ShippedManifest,
    ShippedMigrationGuide,
    ShippedUsagePatterns,
)
from miri_framework.foreign import Foreign

from .constants import (
    FIELD_GENERATED_AT,
    FIELD_SDK_VERSION,
    FILE_AGENT_EXAMPLES,
    FILE_CHANGELOG,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
)


class ShippedWheel(ArtifactContext, Protocol):
    """An artifact with a dist-info directory, as a wheel has."""

    def dist_info_text(self, basename: str) -> str | None:
        """One dist-info member, as text.

        Args:
            basename: The member's name inside the dist-info directory.

        Returns:
            Its text; None when it is absent.
        """
        ...


class DocumentStamp(Foreign):
    """What any agent-metadata document says about its own making.

    Every document carries these fields, whichever one it is. They have no
    types here: a check quotes the value as written, whatever it is.
    """

    def names_another_release(self, version: str) -> bool:
        """Whether `sdk_version` is given and isn't this release.

        Args:
            version: The wheel's own version.

        Returns:
            True for any other value; False when it is absent or null.
        """
        declared = self.written(FIELD_SDK_VERSION)
        return declared is not None and str(declared) != version

    def generated_at(self) -> str | None:
        """When the document says it was generated.

        Returns:
            The value as text, for a check to parse; None when absent.
        """
        if not self.gave(FIELD_GENERATED_AT):
            return None
        return str(self.written(FIELD_GENERATED_AT))


class ShippedDocuments:
    """The documents under one wheel's `agent-metadata/`, as models.

    Each is None when the wheel ships none, or ships one that isn't a
    JSON object.
    """

    def __init__(self, artifact: ShippedWheel) -> None:
        """Bind to the artifact; nothing is read until asked.

        Args:
            artifact: The wheel, through the engine's artifact protocol.
        """
        self._artifact = artifact

    def stamp(self, basename: str) -> DocumentStamp | None:
        """The fields every document carries, read off one of them.

        Args:
            basename: The document's file name under agent-metadata/.

        Returns:
            Them; None when the document is absent, unreadable or not a
            JSON object.
        """
        document, _error = self._artifact.document(basename)
        return DocumentStamp.read(document)

    @cached_property
    def manifest(self) -> ShippedManifest | None:
        """`sdk-manifest.json`."""
        document, _error = self._artifact.document(FILE_SDK_MANIFEST)
        return ShippedManifest.read(document)

    @cached_property
    def migration_guide(self) -> ShippedMigrationGuide | None:
        """`migration-guide.json`."""
        document, _error = self._artifact.document(FILE_MIGRATION_GUIDE)
        return ShippedMigrationGuide.read(document)

    @cached_property
    def lifecycle(self) -> ShippedLifecycle | None:
        """`lifecycle.json`."""
        document, _error = self._artifact.document(FILE_LIFECYCLE)
        return ShippedLifecycle.read(document)

    @cached_property
    def changelog(self) -> ShippedChangelog | None:
        """`changelog.json`."""
        document, _error = self._artifact.document(FILE_CHANGELOG)
        return ShippedChangelog.read(document)

    @cached_property
    def usage_patterns(self) -> ShippedUsagePatterns | None:
        """`usage-patterns.json`."""
        document, _error = self._artifact.document(FILE_USAGE_PATTERNS)
        return ShippedUsagePatterns.read(document)

    @cached_property
    def example_index(self) -> ShippedExampleIndex | None:
        """`AGENT_EXAMPLES.json`, from dist-info."""
        text = self._artifact.dist_info_text(FILE_AGENT_EXAMPLES)
        return ShippedExampleIndex.parse(text) if text is not None else None
