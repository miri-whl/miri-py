"""The Claude Code hooks: hold the rules while an agent edits a repo.

`hook edit` runs after each Edit or Write (PostToolUse). It scans the edited
file as it is and as HEAD has it, with the same rules, and blocks only when a
rule's count rose, so an edit to a file with old findings is not blocked for
findings it didn't add.

`hook stop` runs when the agent ends its turn (Stop). If a file under the
configured paths differs from HEAD, it runs `check` and then the repo's
`stop-also` commands. It blocks once; when the agent is already continuing
because of this hook, it reports and lets the turn end, so a ceiling the
agent can't meet never traps it.

Exit 2 hands the message on stderr back to the agent. Both hooks exit 0 on
anything they can't judge: a hook that fails on its own bugs blocks work for
no reason.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import tempfile
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.catalog import RuleSet, load_rule_set
from house_rules.check import bare_problem, evaluate
from house_rules.config import Settings, find_root, load_settings
from house_rules.constants import (
    EXIT_OK,
    HOOK_BLOCK,
    STOP_TAIL_LINES,
    TEXT_ENCODING,
    HookMode,
    PayloadKey,
)
from house_rules.scan import Finding, scan_file, scan_repo

_GIT: Final[str] = "git"
_HEAD_PREFIX: Final[str] = "HEAD:./"
_CHANGED: Final[tuple[str, ...]] = ("diff", "--name-only", "--relative", "HEAD", "--")
_UNTRACKED: Final[tuple[str, ...]] = (
    "ls-files",
    "--others",
    "--exclude-standard",
    "--",
)
_NOT_TWICE: Final[str] = "(Not blocking twice.)"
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
        payload = json.loads(text or "{}")
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    cwd = payload.get(PayloadKey.CWD)
    tool_input = payload.get(PayloadKey.TOOL_INPUT)
    file_path = (
        tool_input.get(PayloadKey.FILE_PATH) if isinstance(tool_input, dict) else None
    )
    return HookInput(
        cwd=Path(cwd) if isinstance(cwd, str) and cwd else fallback_cwd,
        file_path=Path(file_path) if isinstance(file_path, str) else None,
        stop_hook_active=bool(payload.get(PayloadKey.STOP_HOOK_ACTIVE)),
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
    """Block an edit that raised a rule's count in the edited file.

    Args:
        hook_input: The hook's input.

    Returns:
        Exit 2 with each risen rule's new findings, else exit 0.
    """
    if hook_input.file_path is None:
        return HookOutcome()
    root = find_root(hook_input.cwd)
    settings = load_settings(root)
    rule_set = load_rule_set(settings)
    path = (hook_input.cwd / hook_input.file_path).resolve()
    if not rule_set.active or not path.is_file():
        return HookOutcome()
    try:
        relative = path.relative_to(root.resolve()).as_posix()
    except ValueError:
        return HookOutcome()
    if not settings.is_scanned(relative):
        return HookOutcome()
    now = scan_file(settings, rule_set, root, relative)
    before = _scan_head(settings, rule_set, relative)
    report = _risen(relative, now, before)
    if not report:
        return HookOutcome()
    return HookOutcome(code=HOOK_BLOCK, stderr="\n".join([*report, _EDIT_ADVICE]))


def _scan_head(settings: Settings, rule_set: RuleSet, relative: str) -> list[Finding]:
    """Scan HEAD's copy of a file with the same rules.

    The copy goes under the same relative path in a temporary folder, so a
    local rule's path globs match it as they match the file.

    Args:
        settings: The repo's settings.
        rule_set: The rules.
        relative: The file, relative to the repo root.

    Returns:
        Its findings at HEAD; none for a file HEAD doesn't have.
    """
    text = _at_head(settings.root, relative)
    if text is None:
        return []
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_text(text, encoding=TEXT_ENCODING)
        return scan_file(settings, rule_set, Path(folder), relative)


def _at_head(root: Path, relative: str) -> str | None:
    """The file as HEAD has it.

    Args:
        root: The repo root.
        relative: The file, relative to the root.

    Returns:
        Its text at HEAD, or None for a file HEAD doesn't have.
    """
    shown = _git(root, ("show", f"{_HEAD_PREFIX}{relative}"))
    return shown.stdout if shown.returncode == EXIT_OK else None


def _risen(
    relative: str, now: Sequence[Finding], before: Sequence[Finding]
) -> list[str]:
    """Report each rule whose count rose, with its new findings.

    A finding is new when HEAD's copy has fewer matches of the same rule and
    the same code; when the code moved, every finding of the rule is listed.

    Args:
        relative: The file, relative to the repo root.
        now: The file's findings now.
        before: Its findings at HEAD.

    Returns:
        The report's lines; empty when no count rose.
    """
    now_counts = Counter(finding.rule_id for finding in now)
    before_counts = Counter(finding.rule_id for finding in before)
    risen = sorted(
        rule for rule in now_counts if now_counts[rule] > before_counts[rule]
    )
    new = Counter((f.rule_id, f.text) for f in now)
    new.subtract(Counter((f.rule_id, f.text) for f in before))
    lines: list[str] = []
    for rule_id in risen:
        lines.append(
            f"{relative}: {rule_id} has {now_counts[rule_id]} findings in this "
            f"file, {before_counts[rule_id]} at HEAD."
        )
        listed = [f for f in now if f.rule_id == rule_id and new[(rule_id, f.text)] > 0]
        for finding in listed or [f for f in now if f.rule_id == rule_id]:
            lines.append(f"  line {finding.line}: {finding.message}")
    return lines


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

    Args:
        settings: The repo's settings.

    Returns:
        One block of text when the check failed, else nothing.
    """
    rule_set = load_rule_set(settings)
    report = evaluate(settings, rule_set, scan_repo(settings, rule_set))
    if report.ok:
        return []
    lines = [
        f"  {f.path}:{f.line}: [{f.rule_id}] {f.message}"
        for f in report.failing_findings()
    ]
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
        Their paths relative to the root, or None when git can't say.
    """
    changed = _git(root, _CHANGED)
    untracked = _git(root, _UNTRACKED)
    if changed.returncode != EXIT_OK or untracked.returncode != EXIT_OK:
        return None
    return [*changed.stdout.splitlines(), *untracked.stdout.splitlines()]


def _git(root: Path, arguments: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run a read-only git command in the repo.

    Args:
        root: The repo root.
        arguments: git's arguments.

    Returns:
        The finished process.
    """
    return subprocess.run(  # noqa: S603 - git with fixed, read-only arguments
        [_GIT, *arguments], cwd=root, capture_output=True, text=True, check=False
    )
