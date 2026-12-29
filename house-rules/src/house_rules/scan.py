"""Running ast-grep over a repo with its rules.

ast-grep reads one sgconfig.yml and can't merge two, so every scan writes a
temporary one that lists the shipped `rules/` folder and each repo-local
folder by absolute path. The scan runs from the repo root with repo-relative
paths, so a local rule's `files:` and `ignores:` globs mean what their author
expects.

ast-grep drops a finding under `# ast-grep-ignore` and says nothing of it.
The runner lists those findings too: it copies each file that holds the
comment with the comment's word replaced by one of the same length, scans
the copies, and keeps what the first scan didn't report.
"""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, TypeAlias

from house_rules.catalog import RuleSet
from house_rules.complexity import FunctionSize, functions
from house_rules.config import Settings
from house_rules.constants import (
    AST_GREP,
    COMPLEX_FUNCTION,
    CURRENT_DIR,
    DEFAULT_SEVERITY,
    IGNORE_NEUTRAL,
    IGNORE_TOKEN,
    INSPECT_FILE_PREFIX,
    INSPECT_FILE_SUFFIX,
    PATH_SEPARATOR,
    SCAN_EXIT_CODES,
    SGCONFIG_FILE,
    TEXT_ENCODING,
    MatchKey,
)

_SCAN_ARGS: Final[tuple[str, ...]] = (
    "scan",
    "--json=compact",
    "--inspect=entity",
    "--color=never",
)
_STDERR_TAIL: Final[int] = 8
#: A suppression comment, and what follows its word on the line.
_IGNORE_COMMENT: Final[re.Pattern[str]] = re.compile(
    rf"(?:#|//)\s*{IGNORE_TOKEN}(?P<tail>.*)$"
)
#: The tail of a comment that names at least one rule.
_NAMES_A_RULE: Final[re.Pattern[str]] = re.compile(r"\s*:\s*[\w.-]+")
_DOT_PREFIX: Final[str] = CURRENT_DIR + PATH_SEPARATOR

#: A finding's identity across two scans of the same text: rule, path, range.
FindingKey: TypeAlias = tuple[str, str, int, int, int, int]


class ScanError(Exception):
    """ast-grep is missing, failed, or wrote something the runner can't read."""


@dataclass(frozen=True)
class Finding:
    """One match ast-grep reported.

    Attributes:
        rule_id: The rule that matched.
        path: The file, relative to the folder the scan ran in.
        line: The first line of the match, from 1.
        column: The first column of the match, from 1.
        end_line: The last line of the match, from 1.
        end_column: The column after the match, from 1.
        message: The rule's message.
        severity: The rule's severity.
        text: The matched code.
    """

    rule_id: str
    path: str
    line: int
    column: int
    end_line: int
    end_column: int
    message: str
    severity: str
    text: str

    @property
    def key(self) -> FindingKey:
        """The finding's identity across two scans of the same text.

        Returns:
            Rule, path and range.
        """
        return (
            self.rule_id,
            self.path,
            self.line,
            self.column,
            self.end_line,
            self.end_column,
        )


@dataclass(frozen=True)
class BareIgnore:
    """A `# ast-grep-ignore` that names no rule, so hides every rule on its line.

    Attributes:
        path: The file, relative to the repo root.
        line: The comment's line, from 1.
        text: The line as written.
    """

    path: str
    line: int
    text: str


@dataclass(frozen=True)
class ScanResult:
    """What one scan of a repo found.

    Attributes:
        findings: The findings that count, exempt paths left out.
        suppressed: Findings an ignore comment hides: listed, not counted.
        bare_ignores: Ignore comments that name no rule.
    """

    findings: tuple[Finding, ...]
    suppressed: tuple[Finding, ...]
    bare_ignores: tuple[BareIgnore, ...]

    def counts(self) -> Counter[str]:
        """Count the findings that count, by rule.

        Returns:
            How many findings each rule has.
        """
        return Counter(finding.rule_id for finding in self.findings)


