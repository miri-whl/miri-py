"""`house-rules refactor outside` on a small package, with the real Pyrefly."""

from __future__ import annotations

from typing import Final

import pytest

from conftest import FixtureRepo
from house_rules.cli import main
from house_rules.jsonio import Node, decode

#: One class for each reason to list it, and one for each reason not to.
MODELS: Final[str] = """\
from dataclasses import dataclass
from enum import StrEnum


@dataclass
class Limits:
    low: int
    high: int


@dataclass
class Event:
    introduced: str
    fixed: str


@dataclass
class Source:
    kind: str
    url: str


class Status(StrEnum):
    DONE = "done"
    OPEN = "open"


@dataclass
class Run:
    status: Status

    def is_done(self) -> bool:
        return self.status is Status.DONE

    def is_over(self) -> bool:
        return self.status is Status.DONE


@dataclass
class Job:
    status: Status


class Shape(StrEnum):
    TEXT = "text"
    LIST = "list"
    NUMBER = "number"


@dataclass
class Once:
    size: int


@dataclass
class Flags:
    failed: bool
    note: str
    rows: list[int]


@dataclass
class Folder:
    root: str


@dataclass
class Named:
    label: str


@dataclass
class Listing:
    core: list[str]


@dataclass
class Entry:
    name: str


@dataclass
class Answer:
    text: str | None


class Weight(StrEnum):
    LIGHT = "light"
    HEAVY = "heavy"


@dataclass
class Row:
    row_id: str


@dataclass
class Point:
    x: int
    y: int


@dataclass
class Box:
    left: int
    top: int
    width: int

    @classmethod
    def from_sizes(cls, sizes: "Sizes") -> "Box":
        return cls(sizes.left - 1, sizes.top - 1, sizes.width - 1)


@dataclass
class Sizes:
    left: int
    top: int
    width: int


class Parent(Once):
    extra: int = 0


class Plain:
    size = 1
"""
#: What works with them. `untyped` holds a class only Pyrefly can name.
WORK: Final[str] = """\
from pathlib import Path

from models import (
    Answer, Entry, Event, Flags, Folder, Job, Limits, Listing, Named, Once,
    Parent, Plain, Point, Row, Run, Shape, Source, Status, Weight,
)


def make() -> Limits:
    return Limits(1, 2)


def clamp(limits: Limits, value: int) -> int:
    return max(limits.low, value)


def untyped(value):
    bounds = make()
    return max(bounds.low, value)


def first(event: Event) -> str:
    return event.introduced or event.fixed


def is_private(source: Source) -> bool:
    return source.kind != "osv" or "osv.dev" not in source.url


def finished(job: Job) -> bool:
    return job.status is Status.DONE


def waiting(job: Job) -> bool:
    return job.status is not Status.DONE


def read(shape: Shape, text: str) -> object:
    if shape is Shape.TEXT:
        return text
    if shape is Shape.LIST:
        return [text]
    if shape is Shape.NUMBER:
        return int(text)
    return None


def is_big(once: Once) -> bool:
    return once.size > 3


def asks(flags: Flags) -> str:
    if flags.failed:
        return flags.note or ""
    if not flags.failed:
        return ""
    for row in flags.rows:
        print(row)
    return ""


def path(folder: Folder) -> Path:
    return Path() / folder.root


def one(named: Named) -> bool:
    return named.label.startswith("a")


def two(name: Named) -> bool:
    return name.label.startswith("a")


def inherited(parent: Parent) -> bool:
    return parent.extra > 3


def plain(value: Plain) -> bool:
    return value.size > 3


def run(value: Run) -> bool:
    return value.is_done() or value.is_over()


def in_core_1(listing: Listing, name: str) -> bool:
    return name in listing.core


def in_core_2(listing: Listing, other: Entry) -> bool:
    return other.name in listing.core


def in_core_3(listing: Listing, key: str) -> bool:
    return key not in listing.core


def find_1(entry: Entry, name: str) -> bool:
    return entry.name == name


def find_2(entry: Entry, name: str) -> bool:
    return entry.name == name


def answer_1(answer: Answer) -> str:
    return "" if answer.text is None else answer.text


def answer_2(answer: Answer) -> str:
    return "" if answer.text is None else answer.text


def price(weight: Weight) -> int:
    if weight is Weight.LIGHT:
        return 1
    return 2 if weight is Weight.HEAVY else 0


def days(weight: Weight) -> int:
    if weight is Weight.HEAVY:
        return 9
    return 3 if weight is Weight.LIGHT else 0


WANTED = "a"


def row_1(row: Row) -> bool:
    return row.row_id == WANTED


def row_2(row: Row) -> bool:
    return row.row_id == WANTED


def near(point: Point, a: int, b: int, c: int) -> bool:
    return point.x - a < c and point.y - b < c
"""


