"""`changelog.json` as a wheel ships it, read field by field.

The release-history checks (MIRI-PY-041 to 044) read this document: the
versions it lists, and the symbols the newest release's entries name. A
release or entry that isn't an object is left out by index, and the
newest release is the one written first: when that one doesn't read,
there is no newest release to judge.

This is the agent-metadata changelog. A CLI's `changelog --json` answer
is another document, read by `cli_checks.changelog`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import StrictStr

from ..foreign import Foreign
from ..json_types import JsonValue

#: The releases, by their name in the document.
FIELD_RELEASES: Final[str] = "releases"
#: A release's version, by its name in the document.
FIELD_VERSION: Final[str] = "version"
#: An entry's names, by their name in the document.
FIELD_SYMBOLS: Final[str] = "symbols"
#: An entry's one name, as some documents write it.
FIELD_SYMBOL: Final[str] = "symbol"
#: Where the newest release is written.
NEWEST_AT: Final[int] = 0


class ChangelogSection(StrEnum):
    """The entry lists a release carries."""

    ADDED = "added"
    CHANGED = "changed"
    FIXED = "fixed"
    REMOVED = "removed"
    DEPRECATED = "deprecated"


#: Sections whose symbols must resolve in the current release's api_index.
CURRENT_SIDE: Final[tuple[ChangelogSection, ...]] = (
    ChangelogSection.ADDED,
    ChangelogSection.CHANGED,
    ChangelogSection.FIXED,
)
#: Sections whose symbols must resolve in the previous release's.
PREVIOUS_SIDE: Final[tuple[ChangelogSection, ...]] = (
    ChangelogSection.REMOVED,
    ChangelogSection.DEPRECATED,
)


class ShippedChangelogEntry(Foreign):
    """One entry of a release's section.

    Attributes:
        symbols: The dotted public names it concerns.
        symbol: One name, as some documents write it; the schema has only
            `symbols`, and both are read.
    """

    symbols: tuple[StrictStr, ...] = ()
    symbol: StrictStr | None = None

    def names(self) -> list[str]:
        """Every name the entry gives.

        Returns:
            `symbols`, then `symbol` when it is not empty.
        """
        return [*self.symbols, *([self.symbol] if self.symbol else [])]

    def not_names(self) -> list[JsonValue]:
        """What the entry gives where a name belongs, and isn't one.

        Returns:
            Each item of `symbols` that isn't a string, then `symbols` or
            `symbol` whole when it isn't the right type at all, as written.
        """
        items = [item.value for item in self.dropped(FIELD_SYMBOLS)]
        whole = [
            self.written(field)
            for field in (FIELD_SYMBOLS, FIELD_SYMBOL)
            if self.misread(field)
        ]
        return items + whole


class ShippedChangelogRelease(Foreign):
    """One release.

    Attributes:
        version: Its version, as written.
        added: Its additions.
        changed: Its changes.
        fixed: Its fixes.
        removed: Its removals.
        deprecated: Its deprecations.
    """

    version: StrictStr | None = None
    added: tuple[ShippedChangelogEntry, ...] = ()
    changed: tuple[ShippedChangelogEntry, ...] = ()
    fixed: tuple[ShippedChangelogEntry, ...] = ()
    removed: tuple[ShippedChangelogEntry, ...] = ()
    deprecated: tuple[ShippedChangelogEntry, ...] = ()

    def entries(self, section: ChangelogSection) -> tuple[ShippedChangelogEntry, ...]:
        """The entries of one section that read.

        Args:
            section: Which list.

        Returns:
            Its entries.
        """
        match section:
            case ChangelogSection.ADDED:
                return self.added
            case ChangelogSection.CHANGED:
                return self.changed
            case ChangelogSection.FIXED:
                return self.fixed
            case ChangelogSection.REMOVED:
                return self.removed
            case ChangelogSection.DEPRECATED:
                return self.deprecated

    def names(self, section: ChangelogSection) -> list[str]:
        """Every symbol one section names.

        Args:
            section: Which list.

        Returns:
            The names, entry by entry.
        """
        return [name for entry in self.entries(section) for name in entry.names()]

    def not_names(self, section: ChangelogSection) -> list[JsonValue]:
        """What one section gives where a name belongs, and isn't one.

        Args:
            section: Which list.

        Returns:
            The values as written, entry by entry.
        """
        return [value for entry in self.entries(section) for value in entry.not_names()]

    def misread_version(self) -> JsonValue:
        """The version as written, when it was given and isn't a string.

        Returns:
            The value; None when the version read or is absent.
        """
        return self.written(FIELD_VERSION) if self.misread(FIELD_VERSION) else None

    def all_names(self) -> set[str]:
        """Every symbol any section names.

        Returns:
            The names.
        """
        return {name for section in ChangelogSection for name in self.names(section)}


class ShippedChangelog(Foreign):
    """A `changelog.json`, as read out of a wheel.

    Attributes:
        releases: The releases that read, newest first as written.
    """

    releases: tuple[ShippedChangelogRelease, ...] = ()

    def newest(self) -> ShippedChangelogRelease | None:
        """The release written first.

        Returns:
            It; None when there are no releases or the first doesn't read.
        """
        for at, release in self.indexed(FIELD_RELEASES, self.releases):
            return release if at == NEWEST_AT else None
        return None
