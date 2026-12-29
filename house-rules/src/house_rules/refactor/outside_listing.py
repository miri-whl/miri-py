"""How `refactor outside` prints what it found, for a person and for a script."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from itertools import islice
from pathlib import Path
from typing import Final

from house_rules.constants import JSON_INDENT
from house_rules.refactor.outside import Outside
from house_rules.refactor.spill import Grade, Spill, Use

_INDENT: Final[str] = "  "
#: How many places one class's entry shows as text. The JSON holds them all.
_SHOWN: Final[int] = 6
_HEADINGS: Final[Mapping[Grade, str]] = {
    Grade.FIX: "Logic written in several places, or taking several fields",
    Grade.LOOK: "One calculation outside",
}


@dataclass(frozen=True)
class UseEntry:
    """One place outside a class.

    Attributes:
        field: The field.
        calculation: What is worked out from it.
        function: The function it is in.
        file: The file, from the repo's root.
        line: The line, from 1.
    """

    field: str
    calculation: str
    function: str
    file: str
    line: int

    @classmethod
    def from_use(cls, root: Path, use: Use) -> UseEntry:
        """Describe a place.

        Args:
            root: The repo's root.
            use: The place.

        Returns:
            Its entry.
        """
        file = use.path.relative_to(root).as_posix()
        return cls(use.field, use.calculation, use.function, file, use.line)

    @property
    def text(self) -> str:
        """The place's line in the text.

        Returns:
            Where it is and what it works out.
        """
        return f"{self.file}:{self.line}: {self.function}: {self.calculation}"


@dataclass(frozen=True)
class SpillEntry:
    """One class with logic outside.

    Attributes:
        grade: How strongly the logic looks misplaced.
        name: The class.
        kind: What makes it a data class.
        has_methods: Whether it has a method of its own.
        file: The file, from the repo's root.
        line: The line, from 1.
        repeated: How many functions write each repeated calculation.
        uses: The places.
    """

    grade: Grade | None
    name: str
    kind: str
    has_methods: bool
    file: str
    line: int
    repeated: dict[str, int]
    uses: tuple[UseEntry, ...]

    @classmethod
    def from_spill(cls, root: Path, spill: Spill) -> SpillEntry:
        """Describe a class.

        Args:
            root: The repo's root.
            spill: The class and its places.

        Returns:
            Its entry.
        """
        owner = spill.owner
        return cls(
            grade=spill.grade,
            name=owner.name,
            kind=owner.kind,
            has_methods=owner.has_methods,
            file=owner.region.path.relative_to(root).as_posix(),
            line=owner.region.start.line_number,
            repeated=dict(spill.repeated),
            uses=tuple(UseEntry.from_use(root, use) for use in spill.uses),
        )

    def lines(self) -> Iterator[str]:
        """The class in the text.

        Yields:
            Its own line, then its places.
        """
        methods = "" if self.has_methods else ", no methods"
        yield f"{self.file}:{self.line}: {self.kind} {self.name}{methods}"
        for calculation, count in self.repeated.items():
            yield f"{_INDENT}{calculation}  in {count} functions"
        for use in self.uses[:_SHOWN]:
            yield f"{_INDENT * 2}{use.text}"
        if len(self.uses) > _SHOWN:
            yield f"{_INDENT * 2}and {len(self.uses) - _SHOWN} more"


@dataclass(frozen=True)
class OutsideEntry:
    """What the scan found, as its JSON holds it.

    Attributes:
        judged: How many data classes there are, by kind.
        bare: How many of them have no method.
        asked: How many fields Pyrefly was asked about.
        unanswered: How many of those it knew nothing of.
        classes: The classes with logic outside, the worst first.
    """

    judged: dict[str, int]
    bare: int
    asked: int
    unanswered: int
    classes: tuple[SpillEntry, ...]

    @classmethod
    def from_scan(cls, root: Path, found: Outside) -> OutsideEntry:
        """Describe a scan.

        Args:
            root: The repo's root.
            found: The scan.

        Returns:
            Its entry.
        """
        return cls(
            judged={str(kind): count for kind, count in found.judged.items()},
            bare=found.bare,
            asked=found.asked,
            unanswered=found.unanswered,
            classes=tuple(SpillEntry.from_spill(root, one) for one in found.spills),
        )


def outside_json(root: Path, found: Outside) -> str:
    """Print a scan for a script.

    Args:
        root: The repo's root.
        found: The scan.

    Returns:
        The JSON document.
    """
    return json.dumps(asdict(OutsideEntry.from_scan(root, found)), indent=JSON_INDENT)


def outside_lines(root: Path, found: Outside, top: int) -> Iterator[str]:
    """Print a scan for a person.

    Args:
        root: The repo's root.
        found: The scan.
        top: How many classes to show for each grade.

    Yields:
        The lines.
    """
    total = sum(found.judged.values())
    yield f"{total} data classes, {found.bare} without a method"
    for grade, heading in _HEADINGS.items():
        spills = found.graded(grade)
        yield ""
        bare = sum(not one.owner.has_methods for one in spills)
        yield f"{grade}  {heading} ({len(spills)}, {bare} without a method):"
        for spill in islice(spills, top):
            yield from SpillEntry.from_spill(root, spill).lines()
        if len(spills) > top:
            yield f"and {len(spills) - top} more; --top shows them"
