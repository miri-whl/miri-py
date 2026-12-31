"""What `refactor outside` concludes about a class, from the places that use it."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Final

from house_rules.refactor.regions import CLASS_NAME, Region

#: How the holder of a field reads once its name no longer matters.
ANY_OWNER: Final[str] = "_"
NONE_TEST: Final[re.Pattern[str]] = re.compile(rf"{ANY_OWNER}\.\w+ is (not )?None")
#: `len(_.rows)`: how much there is of one field, and nothing more.
_MEASURE: Final[re.Pattern[str]] = re.compile(
    rf"(len|round|abs|set|frozenset|sorted)\({ANY_OWNER}\.\w+(, \d+)?\)"
    rf"|{ANY_OWNER}\.\w+\.(upper|lower|strip)\(\)"
)
#: `_.name == wanted`, `key in _.rows`: one field against one plain name.
_LOOKUP: Final[re.Pattern[str]] = re.compile(
    rf"{ANY_OWNER}\.\w+ (is|==|in) [a-z][\w.]*|[a-z][\w.]* (is|==|in) {ANY_OWNER}\.\w+"
)
#: `_.rule_id == COMPLEX`: a row picked by what identifies it.
_IDENTITY: Final[re.Pattern[str]] = re.compile(
    rf"{ANY_OWNER}\.(\w+_)?(id|name|key|path) == [\w.]+"
)
#: What is looked for in a field: `row.id` in `row.id in _.ids`.
_LOOKED_FOR: Final[re.Pattern[str]] = re.compile(rf"^[\w.]+(?= in {ANY_OWNER}\.\w+$)")
#: How it reads once its name no longer matters.
_ANYTHING: Final[str] = "..."
_POSITIVE: Final[Mapping[str, str]] = {
    " is not ": " is ",
    " != ": " == ",
    " not in ": " in ",
}
_NEGATED: Final[re.Pattern[str]] = re.compile("|".join(_POSITIVE))
_STRING: Final[re.Pattern[str]] = re.compile(r"\"[^\"]*\"|'[^']*'")
_NAME: Final[re.Pattern[str]] = re.compile(r"(?<![\w.])[a-z]\w*")
#: Names that belong to the language, so an expression holding them can move.
_LANGUAGE: Final[frozenset[str]] = frozenset(
    (
        "abs all and any else float for frozenset if in int is len max min not or "
        "round set sorted str sum"
    ).split()
)
#: `row.kind is _.CLASS`: a member some other object holds.
_HELD: Final[re.Pattern[str]] = re.compile(rf"\.\w+(\(\))? (is|==|in) \(?{ANY_OWNER}\.")
#: `Region/from_finding`: a class builds itself from this one, which is its own work.
_CONVERSION: Final[str] = "/from_"
#: From here on, a calculation written again is more than a coincidence.
_SEVERAL: Final[int] = 2
#: A lookup, and an enum member callers branch on, are written twice all the time.
_OFTEN: Final[int] = 3
#: A test for None that only guards the next line has to be everywhere to matter.
_EVERYWHERE: Final[int] = 6
#: A function that works with this many fields of one class does the class's work.
_MOST_OF_IT: Final[int] = 3
#: A method that needs more than this from its caller does the caller's work.
_ARGUMENTS: Final[int] = 2


class Holder(StrEnum):
    """What kind of data class it is."""

    DATACLASS = "dataclass"
    MODEL = "model"
    ENUM = "enum"
    TUPLE = "tuple"

    @classmethod
    def of_library(cls, base: str) -> Holder | None:
        """The kind a library's base class makes.

        Args:
            base: The base's name, without its module.

        Returns:
            The kind, or None for a base that doesn't make a data class.
        """
        return _LIBRARY_BASES.get(base)


_LIBRARY_BASES: Final[Mapping[str, Holder]] = {
    "BaseModel": Holder.MODEL,
    "RootModel": Holder.MODEL,
    "BaseSettings": Holder.MODEL,
    "Enum": Holder.ENUM,
    "StrEnum": Holder.ENUM,
    "IntEnum": Holder.ENUM,
    "Flag": Holder.ENUM,
    "IntFlag": Holder.ENUM,
    "NamedTuple": Holder.TUPLE,
    "TypedDict": Holder.TUPLE,
}


class Grade(StrEnum):
    """How strongly a class's logic looks misplaced."""

    #: Several functions write the same calculation, one calculation puts several
    #: fields together, or one function works several of them out.
    FIX = "A"
    #: Something is worked out once, from one field.
    LOOK = "B"


@dataclass(frozen=True)
class DataClass:
    """A class that holds data.

    Attributes:
        region: Its code.
        kind: What makes it a data class.
        has_methods: Whether it has a method of its own.
    """

    region: Region
    kind: Holder
    has_methods: bool

    @property
    def name(self) -> str:
        """The class's name.

        Returns:
            The name.
        """
        return self.region.named(CLASS_NAME)


def _borrowed(code: str) -> frozenset[str]:
    """The caller's own names in an expression.

    Args:
        code: The expression, with the field's holder left blank.

    Returns:
        What a method would have to be given to work it out.
    """
    return frozenset(_NAME.findall(_STRING.sub("", code))) - _LANGUAGE


@dataclass(frozen=True)
class Home:
    """The function a use is in, told apart from one of the same name elsewhere.

    Attributes:
        path: The file.
        function: The function, as `Class/method` for a method.
    """

    path: Path
    function: str


