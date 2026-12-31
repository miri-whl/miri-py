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
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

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
    PYTHON_SUFFIX,
    SCAN_EXIT_CODES,
    SGCONFIG_FILE,
    TEXT_ENCODING,
    MatchKey,
)
from house_rules.jsonio import Node, ToolError, decode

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


class ScanError(Exception):
    """ast-grep is missing, failed, or wrote something the runner can't read."""


@dataclass(frozen=True)
class FindingKey:
    """A finding's identity across two scans of the same text.

    Attributes:
        rule_id: The rule that matched.
        path: The file.
        line: The first line of the match.
        column: The first column of the match.
        end_line: The last line of the match.
        end_column: The column after the match.
    """

    rule_id: str
    path: str
    line: int
    column: int
    end_line: int
    end_column: int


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
        return FindingKey(
            self.rule_id,
            self.path,
            self.line,
            self.column,
            self.end_line,
            self.end_column,
        )

    def counts_in(self, settings: Settings) -> bool:
        """Whether the finding counts toward a repo's ceiling.

        Args:
            settings: The repo's settings.

        Returns:
            False when an `[exempt]` entry leaves it out.
        """
        return not settings.is_exempt(self.rule_id, self.path)


@dataclass(frozen=True)
class AstGrepRun:
    """What one run of ast-grep gave.

    Attributes:
        findings: The matches.
        files: Every file it scanned.
    """

    findings: tuple[Finding, ...] = ()
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class Area:
    """The files a scan covers.

    Attributes:
        cwd: The folder it runs in; the other two are relative to it.
        targets: The files or folders to scan.
        exclude: Globs whose files it skips. A glob doesn't drop a file named
            in `targets`, only files found inside a folder.
    """

    cwd: Path
    targets: Sequence[str]
    exclude: Sequence[str] = ()

    @classmethod
    def from_settings(cls, settings: Settings) -> Area:
        """The files a repo's settings name.

        Args:
            settings: The repo's settings.

        Returns:
            The area `check` scans.
        """
        return cls(settings.root, settings.paths, settings.exclude)

    def arguments(self) -> list[str]:
        """The area as ast-grep's arguments.

        Returns:
            The globs, then the targets.
        """
        return [*(f"--globs=!{glob}" for glob in self.exclude), *self.targets]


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


def run_ast_grep(rule_set: RuleSet, area: Area) -> AstGrepRun:
    """Scan files with every rule that is on.

    Args:
        rule_set: The rules.
        area: The files.

    Returns:
        The findings, and every file ast-grep scanned.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    if not area.targets:
        return AstGrepRun()
    with tempfile.TemporaryDirectory() as folder:
        config = write_sgconfig(Path(folder), rule_set.scan_dirs)
        off = [f"--off={rule_id}" for rule_id in sorted(rule_set.off)]
        ran = _run([f"--config={config}", *off], area)
    if rule_set.complexity is None:
        return ran
    measured = _measured(area.cwd, ran.findings, rule_set.complexity)
    return replace(ran, findings=measured)


def run_patterns(patterns: Path, area: Area) -> tuple[Finding, ...]:
    """Scan files with one file of patterns, and none of the repo's rules.

    Args:
        patterns: The YAML file, which can hold several patterns.
        area: The files.

    Returns:
        The matches, each with its pattern's id as the rule.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    if not area.targets:
        return ()
    return _run([f"--rule={patterns}"], area).findings


