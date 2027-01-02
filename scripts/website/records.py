"""The records the page templates draw."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass, replace

from markupsafe import Markup

from .config import NavGroup, NavSection, SiteConfig

__all__ = ["Frame", "Heading", "MenuGroup", "MenuLink", "Page", "frame", "relative"]

HOME = "index.html"


def relative(source: str, target: str) -> str:
    """The link from one page to another, so the site works from any folder.

    Args:
        source: The page the link is on, from the site's root.
        target: The page or file it leads to, from the site's root.

    Returns:
        The relative link.
    """
    return posixpath.relpath(target, posixpath.dirname(source) or ".")


@dataclass(frozen=True, slots=True)
class Heading:
    """One entry of a page's "On this page" list.

    Attributes:
        level: The heading's level, 2 or 3.
        anchor: Its id.
        text: Its words.
    """

    level: int
    anchor: str
    text: str


@dataclass(frozen=True, slots=True)
class Page:
    """What every page has, whatever draws its body.

    Attributes:
        out: Where it is written, from the site's root.
        title: Its title.
        lede: The line under the title.
        toc: Its headings.
        source: The file it is made from, from the repository's root; empty for a
            page drawn from the code.
    """

    out: str
    title: str
    lede: Markup
    toc: tuple[Heading, ...]
    source: str = ""


@dataclass(frozen=True, slots=True)
class MenuLink:
    """A link of the menu, relative to the page it is drawn on.

    Attributes:
        label: Its words.
        href: Where it leads.
        current: Whether it leads to the page being read, or to its section.
    """

    label: str
    href: str
    current: bool = False


@dataclass(frozen=True, slots=True)
class MenuGroup:
    """A labelled group of the side menu.

    Attributes:
        label: Its name.
        links: Its links.
    """

    label: str
    links: tuple[MenuLink, ...]


@dataclass(frozen=True, slots=True)
class Frame:
    """The frame around one page: the menus, and the pages before and after it.

    Attributes:
        root: The way back to the site's root, "" or "../".
        sections: The top bar's links.
        groups: The side menu.
        crumbs: The section and group the page is in.
        previous: The page before it in its section, or None.
        following: The page after it, or None.
    """

    root: str
    sections: tuple[MenuLink, ...]
    groups: tuple[MenuGroup, ...]
    crumbs: tuple[str, ...] = ()
    previous: MenuLink | None = None
    following: MenuLink | None = None


def _group(group: NavGroup, here: str, listed: str) -> MenuGroup:
    """One group of the section being read.

    Args:
        group: The group.
        here: The page being drawn.
        listed: The menu page it counts as.

    Returns:
        The group, its links relative to the page.
    """
    return MenuGroup(
        group.label,
        tuple(
            MenuLink(entry.label, relative(here, entry.out), entry.out == listed)
            for entry in group.entries
        ),
    )


def _opener(section: NavSection, here: str) -> MenuGroup:
    """A section as the front page's side menu shows it.

    A section of one group lists its pages. A longer one has a link per group, which
    opens at the group's first page.

    Args:
        section: The section.
        here: The page being drawn.

    Returns:
        The section as a group of links.
    """
    if len(section.groups) == 1:
        return replace(_group(section.groups[0], here, here), label=section.label)
    return MenuGroup(
        section.label,
        tuple(
            MenuLink(group.label, relative(here, group.entries[0].out))
            for group in section.groups
        ),
    )


def frame(config: SiteConfig, here: str, listed: str = "") -> Frame:
    """The frame around the page at `here`.

    The side menu lists the pages of the section being read; the front page is in
    no section, so there it lists every section's groups.

    Args:
        config: What the site publishes.
        here: The page being drawn, from the site's root.
        listed: The menu page it counts as, when that is another one: a page of
            one group of commands counts as the command reference.

    Returns:
        The frame, every link in it relative to `here`.
    """
    listed = listed or here
    root = "../" * here.count("/")
    current = next(
        (s for s in config.nav if any(entry.out == listed for entry in s.entries)), None
    )
    sections = tuple(
        MenuLink(s.label, relative(here, s.entries[0].out), s is current)
        for s in config.nav
    )
    if current is None:
        return Frame(root, sections, tuple(_opener(s, here) for s in config.nav))
    links = [MenuLink(e.label, relative(here, e.out)) for e in current.entries]
    at = next(i for i, entry in enumerate(current.entries) if entry.out == listed)
    group = next(g for g in current.groups if current.entries[at] in g.entries)
    return Frame(
        root=root,
        sections=sections,
        groups=tuple(_group(g, here, listed) for g in current.groups),
        crumbs=(current.label, group.label),
        previous=links[at - 1] if at else None,
        following=links[at + 1] if at + 1 < len(links) else None,
    )
