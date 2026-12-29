"""How `refactor report` prints a ranking, for a person and for a script."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from itertools import islice
from typing import Final

from house_rules.complexity import FunctionSize
from house_rules.constants import (
    DIST_NAME,
    JSON_INDENT,
    NO_CEILING_TEXT,
    RULE_PAGE_COMMAND,
    Command,
)
from house_rules.refactor.ranking import NEAR_PERCENT, FilePlace, Ranking, RulePlace

#: How many functions, and how many files of a rule, the text names.
_SHOWN: Final[int] = 10
_SHOWN_PER_RULE: Final[int] = 3
_INDENT: Final[str] = "  "


@dataclass(frozen=True)
class FileEntry:
    """One file in the JSON.

    Attributes:
        rank: Its place in the list, from 1.
        file: The file, from the repo's root.
        points: All its points.
        finding_points: One for each finding.
        complexity_points: One for each step a function is above the limit.
        length_points: One for each percent of the longest length above 90.
        findings: How many findings each rule has in it.
        complex_functions: Its functions above the limit.
        lines: How many lines it has.
        unused: The names in it nothing uses.
    """

    rank: int
    file: str
    points: int
    finding_points: int
    complexity_points: int
    length_points: int
    findings: Mapping[str, int]
    complex_functions: tuple[FunctionSize, ...]
    lines: int
    unused: tuple[str, ...]

    @classmethod
    def from_place(cls, rank: int, place: FilePlace) -> FileEntry:
        """Describe a file.

        Args:
            rank: Its place in the list.
            place: The file.

        Returns:
            Its entry.
        """
        return cls(
            rank=rank,
            file=place.file,
            points=place.points,
            finding_points=place.finding_points,
            complexity_points=place.complexity_points,
            length_points=place.length_points,
            findings=place.findings,
            complex_functions=place.complex_functions,
            lines=place.lines,
            unused=place.unused,
        )


@dataclass(frozen=True)
class ReportEntry:
    """The whole report in the JSON.

    Attributes:
        scanned: How many Python files were read.
        max_complexity: The complexity above which a function gives points.
        max_lines: The most lines a file should have.
        looked_for_unused: Whether the unused names are part of the points.
        files: Every file with points, the most first.
        rules: The rules that found something, the most first.
        unread: Files that don't parse as Python.
    """

    scanned: int
    max_complexity: int
    max_lines: int
    looked_for_unused: bool
    files: tuple[FileEntry, ...]
    rules: tuple[RulePlace, ...]
    unread: tuple[str, ...]

    @classmethod
    def from_ranking(cls, ranking: Ranking) -> ReportEntry:
        """Describe a ranking.

        Args:
            ranking: The ranking.

        Returns:
            Its entry, with every file.
        """
        return cls(
            scanned=ranking.scanned,
            max_complexity=ranking.limits.complexity,
            max_lines=ranking.limits.length,
            looked_for_unused=ranking.looked_for_unused,
            files=tuple(
                FileEntry.from_place(rank, place)
                for rank, place in enumerate(ranking.places, start=1)
            ),
            rules=ranking.rules,
            unread=ranking.unread,
        )


def report_json(ranking: Ranking) -> str:
    """Print a ranking for a script.

    Args:
        ranking: The ranking.

    Returns:
        The JSON document, with every file.
    """
    return json.dumps(asdict(ReportEntry.from_ranking(ranking)), indent=JSON_INDENT)


def report_lines(ranking: Ranking, top: int) -> Iterator[str]:
    """Print a ranking for a person.

    Args:
        ranking: The ranking.
        top: How many files to show.

    Yields:
        The lines.
    """
    limits = ranking.limits
    shown = ranking.places[:top]
    yield (
        f"Where to refactor first: {len(ranking.places)} of {ranking.scanned} files "
        f"have points, and these are the first {len(shown)}."
        if shown
        else f"No file of the {ranking.scanned} read has points."
    )
    for rank, place in enumerate(shown, start=1):
        yield f"{rank:>3}. {place.file}  ({_counted(place.points, 'point')})"
        yield from (f"{_INDENT * 3}{reason}" for reason in _reasons(place))
    yield from _complex(ranking.places)
    yield from _near_the_cap(ranking.places)
    yield from _rules(ranking.rules)
    if ranking.unread:
        yield ""
        yield "Not measured, because Python can't parse them:"
        yield from (f"{_INDENT}{file}" for file in ranking.unread)
    yield ""
    yield "How the points add up:"
    yield f"{_INDENT}1 for each finding of a house rule"
    yield (
        f"{_INDENT}1 for each step a function's complexity is above "
        f"{limits.complexity}"
    )
    yield (
        f"{_INDENT}1 for each percent of {limits.length} lines that a file is above "
        f"{NEAR_PERCENT}%"
    )
    if ranking.looked_for_unused:
        yield f"{_INDENT}1 for each name nothing uses"
        return
    yield (
        f"Names nothing uses are left out. Add --unused, which is slower, or run "
        f"`{DIST_NAME} {Command.REFACTOR} unused`."
    )


def _reasons(place: FilePlace) -> Iterator[str]:
    """Why a file ranks where it does, a line for each kind of point.

    Args:
        place: The file.

    Yields:
        The lines, each with its points.
    """
    if place.findings:
        each = ", ".join(f"{rule} {count}" for rule, count in place.findings.items())
        yield f"+{place.finding_points} for findings: {each}"
    if place.complex_functions:
        worst = place.complex_functions[:_SHOWN_PER_RULE]
        named = ", ".join(f"{one.name} {one.complexity}" for one in worst)
        more = len(place.complex_functions) - len(worst)
        limit = place.limits.complexity
        yield (
            f"+{place.complexity_points} for complexity above {limit}: "
            f"{named}{f' and {more} more' if more else ''}"
        )
    if place.length_points:
        longest = place.limits.length
        yield f"+{place.length_points} for length: {place.lines} of {longest} lines"
    if place.unused:
        named = ", ".join(place.unused)
        yield f"+{len(place.unused)} for names nothing uses: {named}"


def _complex(places: Iterable[FilePlace]) -> Iterator[str]:
    """The most complex functions in the repo.

    Args:
        places: The files.

    Yields:
        A heading and a line for each, or nothing when none is above the limit.
    """
    found = sorted(
        ((one, place.file) for place in places for one in place.complex_functions),
        key=lambda pair: (-pair[0].complexity, pair[1], pair[0].line),
    )
    if not found:
        return
    yield ""
    yield f"The most complex functions, of {len(found)} above the limit:"
    for one, file in found[:_SHOWN]:
        yield (
            f"{_INDENT}{one.complexity:>3}  {file}:{one.line} {one.name}, "
            f"{_counted(one.length, 'line')}"
        )


def _near_the_cap(places: Iterable[FilePlace]) -> Iterator[str]:
    """The files near or over the longest a file should be.

    Args:
        places: The files.

    Yields:
        A heading and a line for each, or nothing when none is near.
    """
    near = sorted(
        (one for one in places if one.length_points),
        key=lambda one: (-one.lines, one.file),
    )
    if not near:
        return
    yield ""
    longest = near[0].limits.length
    yield f"The longest files, of {len(near)} near {longest} lines or over it:"
    yield from (f"{_INDENT}{one.lines:>5}  {one.file}" for one in near[:_SHOWN])


def _rules(rules: Iterable[RulePlace]) -> Iterator[str]:
    """What each rule finds, and where most of it is.

    Args:
        rules: The rules with findings.

    Yields:
        A heading and a line for each rule, or nothing when none found anything.
    """
    given = tuple(rules)
    if not given:
        return
    yield ""
    yield f"Findings by rule (`{RULE_PAGE_COMMAND} <id>` says how to fix one):"
    for one in given:
        ceiling = NO_CEILING_TEXT if one.ceiling is None else str(one.ceiling)
        most = ", ".join(
            f"{file} {count}"
            for file, count in islice(one.files.items(), _SHOWN_PER_RULE)
        )
        yield f"{_INDENT}{one.count:>3}  {one.rule} (ceiling {ceiling}): most in {most}"


def _counted(count: int, noun: str) -> str:
    """A count with its noun.

    Args:
        count: The count.
        noun: What is counted, in the singular.

    Returns:
        `1 line` or `2 lines`.
    """
    return f"{count} {noun}{'' if count == 1 else 's'}"
