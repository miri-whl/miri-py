"""How `refactor unused` prints a scan, for a person and for a script."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from house_rules.constants import JSON_INDENT
from house_rules.refactor.mentions import Form, Mention
from house_rules.refactor.names import Excuse, Kind
from house_rules.refactor.unused import Listed, Scan, Standing

#: How many places a name's entry holds in the JSON. A plain English word can be
#: written thousands of times.
PLACES_KEPT: Final[int] = 20
_INDENT: Final[str] = "  "
_HEADINGS: Final[Mapping[Standing, str]] = {
    Standing.UNUSED: "Nothing else writes the name",
    Standing.SAME_NAME: "Other code has the same name, and nothing uses this one",
    Standing.FOLLOWS: "Used only by the names above",
    Standing.TESTS: "Used only by tests",
    Standing.EXPORTED: "Exported or imported, and never used here",
    Standing.PASSING: "Named only in prose, comments or excluded files",
    Standing.TEXT: "Named as text, or in code Pyrefly can't follow: read each place",
}
_EXCUSES: Final[Mapping[Excuse, str]] = {
    Excuse.DUNDER: "dunder names",
    Excuse.DECORATED: "decorated names, which a framework may call",
    Excuse.VISITOR: "visitor methods",
    Excuse.TEST: "tests and pytest hooks",
    Excuse.PROTOCOL: "members a protocol asks for",
    Excuse.OVERRIDE: "overrides",
    Excuse.LIBRARY: "methods a base class's library also names",
    Excuse.UNKNOWN_BASE: "methods of a class with a base Pyrefly can't find",
}
_ADVICE: Final[str] = (
    "Nothing was deleted. Read a name's code before you delete it. Code outside this "
    "repo\ncan use a public name, and code that builds a name while it runs leaves no "
    "trace here."
)


@dataclass(frozen=True)
class PlaceEntry:
    """One place that writes a name.

    Attributes:
        file: The file, from the repo's root.
        line: The line, from 1.
        form: How the name is written there.
    """

    file: str
    line: int
    form: str

    @classmethod
    def from_mention(cls, root: Path, mention: Mention) -> PlaceEntry:
        """Describe a place.

        Args:
            root: The repo's root.
            mention: The place.

        Returns:
            Its entry.
        """
        file = _inside(root, mention.spot.path)
        return cls(file, mention.spot.line, Form(mention.form).name.lower())


@dataclass(frozen=True)
class NameEntry:
    """One name the scan lists.

    Attributes:
        standing: What the scan concludes.
        private: Whether an underscore marks it as private.
        kind: What it stands for.
        name: The name, or `Class/method`.
        file: The file that defines it, from the repo's root.
        line: The line, from 1.
        mentions: How many places led to the conclusion.
        places: The first of them, the likeliest use first.
    """

    standing: Standing
    private: bool
    kind: Kind
    name: str
    file: str
    line: int
    mentions: int
    places: tuple[PlaceEntry, ...]

    @classmethod
    def from_listed(cls, root: Path, one: Listed) -> NameEntry:
        """Describe a name.

        Args:
            root: The repo's root.
            one: The name.

        Returns:
            Its entry.
        """
        return cls(
            standing=one.standing,
            private=one.definition.is_private,
            kind=one.definition.kind,
            name=one.definition.name,
            file=_inside(root, one.definition.path),
            line=one.definition.line,
            mentions=len(one.mentions),
            places=tuple(
                PlaceEntry.from_mention(root, mention)
                for mention in one.mentions[:PLACES_KEPT]
            ),
        )

    @property
    def text(self) -> str:
        """The name's line in the text.

        Returns:
            Where it is, what it is, and the first place that names it.
        """
        line = f"{self.file}:{self.line}: {self.kind} {self.name}"
        if not self.places:
            return line
        first = self.places[0]
        noun = "place" if self.mentions == 1 else "places, first"
        return f"{line} ({self.mentions} {noun} {first.file}:{first.line})"


@dataclass(frozen=True)
class ScanEntry:
    """What the scan found, as its JSON holds it.

    Attributes:
        defined: How many names the files define.
        asked: How many Pyrefly was asked about.
        excused: How many were left out, by reason.
        unread: Files that don't parse as Python.
        names: The names, by standing.
    """

    defined: int
    asked: int
    excused: dict[str, int]
    unread: tuple[str, ...]
    names: tuple[NameEntry, ...]

    @classmethod
    def from_scan(cls, root: Path, scan: Scan) -> ScanEntry:
        """Describe a scan.

        Args:
            root: The repo's root.
            scan: The scan.

        Returns:
            Its entry.
        """
        return cls(
            defined=scan.defined,
            asked=scan.asked,
            excused={
                str(one): scan.excused[one] for one in Excuse if one in scan.excused
            },
            unread=tuple(_inside(root, path) for path in scan.unread),
            names=tuple(NameEntry.from_listed(root, one) for one in scan.listed),
        )


def unused_json(root: Path, scan: Scan) -> str:
    """Print a scan for a script.

    Args:
        root: The repo's root.
        scan: The scan.

    Returns:
        The JSON document.
    """
    return json.dumps(asdict(ScanEntry.from_scan(root, scan)), indent=JSON_INDENT)


def unused_lines(root: Path, scan: Scan) -> Iterator[str]:
    """Print a scan for a person.

    Args:
        root: The repo's root.
        scan: The scan.

    Yields:
        The lines.
    """
    entry = ScanEntry.from_scan(root, scan)
    yield f"{entry.defined} names defined, {len(entry.names)} worth a look"
    for standing, heading in _HEADINGS.items():
        names = [one for one in entry.names if one.standing is standing]
        if not names:
            continue
        yield ""
        yield f"{heading} ({len(names)}):"
        yield from _by_privacy(names)
    if scan.excused:
        yield ""
        yield "Not judged:"
        for excuse, text in _EXCUSES.items():
            if excuse in scan.excused:
                yield f"{_INDENT}{scan.excused[excuse]} {text}"
    if entry.unread:
        yield ""
        yield "Not read, because Python can't parse them:"
        yield from (f"{_INDENT}{file}" for file in entry.unread)
    if entry.names:
        yield ""
        yield _ADVICE


def _by_privacy(names: Iterable[NameEntry]) -> Iterator[str]:
    """One heading's names, the private ones first.

    A name written in fewer places takes less reading, so it comes first.

    Args:
        names: The names.

    Yields:
        A line for each group, and one for each name.
    """
    ordered = sorted(names, key=lambda one: (one.mentions, one.file, one.line))
    for is_private in (True, False):
        group = [one for one in ordered if one.private is is_private]
        if not group:
            continue
        yield f"{_INDENT}{'private' if is_private else 'public'} ({len(group)})"
        yield from (f"{_INDENT * 2}{one.text}" for one in group)


def _inside(root: Path, path: Path) -> str:
    """A path from the repo's root.

    Args:
        root: The root.
        path: The path.

    Returns:
        The relative path when it lies inside, and the whole path otherwise.
    """
    inside = path.is_relative_to(root)
    return (path.relative_to(root) if inside else path).as_posix()
