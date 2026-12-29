"""Where a repo's Python needs a refactor most, file by file.

Each file gets points for what a refactor would remove: what the house rules
find in it, how far its functions are above a complexity, how close it is to the
longest a file should be, and, when asked, the names in it nothing uses. The
reasons travel with the points, so a reader can disagree with the ranking.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.catalog import load_rule_set
from house_rules.check import RuleRow, rule_rows
from house_rules.complexity import FunctionSize, functions
from house_rules.config import Settings
from house_rules.constants import COMPLEX_FUNCTION
from house_rules.jsonio import ToolError
from house_rules.refactor.git import repo_files
from house_rules.refactor.mentions import PYTHON_SUFFIX
from house_rules.refactor.source import lines, parse, read
from house_rules.refactor.unused import DEAD, Scan
from house_rules.refactor.wire import RefactorError
from house_rules.scan import Finding, ScanError, scan_repo

#: The share of the longest a file should be, in percent, where its length
#: starts to count.
NEAR_PERCENT: Final[int] = 90
_WHOLE: Final[int] = 100


@dataclass(frozen=True)
class Limits:
    """What counts as too much.

    Attributes:
        complexity: The most complex a function should be.
        length: The most lines a file should have.
    """

    complexity: int
    length: int


@dataclass(frozen=True)
class FilePlace:
    """One file, and why it ranks where it does.

    Attributes:
        file: The file, from the repo's root.
        findings: How many findings each rule has in it, the most first.
        complex_functions: Its functions above the limit, the worst first.
        lines: How many lines it has.
        unused: The names in it nothing uses; empty when nobody asked.
        limits: What counts as too much.
    """

    file: str
    findings: Mapping[str, int]
    complex_functions: tuple[FunctionSize, ...]
    lines: int
    unused: tuple[str, ...]
    limits: Limits

    @property
    def finding_points(self) -> int:
        """One point for each finding.

        Returns:
            The points.
        """
        return sum(self.findings.values())

    @property
    def complexity_points(self) -> int:
        """One point for each step a function is above the limit.

        Returns:
            The points.
        """
        return sum(
            one.complexity - self.limits.complexity for one in self.complex_functions
        )

    @property
    def length_points(self) -> int:
        """One point for each percent of the longest length above 90.

        Returns:
            The points, 0 for a file that isn't near it.
        """
        return max(0, self.lines * _WHOLE // self.limits.length - NEAR_PERCENT)

    @property
    def points(self) -> int:
        """All its points, with one for each unused name.

        Returns:
            The sum.
        """
        return (
            self.finding_points
            + self.complexity_points
            + self.length_points
            + len(self.unused)
        )


@dataclass(frozen=True)
class RulePlace:
    """One rule, and the files that hold most of what it finds.

    Attributes:
        rule: The rule's id.
        count: Its findings.
        ceiling: The most it may have, or None without a ceiling.
        files: How many findings each file has, the most first.
    """

    rule: str
    count: int
    ceiling: int | None
    files: Mapping[str, int]


@dataclass(frozen=True)
class Ranking:
    """Where to refactor first.

    Attributes:
        scanned: How many Python files were read.
        places: The files with any points, the most first.
        rules: The rules that found something, the most first.
        limits: What counts as too much.
        looked_for_unused: Whether the unused names are part of the points.
        unread: Files that don't parse as Python.
    """

    scanned: int
    places: tuple[FilePlace, ...]
    rules: tuple[RulePlace, ...]
    limits: Limits
    looked_for_unused: bool
    unread: tuple[str, ...]


@dataclass(frozen=True)
class _Measured:
    """One file's own measures.

    Attributes:
        lines: How many lines it has.
        functions: Its functions; none when it doesn't parse.
        parses: Whether Python can read it.
    """

    lines: int
    functions: tuple[FunctionSize, ...]
    parses: bool

    @classmethod
    def read(cls, path: Path) -> _Measured:
        """Measure a file.

        Args:
            path: The file.

        Returns:
            Its measures.
        """
        source = read(path)
        try:
            return cls(len(lines(source)), functions(parse(source)), parses=True)
        except (RefactorError, ValueError):
            return cls(len(lines(source)), (), parses=False)


def rank(settings: Settings, limits: Limits, scan: Scan | None = None) -> Ranking:
    """Rank the files that `check` scans.

    Args:
        settings: The repo's settings.
        limits: What counts as too much.
        scan: The scan for unused names, or None to leave them out.

    Returns:
        The ranking.

    Raises:
        ToolError: ast-grep or git failed.
    """
    rule_set = load_rule_set(settings)
    try:
        result = scan_repo(settings, rule_set)
    except ScanError as error:
        raise ToolError(str(error)) from error
    measured = {
        name: _Measured.read(path)
        for path in repo_files(settings)
        for name in (path.relative_to(settings.root).as_posix(),)
        if path.suffix == PYTHON_SUFFIX and settings.is_scanned(name)
    }
    found: dict[str, Counter[str]] = defaultdict(Counter)
    for finding in result.findings:
        if finding.rule_id == COMPLEX_FUNCTION:
            # Its functions give points for how complex they are.
            continue
        found[finding.path][finding.rule_id] += 1
    unused = _unused_by_file(settings, scan)
    places = (
        FilePlace(
            file=name,
            findings=_most_first(found[name]),
            complex_functions=_above(one.functions, limits.complexity),
            lines=one.lines,
            unused=unused.get(name, ()),
            limits=limits,
        )
        for name, one in measured.items()
    )
    return Ranking(
        scanned=len(measured),
        places=tuple(
            sorted(
                (one for one in places if one.points),
                key=lambda one: (-one.points, one.file),
            )
        ),
        rules=_by_rule(rule_rows(settings, rule_set, result.counts()), result.findings),
        limits=limits,
        looked_for_unused=scan is not None,
        unread=tuple(name for name, one in measured.items() if not one.parses),
    )


def _above(sizes: Iterable[FunctionSize], limit: int) -> tuple[FunctionSize, ...]:
    """The functions above a complexity.

    Args:
        sizes: The functions.
        limit: The complexity.

    Returns:
        Those above it, the worst first.
    """
    above = (one for one in sizes if one.complexity > limit)
    return tuple(sorted(above, key=lambda one: (-one.complexity, one.line)))


def _unused_by_file(
    settings: Settings, scan: Scan | None
) -> dict[str, tuple[str, ...]]:
    """The names nothing uses, by file.

    A name the scan lists for a person to look at gives no points.

    Args:
        settings: The repo's settings.
        scan: The scan, or None.

    Returns:
        Each file's names.
    """
    names: dict[str, list[str]] = defaultdict(list)
    for one in scan.listed if scan else ():
        if one.standing not in DEAD:
            continue
        path = one.definition.path.relative_to(settings.root)
        names[path.as_posix()].append(one.definition.name)
    return {file: tuple(found) for file, found in names.items()}


def _by_rule(
    rows: Iterable[RuleRow], findings: Iterable[Finding]
) -> tuple[RulePlace, ...]:
    """Where each rule finds the most.

    Args:
        rows: Each rule's standing.
        findings: What the rules found.

    Returns:
        The rules with findings, the most first.
    """
    files: dict[str, Counter[str]] = defaultdict(Counter)
    for finding in findings:
        files[finding.rule_id][finding.path] += 1
    found = (
        RulePlace(
            rule=row.rule.id,
            count=row.count,
            ceiling=row.ceiling.count if row.ceiling else None,
            files=_most_first(files[row.rule.id]),
        )
        for row in rows
        if row.count
    )
    return tuple(sorted(found, key=lambda one: (-one.count, one.rule)))


def _most_first(counts: Counter[str]) -> dict[str, int]:
    """Order counts so that every run prints the same.

    ast-grep reads files in parallel, so findings come in any order.

    Args:
        counts: The counts.

    Returns:
        The most first, and names in order where counts are equal.
    """
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))
