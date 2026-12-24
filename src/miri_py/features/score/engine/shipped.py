"""The agent-metadata documents a wheel ships, each read once.

`WheelContext` stays the single reader of the archive. This object is
what it hands a check that wants a document as a model rather than as
parsed JSON: one cached property per document, built from the context's
own `document()`, so a check never re-parses a file or re-checks its
shape.
"""

from __future__ import annotations

from functools import cached_property

from miri_framework.artifact import ArtifactContext
from miri_framework.documents import (
    ShippedChangelog,
    ShippedLifecycle,
    ShippedManifest,
    ShippedMigrationGuide,
)

from .constants import (
    FILE_CHANGELOG,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
)


class ShippedDocuments:
    """The documents under one wheel's `agent-metadata/`, as models.

    Each is None when the wheel ships none, or ships one that isn't a
    JSON object.
    """

    def __init__(self, artifact: ArtifactContext) -> None:
        """Bind to the artifact; nothing is read until asked.

        Args:
            artifact: The wheel, through the engine's artifact protocol.
        """
        self._artifact = artifact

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
