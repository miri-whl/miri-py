"""Where a data class's own logic is written outside it.

A dataclass, a model or an enum that other code measures, compares and branches
on has its logic somewhere else, and each place writes it again. Three tools
share the work: ast-grep lists the fields code works something out with, Pyrefly
says which class owns each one, and this module drops the places inside that
class and groups the rest. `spill.py` grades them.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.config import Settings
from house_rules.refactor.regions import (
    CLASS_NAME,
    FUNCTION_NAME,
    Pattern,
    Region,
    Regions,
)
from house_rules.refactor.server import Pyrefly, running
from house_rules.refactor.source import lines, read, utf16_units
from house_rules.refactor.spill import (
    ANY_OWNER,
    NONE_TEST,
    DataClass,
    Grade,
    Holder,
    Spill,
    Use,
)
from house_rules.refactor.wire import (
    AtPosition,
    Document,
    Landmark,
    Method,
    Position,
    Spot,
)
from house_rules.scan import Area, run_patterns

_PATTERNS: Final[Path] = Path(__file__).with_suffix(".yml")
_SPACES: Final[re.Pattern[str]] = re.compile(r"\s+")
_MODULE_LEVEL: Final[str] = "(module)"
_SELF: Final[str] = "self."


@dataclass(frozen=True)
class Outside:
    """What the scan found.

    Attributes:
        spills: The classes with logic outside, the worst first.
        judged: Every data class, by kind.
        bare: How many of them have no method.
        asked: How many fields Pyrefly was asked about.
        unanswered: How many of those it knew nothing of.
    """

    spills: tuple[Spill, ...]
    judged: Mapping[Holder, int]
    bare: int
    asked: int
    unanswered: int

    def graded(self, grade: Grade) -> tuple[Spill, ...]:
        """The classes with one grade.

        Args:
            grade: The grade.

        Returns:
            The classes.
        """
        return tuple(one for one in self.spills if one.grade is grade)


class _Owners:
    """Asks Pyrefly what defines a name."""

    def __init__(self, server: Pyrefly) -> None:
        """Take the server.

        Args:
            server: Pyrefly, running on the repo.
        """
        self._server = server
        self._rows: dict[Path, list[str]] = {}

    async def of(self, names: Sequence[Region]) -> list[frozenset[Spot]]:
        """Where each name's last word is defined.

        Args:
            names: The names, dotted or not.

        Returns:
            The places that define each, in the same order.
        """
        for path in dict.fromkeys(one.path for one in names):
            await self._server.show(path)
        answers = await self._server.ask_all(
            Method.DEFINITION,
            [AtPosition(Document(one.path.as_uri()), self._word(one)) for one in names],
        )
        return [Spot.read_all(answer) for answer in answers]

    def _word(self, name: Region) -> Position:
        """Where a dotted name's last word starts, as Pyrefly counts.

        Args:
            name: The name.

        Returns:
            The place.
        """
        if name.path not in self._rows:
            self._rows[name.path] = lines(read(name.path))
        dotted = name.text.partition("[")[0]
        before = dotted[: len(dotted) - len(name.word)]
        line = name.start.line + before.count("\n")
        breaks = before.rfind("\n")
        column = len(before) - breaks - 1
        if breaks < 0:
            column += name.start.character
        return Position(line, utf16_units(self._rows[name.path][line][:column]))


async def _data_classes(regions: Regions, owners: _Owners) -> dict[Region, DataClass]:
    """Find the classes that hold data, those built on another one included.

    Args:
        regions: What ast-grep found.
        owners: Says which class a base is.

    Returns:
        Each data class, by its region.
    """
    kinds = {
        found: Holder.DATACLASS
        for one in regions.all(Pattern.DATACLASS)
        if (found := regions.around(Pattern.CLASS, one)) is not None
    }
    bases = regions.all(Pattern.BASE)
    children: dict[Region, list[Region]] = defaultdict(list)
    for base, spots in zip(bases, await owners.of(bases), strict=True):
        child = regions.around(Pattern.CLASS, base)
        if child is None:
            continue
        library = Holder.of_library(base.word)
        if library is not None:
            kinds.setdefault(child, library)
        for spot in spots:
            parent = regions.at(Pattern.CLASS, spot)
            if parent is not None:
                children[parent].append(child)
    waiting = list(kinds)
    while waiting:
        parent = waiting.pop()
        for child in children[parent]:
            if child not in kinds:
                kinds[child] = kinds[parent]
                waiting.append(child)
    with_methods = {
        regions.around(Pattern.CLASS, one) for one in regions.all(Pattern.FUNCTION)
    }
    return {
        region: DataClass(region, kind, region in with_methods)
        for region, kind in kinds.items()
    }


def _owner(regions: Regions, spots: Iterable[Spot]) -> Region | None:
    """The class whose field a name is.

    Args:
        regions: What ast-grep found.
        spots: Where Pyrefly says the name is defined.

    Returns:
        The class; None for a method, a property or anything else.
    """
    for spot in sorted(spots):
        owner = regions.at(Pattern.CLASS, spot)
        function = regions.at(Pattern.FUNCTION, spot)
        if owner is not None and (function is None or function.holds(owner)):
            return owner
    return None


@dataclass(frozen=True)
class _Read:
    """A field that code works something out from.

    Attributes:
        field: The field, where the code reads it off the object that holds it.
        used: Where it is worked with: the same place, or the variable it was
            copied into.
    """

    field: Region
    used: Region

    @property
    def _pattern(self) -> re.Pattern[str]:
        """What stands for the field in the code around it.

        Returns:
            A pattern for the variable, or for the holder's name before a dot.
        """
        if self.used is not self.field:
            return re.compile(rf"(?<![\w.]){re.escape(self.used.text)}(?!\w)")
        return re.compile(rf"(?<![\w.]){re.escape(self.field.receiver)}(?=\s*\.)")

    def _blanked(self, around: Region | None) -> str:
        """An expression with the field's holder left blank.

        Args:
            around: The expression, or None for the field on its own.

        Returns:
            Its code, on one line.
        """
        blank = ANY_OWNER
        if self.used is not self.field:
            blank = f"{ANY_OWNER}.{self.field.word}"
        code = self.used.text if around is None else around.text
        return _SPACES.sub(" ", self._pattern.sub(blank, code))

    def use(self, regions: Regions) -> Use | None:
        """Describe the place.

        Args:
            regions: What ast-grep found.

        Returns:
            The place; None when the code only prints a size or some text.
        """
        around = regions.around(Pattern.CALCULATION, self.used)
        widest = regions.widest(Pattern.CALCULATION, self.used) or self.used
        function = regions.around(Pattern.FUNCTION, self.used)
        name = _MODULE_LEVEL
        if function is not None:
            name = function.named(FUNCTION_NAME)
            inside = regions.around(Pattern.CLASS, function)
            if inside is not None:
                name = f"{inside.named(CLASS_NAME)}/{name}"
        calculation = self._blanked(around)
        found = Use(
            field=self.field.word,
            calculation=calculation,
            together=self._together(regions, widest),
            whole=self._blanked(widest),
            function=name,
            path=self.used.path,
            line=self.used.end.line_number,
            guards=self._guards(regions, function, calculation),
            asked_of_self=calculation.startswith(_SELF),
        )
        printed = regions.around(Pattern.PRINTED, widest) is not None
        return None if printed and found.is_measure() else found

    def _together(self, regions: Regions, widest: Region) -> frozenset[str]:
        """What an expression reads off the object that holds the field.

        Args:
            regions: What ast-grep found.
            widest: The expression.

        Returns:
            The names, the field's own included.
        """
        beside = {
            other.word
            for other in regions.beside(Pattern.FIELD, widest)
            if other.receiver == self.field.receiver and widest.holds(other)
        }
        return frozenset({self.field.word, *beside})

    def _guards(
        self, regions: Regions, function: Region | None, calculation: str
    ) -> bool:
        """Whether a test for None is there so the next line can use the value.

        A type checker needs that test where the value is used, and a method on
        the class can't stand in for it.

        Args:
            regions: What ast-grep found.
            function: The function the test is in.
            calculation: The test.

        Returns:
            True when the function reads the same field again, other than to test
            it for None.
        """
        if NONE_TEST.fullmatch(calculation) is None or function is None:
            return False
        if self.used is not self.field:
            return True
        return any(
            again.text == self.field.text
            and function.holds(again)
            and NONE_TEST.fullmatch(
                self._blanked(regions.around(Pattern.CALCULATION, again))
            )
            is None
            for again in regions.beside(Pattern.FIELD, self.used)
        )


def _reads(regions: Regions) -> list[_Read]:
    """List the fields that code works something out from.

    Args:
        regions: What ast-grep found.

    Returns:
        Each field, read directly or through a variable that only ever holds it.
    """
    set_in = Counter(
        (regions.around(Pattern.FUNCTION, one), one.target)
        for one in regions.all(Pattern.ASSIGNMENT)
    )
    copies: dict[tuple[Region | None, str], Region] = {}
    for field in regions.all(Pattern.COPIED_FIELD):
        around = regions.around(Pattern.ASSIGNMENT, field)
        home = regions.around(Pattern.FUNCTION, field)
        if home is not None and around is not None and set_in[home, around.target] == 1:
            copies[home, around.target] = field
    found: list[_Read] = []
    for used in regions.all(Pattern.USED):
        if used.receiver:
            found.append(_Read(used, used))
            continue
        copied = copies.get((regions.around(Pattern.FUNCTION, used), used.text))
        if copied is not None:
            found.append(_Read(copied, used))
    return found


async def find_outside(settings: Settings) -> Outside:
    """Find the data classes whose logic is written outside them.

    Args:
        settings: The repo's settings, for its root and the files it scans.

    Returns:
        What it found.

    Raises:
        RefactorError: Pyrefly failed.
        ScanError: ast-grep failed.
    """
    root = settings.root
    regions = Regions(root, run_patterns(_PATTERNS, Area.from_settings(settings)))
    classes = regions.all(Pattern.CLASS)
    if not classes:
        return Outside((), {}, 0, 0, 0)
    reads = _reads(regions)
    async with running(root) as server:
        await server.open(Landmark(classes[0].path, classes[0].named(CLASS_NAME)))
        owners = _Owners(server)
        data = await _data_classes(regions, owners)
        answers = await owners.of([one.field for one in reads])
    uses: dict[Region, list[Use]] = defaultdict(list)
    for one, spots in zip(reads, answers, strict=True):
        owner = _owner(regions, spots)
        if owner is not None and owner in data and not owner.holds(one.used):
            found = one.use(regions)
            if found is not None:
                uses[owner].append(found)
    judged = [Spill(data[owner], tuple(places)) for owner, places in uses.items()]
    spills = [one for one in judged if one.grade is not None]
    return Outside(
        spills=tuple(sorted(spills, key=lambda one: (-one.weight, one.owner.name))),
        judged=Counter(one.kind for one in data.values()),
        bare=sum(not one.has_methods for one in data.values()),
        asked=len(reads),
        unanswered=sum(not spots for spots in answers),
    )
