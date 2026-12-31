"""The changelog page, drawn from the release records `miri changelog` prints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from markupsafe import Markup

from miri_framework.cli.distribution import Release
from miri_py.features.meta.service.releases import RELEASES

from .config import DrawnPage
from .markdown import inline
from .records import Heading, Page

TITLE: Final[str] = "Changelog"
LEDE: Final[str] = (
    "What each release added, changed, deprecated and removed, newest first. "
    "`miri changelog --since VERSION --json` prints the same records."
)
SCHEMA_CHANGE: Final[str] = "`schema_version` goes from {before} to {after}"
EXIT_CHANGE: Final[str] = "exit code {code} meant “{was}” and now means “{now}”"


@dataclass(frozen=True, slots=True)
class ChangeList:
    """One kind of change in a release.

    Attributes:
        title: The kind.
        tone: The badge's colour, one of the stylesheet's.
        items: The changes.
    """

    title: str
    tone: str
    items: tuple[Markup, ...]


@dataclass(frozen=True, slots=True)
class ReleaseView:
    """One release.

    Attributes:
        version: The release.
        anchor: Its id on the page.
        changes: Each kind of change it made; a kind it made none of is left out.
    """

    version: str
    anchor: str
    changes: tuple[ChangeList, ...]


@dataclass(frozen=True, slots=True)
class ChangelogPage:
    """The changelog.

    Attributes:
        page: Its title, lede and headings.
        releases: Every release, newest first.
    """

    page: Page
    releases: tuple[ReleaseView, ...]


def _changes(release: Release) -> tuple[ChangeList, ...]:
    """A release's changes by kind.

    Args:
        release: Its record.

    Returns:
        The kinds that hold something.
    """
    wire = [
        EXIT_CHANGE.format(code=change.code, was=change.was, now=change.now)
        for change in release.exit_code_changes
    ]
    if (schema := release.schema_version_change) is not None:
        wire.append(SCHEMA_CHANGE.format(before=schema.before, after=schema.after))
    deprecated = [surface.describe() for surface in release.deprecations()]
    kinds = (
        ("Added", "active", release.added),
        ("Changed", "gold", release.changed),
        ("Deprecated", "maintenance", deprecated),
        ("Removed", "deprecated", release.removed),
        ("Output and exit codes", "neutral", wire),
    )
    return tuple(
        ChangeList(title, tone, tuple(inline(item) for item in items))
        for title, tone, items in kinds
        if items
    )


def changelog_page(records: tuple[Release, ...] = RELEASES) -> ChangelogPage:
    """The changelog page.

    Args:
        records: Every release, oldest first.

    Returns:
        The page, newest release first.
    """
    releases = tuple(
        ReleaseView(
            version=release.version,
            anchor=f"v{release.version.replace('.', '-')}",
            changes=_changes(release),
        )
        for release in reversed(records)
    )
    toc = tuple(Heading(2, view.anchor, view.version) for view in releases)
    return ChangelogPage(
        Page(DrawnPage.CHANGELOG.out, TITLE, inline(LEDE), toc), releases
    )
