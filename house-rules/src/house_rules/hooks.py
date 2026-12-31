"""The Claude Code hooks: hold the rules while an agent edits a repo.

`hook edit` runs after each Edit or Write (PostToolUse). It scans the edited
file as it is and as HEAD has it, with the same rules, and blocks only when a
rule's count rose, or when the file holds more ignore comments that name no
rule than HEAD's copy, so an edit to a file with old findings is not blocked
for findings it didn't add. A tool that names no file, such as Serena's, is
judged by the files it has just written. In a repo with no commit yet it has nothing to
compare with, so it stays silent and leaves the file to `check`.

`hook stop` runs when the agent ends its turn (Stop). If a file under the
configured paths differs from HEAD, it runs `check` and then the repo's
`stop-also` commands. It lists only the findings of a failing rule that
HEAD's copies of their files lack, as `check --base HEAD` does. With no
commit yet, every file is new, so it runs them whenever `paths` holds a file,
and lists every finding. It blocks once; when the agent is already
continuing because of this hook, it reports and lets the turn end, so a
ceiling the agent can't meet never traps it.

Exit 2 hands the message on stderr back to the agent. Both hooks exit 0 on
anything they can't judge: a hook that fails on its own bugs blocks work for
no reason.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.catalog import RuleSet, load_rule_set
from house_rules.check import bare_problem, evaluate, with_base
from house_rules.config import Settings, find_root, load_settings
from house_rules.constants import (
    EXIT_OK,
    HOOK_BLOCK,
    JUST_EDITED_SECONDS,
    STOP_TAIL_LINES,
    TEXT_ENCODING,
    HookMode,
    PayloadKey,
)
from house_rules.history import (
    HEAD,
    commit_of,
    file_at,
    git,
    new_findings,
    new_since,
)
from house_rules.jsonio import ToolError, decode
from house_rules.scan import (
    BareIgnore,
    Finding,
    ScanError,
    bare_ignores,
    scan_copies,
    scan_file,
    scan_repo,
)

_CHANGED: Final[tuple[str, ...]] = ("diff", "--name-only", "--relative", HEAD, "--")
#: With no commit to differ from, every tracked file is a change.
_TRACKED: Final[tuple[str, ...]] = ("ls-files", "--cached", "--")
_UNTRACKED: Final[tuple[str, ...]] = (
    "ls-files",
    "--others",
    "--exclude-standard",
    "--",
)
_NOT_TWICE: Final[str] = "(Not blocking twice.)"
_NEW_ONLY: Final[str] = (
    f"(Only the findings new since {HEAD}; `house-rules check --all` lists "
    "every one.)"
)
_EDIT_ADVICE: Final[str] = (
    "Fix what this edit added, or mark a deliberate site with "
    "`# ast-grep-ignore: <rule id>`."
)


@dataclass(frozen=True)
class HookInput:
    """What the runner reads from Claude Code's JSON on stdin.

    Attributes:
        cwd: The session's working directory.
        file_path: The file an Edit or Write touched, if any.
        stop_hook_active: True when the agent is already continuing because
            a Stop hook blocked.
    """

    cwd: Path
    file_path: Path | None
    stop_hook_active: bool

    def edited(self, root: Path) -> list[str]:
        """The file the tool call names, if the repo has it.

        Args:
            root: The repo root.

        Returns:
            Its path relative to the root; none for a file outside it.
        """
        if self.file_path is None:
            return []
        path, top = (self.cwd / self.file_path).resolve(), root.resolve()
        if not path.is_file() or not path.is_relative_to(top):
            return []
        return [path.relative_to(top).as_posix()]


@dataclass(frozen=True)
class HookOutcome:
    """What a hook prints, and the code it exits with.

    Attributes:
        code: 0 to let the agent go on, 2 to hand stderr back to it.
        stderr: The message for the agent.
        stdout: JSON for Claude Code, such as a system message.
    """

    code: int = EXIT_OK
    stderr: str = ""
    stdout: str = ""


def read_input(text: str, fallback_cwd: Path) -> HookInput | None:
    """Read the hook's JSON.

    Args:
        text: Standard input.
        fallback_cwd: The working directory, for a payload that names none.

    Returns:
        The input, or None when it isn't a JSON object.
    """
    try:
        payload = decode(text or "{}")
    except ToolError:
        return None
    if not payload.is_object:
        return None
    cwd = payload.at(PayloadKey.CWD).text(default="")
    file_path = payload.at(PayloadKey.TOOL_INPUT, PayloadKey.FILE_PATH)
    return HookInput(
        cwd=Path(cwd) if cwd else fallback_cwd,
        file_path=Path(file_path.text()) if file_path.is_text else None,
        stop_hook_active=bool(payload.at(PayloadKey.STOP_HOOK_ACTIVE).value),
    )


def run_hook(mode: HookMode, text: str, fallback_cwd: Path) -> HookOutcome:
    """Run one hook, letting the agent go on if the hook itself fails.

    Args:
        mode: Which hook.
        text: Standard input.
        fallback_cwd: The working directory.

    Returns:
        What to print and the exit code.
    """
    hook_input = read_input(text, fallback_cwd)
    if hook_input is None:
        return HookOutcome()
    handler = edit if mode is HookMode.EDIT else stop
    try:
        return handler(hook_input)
    except Exception:  # noqa: BLE001 - a hook never blocks on its own bug
        return HookOutcome()


def edit(hook_input: HookInput) -> HookOutcome:
    """Block an edit that raised a rule's count, or added a bare ignore comment.

    Args:
        hook_input: The hook's input.

    Returns:
        Exit 2 with each risen rule's new findings and each new bare
        comment, else exit 0. With no commit to compare with, exit 0.
    """
    root = find_root(hook_input.cwd)
    settings = load_settings(root)
    rule_set = load_rule_set(settings)
    head = commit_of(root, HEAD)
    if not rule_set.active or head is None:
        return HookOutcome()
    report = [
        line
        for relative in _edited_files(root, hook_input)
        if settings.is_scanned(relative)
        for line in _added(settings, rule_set, head, relative)
    ]
    if not report:
        return HookOutcome()
    return HookOutcome(code=HOOK_BLOCK, stderr="\n".join([*report, _EDIT_ADVICE]))


def _edited_files(root: Path, hook_input: HookInput) -> list[str]:
    """The files the tool call edited.

    Edit and Write name theirs. A tool that edits through code, such as
    Serena's REPL, names none, so those are the files that differ from HEAD
    and were written just now.

    Args:
        root: The repo root.
        hook_input: The hook's input.

    Returns:
        Their paths relative to the root; none for a file outside it.
    """
    if hook_input.file_path is not None:
        return hook_input.edited(root)
    since = time.time() - JUST_EDITED_SECONDS
    return [
        relative
        for relative in _changed_files(root) or []
        if (root / relative).is_file() and (root / relative).stat().st_mtime >= since
    ]


def _added(
    settings: Settings, rule_set: RuleSet, head: str, relative: str
) -> list[str]:
    """What one file has now that HEAD's copy lacks.

    Args:
        settings: The repo's settings.
        rule_set: The rules that apply.
        head: The commit HEAD names.
        relative: The file, relative to the repo root.

    Returns:
        The report's lines; empty when the edit added nothing.
    """
    now = scan_file(settings, rule_set, settings.root, relative)
    now_text = (settings.root / relative).read_text(
        encoding=TEXT_ENCODING, errors="replace"
    )
    text = file_at(settings.root, head, relative)
    before = scan_copies(settings, rule_set, {relative: text}) if text else []
    report = _risen(relative, now.findings, before, now_text, text or "")
    if now.scanned:
        report += [
            bare_problem(ignore) for ignore in _new_bare(relative, now_text, text)
        ]
    return report


def _risen(
    relative: str,
    now: Sequence[Finding],
    before: Sequence[Finding],
    now_text: str,
    before_text: str,
) -> list[str]:
    """Report each rule whose count rose, with its new findings.

    `house_rules.history.new_findings` says which findings HEAD's copy
    doesn't have, as `check --base` does.

    Args:
        relative: The file, relative to the repo root.
        now: The file's findings now.
        before: Its findings at HEAD.
        now_text: The file's text now.
        before_text: Its text at HEAD; empty for a file HEAD doesn't have.

    Returns:
        The report's lines; empty when no count rose.
    """
    now_counts = Counter(finding.rule_id for finding in now)
    before_counts = Counter(finding.rule_id for finding in before)
    risen = sorted(
        rule for rule in now_counts if now_counts[rule] > before_counts[rule]
    )
    added = new_findings(now, before, now_text, before_text)
    lines: list[str] = []
    for rule_id in risen:
        lines.append(
            f"{relative}: {rule_id} has {now_counts[rule_id]} findings in this "
            f"file, {before_counts[rule_id]} at HEAD."
        )
        lines += [
            f"  line {f.line}: {f.message}" for f in added if f.rule_id == rule_id
        ]
    return lines


def _new_bare(relative: str, now: str, before: str | None) -> list[BareIgnore]:
    """The ignore comments naming no rule that HEAD's copy has fewer of.

    Args:
        relative: The file, relative to the repo root.
        now: The file's text now.
        before: Its text at HEAD; None for a file HEAD doesn't have.

    Returns:
        Each new bare comment; none when the file has no more than at HEAD.
    """
    current = bare_ignores(relative, now)
    earlier = bare_ignores(relative, before or "")
    if len(current) <= len(earlier):
        return []
    added = Counter(ignore.text for ignore in current)
    added.subtract(Counter(ignore.text for ignore in earlier))
    return [ignore for ignore in current if added[ignore.text] > 0]


def stop(hook_input: HookInput) -> HookOutcome:
    """Run `check` and the repo's extra commands at the end of a turn.

    Args:
        hook_input: The hook's input.

    Returns:
        Exit 2 the first time something fails, else exit 0 (with a system
        message when it is not blocking twice).
    """
    root = find_root(hook_input.cwd)
    settings = load_settings(root)
    changed = _changed_files(root)
    if not changed or not any(settings.is_scanned(path) for path in changed):
        return HookOutcome()
    failures = _check_failure(settings) + _command_failures(root, settings.stop_also)
    if not failures:
        return HookOutcome()
    message = "House rules failed:\n" + "\n".join(failures)
    if hook_input.stop_hook_active:
        system = {str(PayloadKey.SYSTEM_MESSAGE): f"{message}\n{_NOT_TWICE}"}
        return HookOutcome(stdout=json.dumps(system))
    return HookOutcome(code=HOOK_BLOCK, stderr=message)


def _check_failure(settings: Settings) -> list[str]:
    """Run `check`, and describe what failed.

    The failing rules' findings are compared with HEAD, as `check --base`
    compares them, so the list holds what the turn added. With no HEAD, or
    when the comparison can't be made, it holds them all.

    Args:
        settings: The repo's settings.

    Returns:
        One block of text when the check failed, else nothing.
    """
    rule_set = load_rule_set(settings)
    report = evaluate(settings, rule_set, scan_repo(settings, rule_set))
    if report.ok:
        return []
    head = commit_of(settings.root, HEAD)
    if head is not None and report.failing_findings():
        try:
            new = new_since(settings, rule_set, head, report.failing_findings())
        except ScanError:
            new = None
        if new is not None:
            report = with_base(report, HEAD, new)
    lines = [
        f"  {f.path}:{f.line}: [{f.rule_id}] {f.message}"
        for f in report.shown_findings()
    ]
    if report.base is not None:
        lines.append(f"  {_NEW_ONLY}")
    lines += [f"  {problem}" for problem in report.problems]
    lines += [f"  {bare_problem(ignore)}" for ignore in report.bare_ignores]
    return ["house-rules check:\n" + "\n".join(lines)]


def _command_failures(root: Path, commands: Iterable[str]) -> list[str]:
    """Run the repo's `stop-also` commands.

    A command that can't start is one the hook can't judge, so it is
    skipped.

    Args:
        root: The repo root, where they run.
        commands: The commands, as shell-style strings.

    Returns:
        The last lines of each failing command's output, under its name.
    """
    failures: list[str] = []
    for command in commands:
        try:
            ran = subprocess.run(  # noqa: S603 - the repo's own configured command
                shlex.split(command),
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            continue
        if ran.returncode == EXIT_OK:
            continue
        tail = (ran.stderr or ran.stdout).strip().splitlines()[-STOP_TAIL_LINES:]
        failures.append(f"{command}:\n  " + "\n  ".join(tail))
    return failures


def _changed_files(root: Path) -> list[str] | None:
    """The files that differ from HEAD, new untracked files included.

    Args:
        root: The repo root.

    Returns:
        Their paths relative to the root, or None when git can't say. With
        no commit yet, every file git tracks or could track.
    """
    changed = git(root, _CHANGED if commit_of(root, HEAD) else _TRACKED)
    untracked = git(root, _UNTRACKED)
    if changed.returncode != EXIT_OK or untracked.returncode != EXIT_OK:
        return None
    return [*changed.stdout.splitlines(), *untracked.stdout.splitlines()]
