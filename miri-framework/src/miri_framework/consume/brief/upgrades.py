"""The document an upgrade is read from, and what it says the upgrade costs.

A package ships a changelog, a migration guide or both, and the consumer
reads whichever it is served. These models read either one the way
`miri_framework.foreign` reads any document someone else wrote: a field of
the wrong type is absent, and an entry that doesn't read is left out of its
list but still counts as an entry.

`documents.changelog` models the same changelog for the checks, which judge
the symbols an entry names. The consumer relays what an entry says.
"""

from __future__ import annotations

from itertools import islice
from typing import Final

from pydantic import JsonValue, StrictStr

from ...documents.changelog import FIELD_RELEASES, ChangelogSection
from ...foreign import Foreign
from ..models import ReleaseChanges


class PublishedChange(Foreign):
    """One item of a release's section, when it is an object.

    Attributes:
        summary: Its text, where the document uses this key.
        description: The same under another key.
        title: The same under another.
    """

    summary: StrictStr = ""
    description: StrictStr = ""
    title: StrictStr = ""

    def text(self) -> str:
        """What the item says.

        Returns:
            The first of the three keys that holds text, or "".
        """
        return self.summary or self.description or self.title


#: The sections of a release, in the order a reader cares about.
CHANGE_SECTIONS: Final[tuple[ChangelogSection, ...]] = (
    ChangelogSection.ADDED,
    ChangelogSection.CHANGED,
    ChangelogSection.DEPRECATED,
    ChangelogSection.REMOVED,
    ChangelogSection.FIXED,
)
#: The ones that describe a break for a caller, against those that
#: describe an addition or a repair.
BREAKING_SECTIONS: Final[tuple[ChangelogSection, ...]] = (
    ChangelogSection.DEPRECATED,
    ChangelogSection.REMOVED,
)


class PublishedRelease(Foreign):
    """One release of a changelog.

    Attributes:
        version: The release, as the document names it.
        added: Its additions, each text or an object.
        changed: Its changes.
        deprecated: Its deprecations.
        removed: Its removals.
        fixed: Its fixes.
    """

    version: StrictStr = ""
    added: tuple[StrictStr | PublishedChange, ...] = ()
    changed: tuple[StrictStr | PublishedChange, ...] = ()
    deprecated: tuple[StrictStr | PublishedChange, ...] = ()
    removed: tuple[StrictStr | PublishedChange, ...] = ()
    fixed: tuple[StrictStr | PublishedChange, ...] = ()

    def entries(
        self, section: ChangelogSection
    ) -> tuple[StrictStr | PublishedChange, ...]:
        """The items of one section that read.

        Args:
            section: Which list.

        Returns:
            Its items.
        """
        match section:
            case ChangelogSection.ADDED:
                return self.added
            case ChangelogSection.CHANGED:
                return self.changed
            case ChangelogSection.DEPRECATED:
                return self.deprecated
            case ChangelogSection.REMOVED:
                return self.removed
            case ChangelogSection.FIXED:
                return self.fixed

    def breaking(self) -> int:
        """How many items describe a break, readable or not.

        Returns:
            The deprecations and removals the document lists.
        """
        return sum(
            len(self.entries(section)) + len(self.dropped(section))
            for section in BREAKING_SECTIONS
        )

    def changes(self, limit: int) -> list[ReleaseChanges]:
        """This release's own items, as the brief relays them.

        Args:
            limit: The most items to take.

        Returns:
            The items that say something, section by section.
        """
        said = (
            (section, entry if isinstance(entry, str) else entry.text())
            for section in CHANGE_SECTIONS
            for entry in self.entries(section)
        )
        return [
            ReleaseChanges(version=self.version, section=section.value, summary=text)
            for section, text in islice((pair for pair in said if pair[1]), limit)
        ]


class PublishedUpgrade(Foreign):
    """The document an upgrade is read from: a changelog or a migration guide.

    One model for both, because the consumer asks for whichever the
    package ships, and only the document says which it is: a changelog
    lists releases, and a guide describes ONE upgrade, with its breaks
    and deprecations at the top level.

    Attributes:
        releases: A changelog's releases, newest first as written; None
            for a document that has no such list.
        from_version: Where a guide's upgrade starts.
        to_version: Where it ends.
        breaking_changes: What a guide says it breaks.
        deprecations: What a guide says it deprecates.
    """

    releases: tuple[PublishedRelease, ...] | None = None
    from_version: StrictStr | None = None
    to_version: StrictStr | None = None
    breaking_changes: tuple[JsonValue, ...] = ()
    deprecations: tuple[JsonValue, ...] = ()

    def detail(self) -> str:
        """What this document says the upgrade costs, in one line.

        Returns:
            The summary. Never empty: an empty detail on a performed step
            reads as "nothing changed".
        """
        if self.releases is None:
            return self._guide_detail()
        count = len(self.releases) + len(self.dropped(FIELD_RELEASES))
        if not count:
            return "document read; it declares no releases"
        plural = "" if count == 1 else "s"
        breaking = sum(release.breaking() for release in self.releases)
        if not breaking:
            return f"{count} release{plural}; no deprecations or removals"
        return (
            f"{count} release{plural}; {breaking} deprecation(s) or "
            f"removal(s) to read before upgrading"
        )

    def _guide_detail(self) -> str:
        """What a migration guide says the upgrade costs.

        Reporting it as merely "read" told a caller nothing about
        whether the upgrade would break them.

        Returns:
            The versions it spans and how much it breaks.
        """
        span = ""
        if self.from_version is not None and self.to_version is not None:
            span = f"{self.from_version} to {self.to_version}: "
        counted = len(self.breaking_changes) + len(self.deprecations)
        if not counted:
            return f"{span}no breaking changes or deprecations declared"
        return f"{span}{counted} breaking change(s) or deprecation(s) to read"

    def newest(self, count: int) -> list[PublishedRelease]:
        """The releases written first.

        Args:
            count: How many of the document's entries to look at; one that
                isn't an object uses up its place.

        Returns:
            The ones among them that read.
        """
        return [
            release
            for at, release in self.indexed(FIELD_RELEASES, self.releases or ())
            if at < count
        ]
