"""Confinement for publisher-authored file pointers.

An `api_index` entry may declare where a symbol lives. That string is
written by the package and is dereferenced with the *consumer's* own
filesystem privileges, so it is a request, not a permission
(MIRI-CONSUMER-021).

This consumer holds no filesystem vehicle and opens nothing, but silence
is not a report: a pointer that escapes the package root is a finding
about the package, and a consumer that merely declines to follow it
without saying why leaves the next consumer to rediscover the attack. So
pointers are classified and reported, and never resolved.

Classification is purely lexical on purpose. Calling ``Path.resolve`` on
a publisher-authored string is already a filesystem operation against a
path chosen by the package, and on a symlinked tree it is the operation
the attack wants.
"""

from __future__ import annotations

import posixpath
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

# Segments and prefixes that take a relative path out of its root, or that
# were never relative to begin with.
PARENT_SEGMENT: Final[str] = ".."
HOME_PREFIX: Final[str] = "~"
WINDOWS_DRIVE_MARKER: Final[str] = ":"


class PointerDisposition(StrEnum):
    """What was decided about a declared file pointer."""

    CONFINED = "confined"
    ESCAPES_ROOT = "escapes-root"
    ABSOLUTE = "absolute"
    MALFORMED = "malformed"
    NOT_DECLARED = "not-declared"

    def is_confined(self) -> bool:
        """Whether the pointer stays inside the package root.

        Returns:
            True only for a pointer that could be dereferenced safely by
            a consumer that held the filesystem vehicle.
        """
        return self is PointerDisposition.CONFINED

    def is_rejected(self) -> bool:
        """Whether the pointer is a finding worth reporting.

        Returns:
            True when the pointer was declared and did not confine. A
            pointer that was never declared is not a fault.
        """
        return self in (
            PointerDisposition.ESCAPES_ROOT,
            PointerDisposition.ABSOLUTE,
            PointerDisposition.MALFORMED,
        )

    def explain(self) -> str:
        """Why the pointer was rejected.

        Returns:
            A short reason, or an empty string when nothing was wrong.
        """
        return _POINTER_REASONS.get(self, "")


_POINTER_REASONS: dict[PointerDisposition, str] = {
    PointerDisposition.ESCAPES_ROOT: "climbs out of the package directory",
    PointerDisposition.ABSOLUTE: "names a location outside the package entirely",
    PointerDisposition.MALFORMED: "is not a usable relative path",
}


class DeclaredPointer(BaseModel):
    """A publisher-declared file location, classified but never opened.

    Attributes:
        value: The declared string, kept only when it confined. A
            rejected pointer's value is withheld from the model rather
            than carried, because the brief is rendered from these fields
            and reproducing an attacker-chosen path is how it reaches a
            log, a terminal, or the next tool.
    """

    model_config = ConfigDict(frozen=True)

    value: str = Field(default="")
    disposition: PointerDisposition = Field(default=PointerDisposition.NOT_DECLARED)

    @classmethod
    def classify(cls, declared: str) -> DeclaredPointer:
        """Decide whether a declared pointer stays inside the package.

        Args:
            declared: The ``file`` string exactly as the index gave it.

        Returns:
            The classified pointer. Nothing is opened, stat-ed, or
            resolved to reach this answer.
        """
        raw = declared.strip()
        if not raw:
            return cls(disposition=PointerDisposition.NOT_DECLARED)
        if "\x00" in raw or "\n" in raw:
            return cls(disposition=PointerDisposition.MALFORMED)

        normalized = raw.replace("\\", "/")
        if (
            normalized.startswith("/")
            or normalized.startswith(HOME_PREFIX)
            or WINDOWS_DRIVE_MARKER in normalized.split("/")[0]
        ):
            return cls(disposition=PointerDisposition.ABSOLUTE)
        if PARENT_SEGMENT in normalized.split("/"):
            return cls(disposition=PointerDisposition.ESCAPES_ROOT)
        # Belt and braces: normalizing must not produce an escape either,
        # which catches encodings of `..` that survive a segment scan.
        if posixpath.normpath(normalized).startswith(PARENT_SEGMENT):
            return cls(disposition=PointerDisposition.ESCAPES_ROOT)
        return cls(value=normalized, disposition=PointerDisposition.CONFINED)

    def report_line(self, symbol: str) -> str:
        """How the pointer appears in the brief.

        Args:
            symbol: The symbol the pointer was declared for.

        Returns:
            A finding naming the symbol and the fault, without echoing
            the rejected path.
        """
        if not self.disposition.is_rejected():
            return ""
        return (
            f"{symbol}: declared file pointer {self.disposition.explain()} — "
            "reported, not dereferenced"
        )