def write_sgconfig(folder: Path, rule_dirs: Iterable[Path], header: str = "") -> Path:
    """Write an sgconfig.yml that lists rule folders by absolute path.

    Each path is written as a JSON string, which YAML reads as a quoted
    scalar, so no YAML library is needed.

    Args:
        folder: Where to write it.
        rule_dirs: The rule folders.
        header: Comment lines to put first, each starting with `#`.

    Returns:
        The written file.
    """
    entries = [f"  - {json.dumps(str(path.resolve()))}" for path in rule_dirs]
    body = "\n".join(["ruleDirs:", *entries]) if entries else "ruleDirs: []"
    target = folder / SGCONFIG_FILE
    target.write_text(header + body + "\n", encoding=TEXT_ENCODING)
    return target


def ast_grep_binary() -> str:
    """Find the `ast-grep` command, preferring the one beside this Python.

    Returns:
        The command's path.

    Raises:
        ScanError: No `ast-grep` is installed.
    """
    search = os.pathsep.join(
        [str(Path(sys.executable).parent), os.environ.get("PATH", "")]
    )
    found = shutil.which(AST_GREP, path=search)
    if found is None:
        raise ScanError(f"`{AST_GREP}` is not installed; install house-rules again")
    return found


def run_ast_grep(
    rule_set: RuleSet,
    cwd: Path,
    targets: Sequence[str],
    exclude: Iterable[str] = (),
) -> tuple[list[Finding], list[str]]:
    """Scan paths with every rule that is on.

    Args:
        rule_set: The rules.
        cwd: The folder to run in; `targets` are relative to it.
        targets: The files or folders to scan.
        exclude: Globs whose files the scan skips. A glob doesn't drop a
            file named in `targets`, only files found inside a folder.

    Returns:
        The findings, and every file ast-grep scanned.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    if not targets:
        return [], []
    with tempfile.TemporaryDirectory() as folder:
        config = write_sgconfig(Path(folder), rule_set.scan_dirs)
        command = [
            ast_grep_binary(),
            *_SCAN_ARGS,
            f"--config={config}",
            *(f"--off={rule_id}" for rule_id in sorted(rule_set.off)),
            *(f"--globs=!{glob}" for glob in exclude),
            *targets,
        ]
        found, stderr = _matches(command, cwd)
    if rule_set.complexity is not None:
        found = _measured(cwd, found, rule_set.complexity)
    return found, _scanned_files(stderr)


def run_patterns(
    patterns: Path, cwd: Path, targets: Sequence[str], exclude: Iterable[str] = ()
) -> list[Finding]:
    """Scan paths with one file of patterns, and none of the repo's rules.

    Args:
        patterns: The YAML file, which can hold several patterns.
        cwd: The folder to run in; `targets` are relative to it.
        targets: The files or folders to scan.
        exclude: Globs whose files the scan skips.

    Returns:
        The matches, each with its pattern's id as the rule.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    if not targets:
        return []
    command = [
        ast_grep_binary(),
        *_SCAN_ARGS,
        f"--rule={patterns}",
        *(f"--globs=!{glob}" for glob in exclude),
        *targets,
    ]
    return _matches(command, cwd)[0]


