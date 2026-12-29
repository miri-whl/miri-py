"""Comparing findings with a commit: which of them an edit or a branch added.

The edit hook compares the edited file with HEAD's copy, and `check --base
REF` compares each file that holds a failing rule's finding with REF's copy.
Both read a copy with `git show` and scan it with the same rules. A finding
is old when the copy has the same match on the same line, the line traced
through the edit by a line diff; a match on a line the edit wrote is old
when the copy lost a match of the same rule and code elsewhere, as code that
moved. Every other finding is new. A file the commit doesn't have counts
every finding as new.
"""

from __future__ import annotations

import subprocess
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Final

from house_rules.catalog import RuleSet
from house_rules.config import Settings
from house_rules.constants import EXIT_OK, TEXT_ENCODING
from house_rules.scan import Finding, scan_copies

#: The commit the edit hook compares with.
HEAD: Final[str] = "HEAD"
_GIT: Final[str] = "git"
#: Peeled to a commit, so a tag or a branch names the commit it points at.
_AS_COMMIT: Final[str] = "^{commit}"
_REV_PARSE: Final[tuple[str, ...]] = (
    "rev-parse",
    "--verify",
    "--quiet",
    "--end-of-options",
)
#: `git show <commit>:./<path>` reads the path from the working folder.
_FROM_HERE: Final[str] = ":./"


@dataclass(frozen=True)
class _Code:
    """What a finding matched, wherever it sits.

    Attributes:
        rule_id: The rule.
        text: The matched code.
    """

    rule_id: str
    text: str

    @classmethod
    def from_finding(cls, finding: Finding) -> _Code:
        """What one finding matched.

        Args:
            finding: The finding.

        Returns:
            Its rule and code.
        """
        return cls(finding.rule_id, finding.text)


@dataclass(frozen=True)
class _Place:
    """Where a finding sits.

    Attributes:
        code: What it matched.
        line: Its line in the other copy; None when that copy lacks the line.
        column: Its column.
    """

    code: _Code
    line: int | None
    column: int

    @classmethod
    def from_finding(cls, finding: Finding, line: int | None) -> _Place:
        """Where one finding sits.

        Args:
            finding: The finding.
            line: Its line in the other copy, if that copy has it.

        Returns:
            Its place.
        """
        return cls(_Code.from_finding(finding), line, finding.column)


class GitError(Exception):
    """git can't find the commit a command was asked to compare with."""


def git(root: Path, arguments: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run a read-only git command in the repo.

    Args:
        root: The repo root.
        arguments: git's arguments.

    Returns:
        The finished process.
    """
    return subprocess.run(  # noqa: S603 - git with read-only arguments
        [_GIT, *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )


def commit_of(root: Path, ref: str) -> str | None:
    """The commit a ref names.

    Args:
        root: The repo root.
        ref: A branch, tag, commit or other git revision.

    Returns:
        The commit's id, or None when there is no such commit, the repo has
        no commit yet, or the folder isn't in a git repo.
    """
    found = git(root, (*_REV_PARSE, f"{ref}{_AS_COMMIT}"))
    commit = found.stdout.strip()
    return commit if found.returncode == EXIT_OK and commit else None


def require_commit(root: Path, ref: str) -> str:
    """The commit a ref names, for a command that can't go on without it.

    Args:
        root: The repo root.
        ref: The ref the user named.

    Returns:
        The commit's id.

    Raises:
        GitError: git can't find it.
    """
    commit = commit_of(root, ref)
    if commit is None:
        raise GitError(
            f"--base {ref}: git can't find that commit here. In a CI checkout, "
            "fetch the base branch first, or check out with `fetch-depth: 0`."
        )
    return commit


def file_at(root: Path, commit: str, relative: str) -> str | None:
    """A file as a commit has it.

    Args:
        root: The repo root.
        commit: The commit.
        relative: The file, relative to the root.

    Returns:
        Its text at the commit, or None for a file the commit doesn't have.
    """
    shown = git(root, ("show", f"{commit}{_FROM_HERE}{relative}"))
    return shown.stdout if shown.returncode == EXIT_OK else None


def new_findings(
    now: Sequence[Finding],
    before: Sequence[Finding],
    now_text: str,
    before_text: str,
) -> list[Finding]:
    """The findings a file has that its other copy doesn't.

    A line diff traces each unchanged line of the copy to its line now. A
    finding is old when the copy has the same rule and code at the same
    column of the traced line. Of the rest, a finding is still old when the
    copy has a match of the same rule and code that nothing took, because
    the code moved. Every other finding is new, so one more `dict` in a file
    of `dict`s marks only the line the edit wrote.

    Args:
        now: The file's findings now.
        before: Its findings in the other copy.
        now_text: The file's text now.
        before_text: The copy's text.

    Returns:
        The new findings, in the order of `now`.
    """
    traced = _traced_lines(before_text, now_text)
    unmatched = Counter(_Place.from_finding(f, f.line) for f in before)
    rest: list[Finding] = []
    for finding in now:
        place = _Place.from_finding(finding, traced.get(finding.line))
        if unmatched[place] > 0:
            unmatched[place] -= 1
            continue
        rest.append(finding)
    spare: Counter[_Code] = Counter()
    for place, left in unmatched.items():
        spare[place.code] += left
    new: list[Finding] = []
    for finding in rest:
        code = _Code.from_finding(finding)
        if spare[code] > 0:
            spare[code] -= 1
            continue
        new.append(finding)
    return new


def _traced_lines(before: str, now: str) -> dict[int, int]:
    """Trace each unchanged line of a file's other copy to its line now.

    Args:
        before: The copy's text.
        now: The file's text now.

    Returns:
        The copy's line for each unchanged line now, both counted from 1.
    """
    matcher = SequenceMatcher(
        None, before.splitlines(), now.splitlines(), autojunk=False
    )
    return {
        start_now + offset + 1: start_before + offset + 1
        for start_before, start_now, size in matcher.get_matching_blocks()
        for offset in range(size)
    }


def new_since(
    settings: Settings,
    rule_set: RuleSet,
    commit: str,
    findings: Iterable[Finding],
) -> list[Finding]:
    """The findings that a commit's copies of their files don't have.

    Each file that holds one of the findings is read as the commit has it
    and scanned with the same rules, all copies in one run.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        commit: The commit to compare with.
        findings: The findings to sort, from a scan of the repo.

    Returns:
        The new ones, in the order given. A file the commit doesn't have
        counts all of its findings as new.

    Raises:
        ScanError: ast-grep failed.
    """
    given = list(findings)
    by_path: dict[str, list[Finding]] = defaultdict(list)
    for finding in given:
        by_path[finding.path].append(finding)
    copies = {
        path: text
        for path in by_path
        if (text := file_at(settings.root, commit, path)) is not None
    }
    before: dict[str, list[Finding]] = defaultdict(list)
    for finding in scan_copies(settings, rule_set, copies):
        before[finding.path].append(finding)
    new = {
        finding.key
        for path, now in by_path.items()
        for finding in new_findings(
            now, before[path], _read(settings.root / path), copies.get(path, "")
        )
    }
    return [finding for finding in given if finding.key in new]


def _read(path: Path) -> str:
    """A file's text as the scan read it.

    Args:
        path: The file.

    Returns:
        Its text.
    """
    return path.read_text(encoding=TEXT_ENCODING, errors="replace")
