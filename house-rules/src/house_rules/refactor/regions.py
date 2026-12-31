"""The pieces of code ast-grep finds for `refactor outside`, and how they nest."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from house_rules.refactor.wire import Position, Spot
from house_rules.scan import Finding

CLASS_NAME: Final[re.Pattern[str]] = re.compile(r"class\s+(\w+)")
FUNCTION_NAME: Final[re.Pattern[str]] = re.compile(r"def\s+(\w+)")


class Pattern(StrEnum):
    """The patterns of `outside.yml`, by id."""

    CLASS = "class"
    DATACLASS = "dataclass"
    BASE = "base"
    FUNCTION = "function"
    CALCULATION = "calculation"
    ASSIGNMENT = "assignment"
    COPIED_FIELD = "copied-field"
    FIELD = "field"
    USED = "used"
    PRINTED = "printed"


@dataclass(frozen=True)
class Region:
    """A piece of code ast-grep found.

    Attributes:
        path: The file.
        start: Where it starts, as ast-grep counts: characters.
        end: The place after its last character.
        text: The code.
    """

    path: Path
    start: Position
    end: Position
    text: str

    @classmethod
    def from_finding(cls, root: Path, finding: Finding) -> Region:
        """Read a match.

        Args:
            root: The folder the scan ran in.
            finding: The match.

        Returns:
            Its region.
        """
        return cls(
            root / finding.path,
            Position(finding.line - 1, finding.column - 1),
            Position(finding.end_line - 1, finding.end_column - 1),
            finding.text,
        )

    def size(self) -> int:
        """How much code it is, to tell nested regions apart.

        Returns:
            Its length.
        """
        return len(self.text)

    def holds(self, other: Region) -> bool:
        """Whether another region lies inside this one.

        Args:
            other: The other region.

        Returns:
            True when it does, or when the two are the same.
        """
        same_file = self.path == other.path
        return same_file and self.start <= other.start and other.end <= self.end

    def holds_line(self, spot: Spot) -> bool:
        """Whether a place is on one of this region's lines.

        Args:
            spot: The place.

        Returns:
            True when it is.
        """
        on_line = self.start.line <= spot.position.line <= self.end.line
        return self.path == spot.path and on_line

    def named(self, name: re.Pattern[str]) -> str:
        """The name the region's code defines.

        Args:
            name: Finds it, in its first group.

        Returns:
            The name; nothing when there is none.
        """
        found = name.search(self.text)
        return found[1] if found else ""

    @property
    def word(self) -> str:
        """The last name of a dotted one: `Enum` in `enum.Enum`.

        Returns:
            The name, without what a subscript adds.
        """
        return self.text.partition("[")[0].rpartition(".")[2].strip()

    @property
    def target(self) -> str:
        """The variable an assignment sets.

        Returns:
            Its name, without a type written after it.
        """
        return self.text.partition("=")[0].partition(":")[0].strip()

    @property
    def receiver(self) -> str:
        """What a field is read off: `row.ceiling` in `row.ceiling.count`.

        Returns:
            The code before the last dot.
        """
        return self.text.rpartition(".")[0].strip()


class Regions:
    """What ast-grep found, by pattern and file."""

    def __init__(self, root: Path, findings: Iterable[Finding]) -> None:
        """Sort the matches.

        Args:
            root: The folder the scan ran in.
            findings: The matches.
        """
        self._found: dict[Pattern, dict[Path, list[Region]]] = {
            pattern: defaultdict(list) for pattern in Pattern
        }
        for finding in findings:
            region = Region.from_finding(root, finding)
            self._found[Pattern(finding.rule_id)][region.path].append(region)

    def all(self, pattern: Pattern) -> list[Region]:
        """Every region of one pattern.

        Args:
            pattern: The pattern.

        Returns:
            Its regions.
        """
        return [one for found in self._found[pattern].values() for one in found]

    def beside(self, pattern: Pattern, other: Region) -> Sequence[Region]:
        """The regions of a pattern in the same file as another.

        Args:
            pattern: The pattern.
            other: The other region.

        Returns:
            Its regions.
        """
        return self._found[pattern][other.path]

    def around(self, pattern: Pattern, inner: Region) -> Region | None:
        """The smallest region of a pattern that holds another.

        Args:
            pattern: The pattern.
            inner: What it must hold.

        Returns:
            The region, or None when there is none.
        """
        held = [one for one in self._found[pattern][inner.path] if one.holds(inner)]
        return min(held, key=Region.size) if held else None

    def widest(self, pattern: Pattern, inner: Region) -> Region | None:
        """The largest region of a pattern that holds another.

        Args:
            pattern: The pattern.
            inner: What it must hold.

        Returns:
            The region, or None when there is none.
        """
        held = [one for one in self._found[pattern][inner.path] if one.holds(inner)]
        return max(held, key=Region.size) if held else None

    def at(self, pattern: Pattern, spot: Spot) -> Region | None:
        """The smallest region of a pattern on whose lines a place is.

        Args:
            pattern: The pattern.
            spot: The place.

        Returns:
            The region, or None when there is none.
        """
        found = self._found[pattern][spot.path]
        held = [one for one in found if one.holds_line(spot)]
        return min(held, key=Region.size) if held else None
