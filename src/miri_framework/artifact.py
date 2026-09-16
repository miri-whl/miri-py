"""The artifact interface: how the engine sees the thing being scored.

A wheel, a Go module zip and a crate tarball are all "an archive with
members, documents and a manifest". The engine and its operators reach
an artifact only through this protocol; each family's context class
implements it (miri_py's WheelContext is the first). The protocol
starts with exactly what the engine consumes today and grows with the
operators — a method nothing calls is a promise nobody keeps.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .json_types import JsonObject


@runtime_checkable
class ArtifactContext(Protocol):
    """What the engine may ask of an artifact under analysis."""

    def document(self, basename: str) -> tuple[JsonObject | None, str | None]:
        """One machine-readable metadata document, parsed.

        Args:
            basename: The document's file name within the artifact's
                metadata area.

        Returns:
            ``(document, None)`` when present and parseable,
            ``(None, None)`` when absent, and ``(None, reason)`` when
            present but unreadable — three states, kept distinct
            because absent-optional passes while unreadable never does.
        """
        ...


class NoArtifact:
    """The context for behavioural families, which examine no archive.

    A cli rule invokes the configured subject; there is no wheel to
    open. Every document is absent, honestly.
    """

    def document(self, basename: str) -> tuple[JsonObject | None, str | None]:
        """No documents here.

        Args:
            basename: Ignored.

        Returns:
            The absent pair.
        """
        return (None, None)