def _run(rules: Sequence[str], area: Area) -> AstGrepRun:
    """Run an ast-grep scan.

    Args:
        rules: The arguments that name the rules.
        area: The files.

    Returns:
        The matches, and the files it read.

    Raises:
        ScanError: ast-grep failed, or its output didn't read.
    """
    ran = subprocess.run(  # noqa: S603 - our ast-grep, our arguments
        [ast_grep_binary(), *_SCAN_ARGS, *rules, *area.arguments()],
        cwd=area.cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if ran.returncode not in SCAN_EXIT_CODES:
        tail = ran.stderr.strip().splitlines()[-_STDERR_TAIL:]
        raise ScanError(f"{AST_GREP} failed ({ran.returncode}):\n" + "\n".join(tail))
    try:
        matches = decode(ran.stdout or "[]")
    except ToolError as error:
        raise ScanError(
            f"{AST_GREP} wrote JSON the runner can't read: {error}"
        ) from error
    if not matches.is_list:
        raise ScanError(f"{AST_GREP} wrote JSON that is not a list")
    return AstGrepRun(
        findings=tuple(_finding(match) for match in matches.each()),
        files=_scanned_files(ran.stderr),
    )


def _measured(
    cwd: Path, findings: Iterable[Finding], limit: int
) -> tuple[Finding, ...]:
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
        if not size.is_above(limit):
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
    return tuple(kept)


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


def _scanned_files(stderr: str) -> tuple[str, ...]:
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
    return tuple(files)


def _relative(path: str) -> str:
    """Write a path as ast-grep reports it, without a leading `./`.

    Args:
        path: The path.

    Returns:
        The same path, in the form the settings' globs match.
    """
    return path.removeprefix(_DOT_PREFIX)


def _finding(match: Node) -> Finding:
    """Read one match from ast-grep's JSON.

    Args:
        match: The match.

    Returns:
        The finding.

    Raises:
        ScanError: The match lacks a field the runner reads.
    """
    if not match.is_object:
        raise ScanError(f"{AST_GREP} wrote a match that is not an object")
    start = match.at(MatchKey.RANGE, MatchKey.START)
    end = match.at(MatchKey.RANGE, MatchKey.END)
    try:
        return Finding(
            rule_id=match.at(MatchKey.RULE_ID).text(),
            path=_relative(match.at(MatchKey.FILE).text()),
            line=start.at(MatchKey.LINE).number() + 1,
            column=start.at(MatchKey.COLUMN).number() + 1,
            end_line=end.at(MatchKey.LINE).number() + 1,
            end_column=end.at(MatchKey.COLUMN).number() + 1,
            message=match.at(MatchKey.MESSAGE).text(default=""),
            severity=match.at(MatchKey.SEVERITY).text(default=DEFAULT_SEVERITY),
            text=match.at(MatchKey.TEXT).text(default=""),
        )
    except ToolError as error:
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
    quoted = _quoted_lines(text) if path.endswith(PYTHON_SUFFIX) else frozenset()
    for number, line in enumerate(text.splitlines(), start=1):
        comment = _IGNORE_COMMENT.search(line)
        if comment is None or _NAMES_A_RULE.match(comment["tail"]):
            continue
        if number in quoted:
            continue
        found.append(BareIgnore(path=path, line=number, text=line.strip()))
    return found


def _quoted_lines(text: str) -> frozenset[int]:
    """The lines of a Python file where only a string names the ignore comment.

    A docstring that explains the comment hides nothing, so it isn't one.

    Args:
        text: The file's text.

    Returns:
        Those lines, from 1; none when Python can't read the file.
    """
    named: set[int] = set()
    commented: set[int] = set()
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if IGNORE_TOKEN not in token.string:
                continue
            held = commented if token.type == tokenize.COMMENT else named
            held.update(range(token.start[0], token.end[0] + 1))
    except (SyntaxError, tokenize.TokenError):
        return frozenset()
    return frozenset(named - commented)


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
    ran = run_ast_grep(rule_set, Area.from_settings(settings))
    marked = _marked_files(settings.root, ran.files)
    bare = [
        ignore for path, text in marked.items() for ignore in bare_ignores(path, text)
    ]
    hidden = _hidden_findings(rule_set, marked, {f.key for f in ran.findings})
    return ScanResult(
        findings=tuple(_counted(settings, ran.findings)),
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
    ran = run_ast_grep(rule_set, Area(cwd, (path,)))
    return FileScan(
        findings=tuple(_counted(settings, ran.findings)),
        scanned=_relative(path) in ran.files,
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
        ran = run_ast_grep(rule_set, Area(copies, sorted(texts)))
    return _counted(settings, ran.findings)


def _counted(settings: Settings, findings: Iterable[Finding]) -> list[Finding]:
    """Leave out the findings the settings exempt.

    Args:
        settings: The repo's settings.
        findings: The findings.

    Returns:
        Those no `[exempt]` entry matches.
    """
    return [finding for finding in findings if finding.counts_in(settings)]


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
        ran = run_ast_grep(rule_set, Area(shadow, sorted(marked)))
    return [finding for finding in ran.findings if finding.key not in reported]