def _matches(command: Sequence[str], cwd: Path) -> tuple[list[Finding], str]:
    """Run an ast-grep scan.

    Args:
        command: The command line.
        cwd: The folder to run in.

    Returns:
        The matches, and what it wrote to standard error.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    ran = subprocess.run(  # noqa: S603 - our ast-grep, our arguments
        command, cwd=cwd, capture_output=True, text=True, check=False
    )
    if ran.returncode not in SCAN_EXIT_CODES:
        tail = ran.stderr.strip().splitlines()[-_STDERR_TAIL:]
        raise ScanError(f"{AST_GREP} failed ({ran.returncode}):\n" + "\n".join(tail))
    try:
        matches = json.loads(ran.stdout or "[]")
    except ValueError as error:
        raise ScanError(
            f"{AST_GREP} wrote JSON the runner can't read: {error}"
        ) from error
    if not isinstance(matches, list):
        raise ScanError(f"{AST_GREP} wrote JSON that is not a list")
    return [_finding(match) for match in matches], ran.stderr


def _measured(cwd: Path, findings: Iterable[Finding], limit: int) -> list[Finding]:
    """Keep the functions above the repo's complexity, and every other finding.

    Args:
        cwd: The folder the scan ran in.
        findings: The findings, with every function in the scanned files.
        limit: The complexity.

    Returns:
        The findings, where a complex function is marked by its first line, so
        an edit further down doesn't make it a new finding.

    Raises:
        ScanError: Python can't parse a file, so its functions can't be counted.
    """
    kept: list[Finding] = []
    sizes: dict[str, dict[int, FunctionSize]] = {}
    for finding in findings:
        if finding.rule_id != COMPLEX_FUNCTION:
            kept.append(finding)
            continue
        if finding.path not in sizes:
            sizes[finding.path] = _function_sizes(cwd, finding.path)
        size = sizes[finding.path][finding.line]
        if size.complexity <= limit:
            continue
        first = finding.text.splitlines()[0]
        kept.append(
            replace(
                finding,
                end_line=finding.line,
                end_column=finding.column + len(first),
                message=f"{size.name} has a complexity of {size.complexity}, above "
                f"{limit}. Give its parts functions of their own.",
                text=first,
            )
        )
    return kept


def _function_sizes(cwd: Path, path: str) -> dict[int, FunctionSize]:
    """Measure a file's functions.

    Args:
        cwd: The folder the scan ran in.
        path: The file, relative to it.

    Returns:
        Each function, by its line.

    Raises:
        ScanError: Python can't parse the file.
    """
    try:
        module = ast.parse((cwd / path).read_bytes())
    except (SyntaxError, ValueError) as error:
        raise ScanError(
            f"{path}: this Python can't parse the file, so {COMPLEX_FUNCTION} can't "
            f"count its functions: {error}. Fix it, or add it to `exclude`."
        ) from error
    return {one.line: one for one in functions(module)}


def _scanned_files(stderr: str) -> list[str]:
    """Read the scanned files from `--inspect=entity`'s lines.

    Args:
        stderr: ast-grep's standard error.

    Returns:
        Each scanned file, relative to the folder the scan ran in. A file
        ast-grep skipped, such as an empty one, has no `language=` and is
        left out.
    """
    files: list[str] = []
    for line in stderr.splitlines():
        if not line.startswith(INSPECT_FILE_PREFIX):
            continue
        path, scanned, _ = line[len(INSPECT_FILE_PREFIX) :].rpartition(
            INSPECT_FILE_SUFFIX
        )
        if not scanned:
            continue
        files.append(_relative(path))
    return files


def _relative(path: str) -> str:
    """Write a path as ast-grep reports it, without a leading `./`.

    Args:
        path: The path.

    Returns:
        The same path, in the form the settings' globs match.
    """
    return path.removeprefix(_DOT_PREFIX)


def _finding(match: object) -> Finding:
    """Read one match from ast-grep's JSON.

    Args:
        match: The parsed match.

    Returns:
        The finding.

    Raises:
        ScanError: The match lacks a field the runner reads.
    """
    if not isinstance(match, dict):
        raise ScanError(f"{AST_GREP} wrote a match that is not an object")
    try:
        span = match[MatchKey.RANGE]
        start, end = span[MatchKey.START], span[MatchKey.END]
        return Finding(
            rule_id=str(match[MatchKey.RULE_ID]),
            path=_relative(str(match[MatchKey.FILE])),
            line=int(start[MatchKey.LINE]) + 1,
            column=int(start[MatchKey.COLUMN]) + 1,
            end_line=int(end[MatchKey.LINE]) + 1,
            end_column=int(end[MatchKey.COLUMN]) + 1,
            message=str(match.get(MatchKey.MESSAGE) or ""),
            severity=str(match.get(MatchKey.SEVERITY) or DEFAULT_SEVERITY),
            text=str(match.get(MatchKey.TEXT) or ""),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ScanError(
            f"{AST_GREP} wrote a match the runner can't read: {error}"
        ) from error


def bare_ignores(path: str, text: str) -> list[BareIgnore]:
    """Find the ignore comments in one file that name no rule.

    Args:
        path: The file, relative to the repo root.
        text: Its text.

    Returns:
        Each bare comment.
    """
    found: list[BareIgnore] = []
    for number, line in enumerate(text.splitlines(), start=1):
        comment = _IGNORE_COMMENT.search(line)
        if comment is None or _NAMES_A_RULE.match(comment["tail"]):
            continue
        found.append(BareIgnore(path=path, line=number, text=line.strip()))
    return found


def scan_repo(settings: Settings, rule_set: RuleSet) -> ScanResult:
    """Scan the configured paths, and sort the findings for counting.

    Args:
        settings: The repo's settings.
        rule_set: The rules.

    Returns:
        The findings that count, the ones an ignore comment hides, and the
        comments that name no rule; nothing when no rule is on.

    Raises:
        ScanError: ast-grep failed.
    """
    if not rule_set.active:
        return ScanResult(findings=(), suppressed=(), bare_ignores=())
    reported, files = run_ast_grep(
        rule_set, settings.root, settings.paths, settings.exclude
    )
    marked = _marked_files(settings.root, files)
    bare = [
        ignore for path, text in marked.items() for ignore in bare_ignores(path, text)
    ]
    hidden = _hidden_findings(rule_set, marked, {f.key for f in reported})
    return ScanResult(
        findings=tuple(_counted(settings, reported)),
        suppressed=tuple(_counted(settings, hidden)),
        bare_ignores=tuple(bare),
    )


@dataclass(frozen=True)
class FileScan:
    """What one scan of one file found, as the edit hook needs it.

    Attributes:
        findings: The file's findings that count, exempt paths left out.
        scanned: False when ast-grep skipped the file, such as one in a
            language no rule reads; `check` reads no ignore comment there.
    """

    findings: tuple[Finding, ...]
    scanned: bool


def scan_file(settings: Settings, rule_set: RuleSet, cwd: Path, path: str) -> FileScan:
    """Scan one file, as the edit hook needs, exempt paths left out.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        cwd: The folder that holds the file at `path`, the repo root.
        path: The file, relative to `cwd`.

    Returns:
        Its findings that count, and whether ast-grep read it.

    Raises:
        ScanError: ast-grep failed.
    """
    found, files = run_ast_grep(rule_set, cwd, [path])
    return FileScan(
        findings=tuple(_counted(settings, found)), scanned=_relative(path) in files
    )


def scan_copies(
    settings: Settings, rule_set: RuleSet, texts: Mapping[str, str]
) -> list[Finding]:
    """Scan other copies of repo files, such as a commit has them.

    Each copy goes under its own relative path in a temporary folder, so a
    local rule's path globs match it as they match the file, and all of
    them are scanned in one run.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        texts: Each copy's text, by its path relative to the repo root.

    Returns:
        The copies' findings that count, with the same relative paths.

    Raises:
        ScanError: ast-grep failed.
    """
    if not texts:
        return []
    with tempfile.TemporaryDirectory() as folder:
        copies = Path(folder)
        for path, text in texts.items():
            copy = copies / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text(text, encoding=TEXT_ENCODING)
        found, _ = run_ast_grep(rule_set, copies, sorted(texts))
    return _counted(settings, found)


def _counted(settings: Settings, findings: Iterable[Finding]) -> list[Finding]:
    """Leave out the findings the settings exempt.

    Args:
        settings: The repo's settings.
        findings: The findings.

    Returns:
        Those no `[exempt]` entry matches.
    """
    return [f for f in findings if not settings.is_exempt(f.rule_id, f.path)]


def _marked_files(root: Path, files: Iterable[str]) -> dict[str, str]:
    """Read the scanned files that hold an ignore comment.

    Args:
        root: The repo root.
        files: The scanned files, relative to it.

    Returns:
        Each such file's text, by path.
    """
    marked: dict[str, str] = {}
    for path in files:
        text = (root / path).read_text(encoding=TEXT_ENCODING, errors="replace")
        if IGNORE_TOKEN not in text:
            continue
        marked[path] = text
    return marked


def _hidden_findings(
    rule_set: RuleSet, marked: Mapping[str, str], reported: set[FindingKey]
) -> list[Finding]:
    """Find what the ignore comments hide, by scanning copies without them.

    Args:
        rule_set: The rules.
        marked: The text of each file that holds an ignore comment, by path.
        reported: The keys of the findings the real scan reported.

    Returns:
        The findings the copies have and the real files don't.
    """
    if not marked:
        return []
    with tempfile.TemporaryDirectory() as folder:
        shadow = Path(folder)
        for path, text in marked.items():
            copy = shadow / path
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text(
                text.replace(IGNORE_TOKEN, IGNORE_NEUTRAL), encoding=TEXT_ENCODING
            )
        found, _ = run_ast_grep(rule_set, shadow, sorted(marked))
    return [finding for finding in found if finding.key not in reported]
