"""Writing the files a repo commits, so everyone who clones it has them."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Final

from house_rules.constants import DIST_NAME, PACKAGE_NAME, TEXT_ENCODING
from house_rules.jsonio import Message, Plain, ToolError, decode, plain
from house_rules.serena.guard import ENABLED_FILE

PROJECT_FILE: Final[str] = ".serena/project.yml"
IGNORE_FILE: Final[str] = ".serena/.gitignore"
SKILL_FILE: Final[str] = ".claude/skills/serena-refactor/SKILL.md"
CLAUDE_SETTINGS: Final[str] = ".claude/settings.json"
_NAME_SLOT: Final[str] = "{project_name}"
_HOOKS: Final[str] = "hooks"
_EVENT: Final[str] = "PreToolUse"
GUARD_COMMAND: Final[str] = "serena guard"
REMIND_COMMAND: Final[str] = "serena remind"


@dataclass(frozen=True)
class Hook(Message):
    """One command Claude Code runs."""

    command: str
    timeout: int = 10
    type: str = "command"


@dataclass(frozen=True)
class HookGroup(Message):
    """The commands for one set of tools."""

    matcher: str
    hooks: tuple[Hook, ...]


@dataclass(frozen=True)
class Written:
    """What happened to one shared file.

    Attributes:
        path: The file, from the repo's root.
        outcome: What was done, for the person running the command.
    """

    path: str
    outcome: str


def hook_command(name: str) -> str:
    """The settings line that runs one of the hooks.

    It costs nothing in a checkout without the setup, and it never blocks by
    failing: a hook refuses a call through what it prints.

    Args:
        name: The command, such as `serena guard`.

    Returns:
        The shell command.
    """
    root = '"$CLAUDE_PROJECT_DIR"'
    return (
        f"[ ! -f {root}/{ENABLED_FILE} ] || "
        f"{root}/.venv/bin/{DIST_NAME} {name} || true"
    )


HOOKS: Final[tuple[HookGroup, ...]] = (
    HookGroup("", (Hook(hook_command(REMIND_COMMAND)),)),
    HookGroup("Edit|Write|MultiEdit|Bash", (Hook(hook_command(GUARD_COMMAND)),)),
)


def shipped(name: str) -> str:
    """A template's text.

    Args:
        name: Its file name.

    Returns:
        The text.
    """
    folder = files(PACKAGE_NAME) / "serena" / "templates"
    return (folder / name).read_text(encoding=TEXT_ENCODING)


def write_shared(root: Path, *, update: bool) -> tuple[Written, ...]:
    """Write the shared files that are missing.

    Args:
        root: The repo's root.
        update: Whether to replace the skill with the shipped one.

    Returns:
        What happened to each file.

    Raises:
        ToolError: `.claude/settings.json` has a shape this can't add to.
    """
    # Read first: a settings file it can't add to should stop the rest.
    settings = with_hooks(_text(root / CLAUDE_SETTINGS))
    project = shipped("project.yml").replace(_NAME_SLOT, root.name)
    return (
        _write_missing(root, PROJECT_FILE, project),
        _write_ignore(root),
        _write_skill(root, update=update),
        _write(root, CLAUDE_SETTINGS, settings),
    )


def with_hooks(settings: str) -> str:
    """Claude Code's settings with both hooks in them.

    Args:
        settings: The text of `.claude/settings.json`, empty when missing.

    Returns:
        The new text, or the same text when both are there.

    Raises:
        ToolError: The file isn't an object, or its hooks aren't lists.
    """
    missing = [
        group
        for group, name in zip(HOOKS, (REMIND_COMMAND, GUARD_COMMAND), strict=True)
        if name not in settings
    ]
    if not missing:
        return settings
    document = decode(settings or "{}")
    hooks = document.at(_HOOKS)
    groups = hooks.at(_EVENT)
    fits = (
        document.is_object
        and (hooks.is_empty or hooks.is_object)
        and (groups.is_empty or groups.is_list)
    )
    if not fits:
        raise ToolError(f"{CLAUDE_SETTINGS} doesn't have the shape Claude Code reads")
    events: dict[str, Plain] = {**hooks.named()}
    events[_EVENT] = (*groups.each(), *missing)
    merged = plain({**document.named(), _HOOKS: events})
    return json.dumps(merged, indent=2, ensure_ascii=False) + "\n"


def _write_ignore(root: Path) -> Written:
    """Keep each person's own Serena files out of git.

    Serena writes a `.gitignore` of its own that lists fewer files, so a file that
    exists gains the lines it lacks. A repo shares one of them with `!`, such as
    `!/memories`.

    Args:
        root: The repo's root.

    Returns:
        What happened.
    """
    text = _text(root / IGNORE_FILE)
    template = shipped("gitignore")
    if not text:
        return _write(root, IGNORE_FILE, template)
    present = {line.removeprefix("!") for line in text.splitlines()}
    missing = [
        line
        for line in template.splitlines()
        if line.startswith("/") and line not in present
    ]
    if not missing:
        return Written(IGNORE_FILE, "kept as it is")
    return _write(root, IGNORE_FILE, "\n".join([text.rstrip(), *missing]) + "\n")


def _write_skill(root: Path, *, update: bool) -> Written:
    """Write the skill, or say that the repo's copy differs.

    Args:
        root: The repo's root.
        update: Whether to replace a copy that differs.

    Returns:
        What happened.
    """
    skill = shipped("SKILL.md")
    text = _text(root / SKILL_FILE)
    if text and text != skill and not update:
        return Written(SKILL_FILE, "differs from the shipped one; --update replaces it")
    return _write(root, SKILL_FILE, skill)


def _write_missing(root: Path, relative: str, text: str) -> Written:
    """Write a file unless the repo has it.

    Args:
        root: The repo's root.
        relative: The file, from the root.
        text: Its text.

    Returns:
        What happened.
    """
    if (root / relative).is_file():
        return Written(relative, "kept as it is")
    return _write(root, relative, text)


def _write(root: Path, relative: str, text: str) -> Written:
    """Write a file if that changes it.

    Args:
        root: The repo's root.
        relative: The file, from the root.
        text: Its new text.

    Returns:
        What happened.
    """
    path = root / relative
    if _text(path) == text:
        return Written(relative, "up to date")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=TEXT_ENCODING)
    return Written(relative, "written")


def _text(path: Path) -> str:
    """A file's text.

    Args:
        path: The file.

    Returns:
        Its text, or "" when it doesn't exist.
    """
    return path.read_text(encoding=TEXT_ENCODING) if path.is_file() else ""