@pytest.fixture
def scan(repo: FixtureRepo, capsys: pytest.CaptureFixture[str]) -> Node:
    """What the command finds in the two files.

    Args:
        repo: The repo.
        capsys: Captures what the command prints.

    Returns:
        Its JSON.
    """
    repo.write("src/models.py", MODELS)
    repo.write("src/work.py", WORK)
    repo.write("pyproject.toml", '[project]\nname = "demo"\nversion = "1"\n')
    repo.write("house-rules.toml", 'paths = ["src"]\n')
    repo.snapshot()
    capsys.readouterr()
    assert main(["refactor", "outside", "--json"]) == 0
    return decode(capsys.readouterr().out.encode())


def _graded(scan: Node, grade: str) -> set[str]:
    """The classes with one grade.

    Args:
        scan: The command's JSON.
        grade: The grade.

    Returns:
        Their names.
    """
    return {
        one.at("name").text()
        for one in scan.at("classes").each()
        if one.at("grade").text() == grade
    }


def _entry(scan: Node, name: str) -> Node:
    """One class's entry.

    Args:
        scan: The command's JSON.
        name: The class.

    Returns:
        The entry.
    """
    return next(
        one for one in scan.at("classes").each() if one.at("name").text() == name
    )


def test_what_is_repeated_combined_or_absorbed_is_graded_a(scan: Node) -> None:
    """Each sign of misplaced logic is enough, and nothing else is.

    Args:
        scan: The command's JSON.
    """
    assert _graded(scan, "A") == {
        "Limits",  # the same max() in two functions, one with no type written
        "Event",  # one calculation takes two fields
        "Source",  # one condition compares two fields
        "Job",  # asked as `is` and as `is not`
        "Named",  # the same text test in two functions
        "Listing",  # three functions look something up, whatever they call it
        "Weight",  # two functions tell the same members apart
    }


def test_a_single_calculation_is_graded_b(scan: Node) -> None:
    """So is what belongs to the caller, or to another class.

    Args:
        scan: The command's JSON.
    """
    assert _graded(scan, "B") == {
        "Once",
        "Parent",  # built on a data class, so it counts as one
        "Status",  # the job that holds it should answer
        "Shape",  # one function tells its members apart
        "Entry",  # a lookup written twice
        "Row",  # picked by its id
        "Point",  # needs three of the caller's own values
        "Sizes",  # another class builds itself from it
    }


def test_what_works_nothing_out_is_not_listed(scan: Node) -> None:
    """A flag, a loop, a default, a path, a None guard and a plain class.

    Args:
        scan: The command's JSON.
    """
    listed = _graded(scan, "A") | _graded(scan, "B")
    assert listed.isdisjoint({"Flags", "Folder", "Run", "Plain", "Answer"})


def test_an_entry_says_where_and_what(scan: Node) -> None:
    """The holder's name is blanked, so two spellings read the same.

    Args:
        scan: The command's JSON.
    """
    limits = _entry(scan, "Limits")
    assert limits.at("repeated", "max(_.low, value)").number() == 2
    assert [use.at("function").text() for use in limits.at("uses").each()] == [
        "clamp",
        "untyped",
    ]


def test_the_text_counts_each_grade(
    scan: Node, capsys: pytest.CaptureFixture[str]
) -> None:
    """A person sees the totals, then the classes under their grade.

    Args:
        scan: Set up the repo.
        capsys: Captures what the command prints.
    """
    assert main(["refactor", "outside", "--top", "1"]) == 0
    text = capsys.readouterr().out
    assert "(7, 7 without a method)" in text
    assert "and 6 more; --top shows them" in text