@dataclass(frozen=True)
class Use:
    """One place outside a class that works something out from its field.

    Attributes:
        field: The field.
        calculation: The expression, with `_` for whatever holds the field.
        together: Everything read off the same object in the largest expression
            around it, the field included.
        whole: That largest expression, written like `calculation`.
        function: The function it is in, as `Class/method` for a method.
        path: The file.
        line: The line, from 1.
        guards: Whether it only tests for None so the next line can use the value.
        asked_of_self: Whether it asks a question of the object the code is in,
            such as `self.status is Status.DONE`.
    """

    field: str
    calculation: str
    together: frozenset[str]
    whole: str
    function: str
    path: Path
    line: int
    guards: bool
    asked_of_self: bool

    @property
    def question(self) -> str:
        """The calculation, worded the same wherever it asks the same.

        Returns:
            `_.status is DONE` for `_.status is not DONE`, and `... in _.ids`
            whatever is looked for.
        """
        asked = _NEGATED.sub(lambda found: _POSITIVE[found[0]], self.calculation)
        return _LOOKED_FOR.sub(_ANYTHING, asked)

    @property
    def home(self) -> Home:
        """The function it is in.

        Returns:
            The function, with its file.
        """
        return Home(self.path, self.function)

    def combines_fields(self) -> bool:
        """Whether it puts several of the class's fields together.

        Returns:
            True for `_.width * _.height`; False when it only guards a value.
        """
        several = len(self.together) >= _SEVERAL and not self.guards
        return several and len(_borrowed(self.whole)) <= _ARGUMENTS

    def is_in_place(self) -> bool:
        """Whether it is fine where it is.

        Returns:
            True when it guards the next line, or an object asks it of itself.
        """
        return self.guards or self.asked_of_self

    def asks_a_holder(self) -> bool:
        """Whether an enum's member is tested through the object that holds it.

        Returns:
            True for `row.kind is _.CLASS`, which `row` could answer itself.
        """
        return _HELD.search(self.question) is not None

    def converts(self) -> bool:
        """Whether another class builds itself from the field.

        Returns:
            True inside a `from_` method, which does that class's own work.
        """
        return _CONVERSION in self.function

    def is_measure(self) -> bool:
        """Whether it only takes a field's size or tidies its text.

        Returns:
            True for `len(_.rows)`.
        """
        return _MEASURE.fullmatch(self.calculation) is not None

    def could_move(self) -> bool:
        """Whether the class could work it out with nothing from the caller.

        Returns:
            True when it holds only the class's fields, constants and the
            language's own words.
        """
        return not _borrowed(self.calculation)

    def times_needed(self) -> int:
        """How many functions must write it before it counts as repeated.

        Returns:
            The number.
        """
        if self.guards:
            return _EVERYWHERE
        asked = self.question
        looks_up = _LOOKUP.fullmatch(asked) or _IDENTITY.fullmatch(asked)
        return _OFTEN if looks_up or _ANYTHING in asked else _SEVERAL


@dataclass(frozen=True)
class Spill:
    """A class, and the places outside it that hold its logic.

    Attributes:
        owner: The class.
        uses: The places, in the order of the files.
    """

    owner: DataClass
    uses: tuple[Use, ...]

    @property
    def _is_enum(self) -> bool:
        """Whether the class is an enum, whose members stand for no data.

        Returns:
            True when it is.
        """
        return self.owner.kind is Holder.ENUM

    @cached_property
    def repeated(self) -> Mapping[str, int]:
        """The calculations written in several functions.

        Returns:
            How many functions write each, the most first.
        """
        homes: dict[str, set[Home]] = defaultdict(set)
        needed: dict[str, int] = {}
        for use in self.uses:
            if self._is_enum and use.asks_a_holder():
                continue
            question = f"{ANY_OWNER}.{use.field}" if self._is_enum else use.question
            homes[question].add(use.home)
            times = _SEVERAL if self._is_enum else use.times_needed()
            needed[question] = max(needed.get(question, 0), times)
        found = Counter({one: len(held) for one, held in homes.items()})
        several = {one: n for one, n in found.most_common() if n >= needed[one]}
        if self._is_enum and len(several) < _SEVERAL:
            # Two callers that branch on one member each pick their own path.
            several = {one: n for one, n in several.items() if n >= _OFTEN}
        return {
            one: n
            for one, n in several.items()
            if not any(one in other for other in several.keys() - {one})
        }

    @cached_property
    def combined(self) -> frozenset[str]:
        """The calculations that put several of the class's fields together.

        Returns:
            The calculations. An enum has none: `_.A or _.B` only names two of
            its members.
        """
        if self._is_enum:
            return frozenset()
        return frozenset(use.calculation for use in self.uses if use.combines_fields())

    @cached_property
    def absorbed(self) -> Mapping[Home, frozenset[str]]:
        """The functions that do much of the class's work.

        Returns:
            The fields each one works out something from. An enum has none: a
            function that tells its members apart picks its own path.
        """
        if self._is_enum:
            return {}
        fields: dict[Home, set[str]] = defaultdict(set)
        for use in self.uses:
            if use.could_move() and not (use.is_measure() or use.converts()):
                fields[use.home].add(use.field)
        return {
            home: frozenset(found)
            for home, found in fields.items()
            if len(found) >= _MOST_OF_IT
        }

    @property
    def grade(self) -> Grade | None:
        """How strongly the logic looks misplaced.

        Returns:
            The grade; None when every place is where it belongs.
        """
        if self.repeated or self.combined or self.absorbed:
            return Grade.FIX
        if all(use.is_in_place() for use in self.uses):
            return None
        return Grade.LOOK

    @property
    def weight(self) -> int:
        """What puts one class before another in the list.

        Returns:
            One for each function that repeats a calculation, for each calculation
            that combines fields, and for each field a function works with when it
            works with many.
        """
        absorbed = sum(len(fields) for fields in self.absorbed.values())
        return sum(self.repeated.values()) + len(self.combined) + absorbed
