"""The two Claude Code hooks that keep Python work on Serena.

- `refusal` blocks an edit of an existing Python file that goes around Serena.
- `is_about_python` decides whether Serena's own reminder should hear of a call.
  That reminder counts every `cat` and `awk` as reading code, whatever the file
  is, so a log or a settings file would set it off.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.constants import PYTHON_SUFFIX
from house_rules.jsonio import Message, decode
from house_rules.serena.shell import invocations

ENABLED_FILE: Final[str] = ".serena/enabled"
PROJECT_VARIABLE: Final[str] = "CLAUDE_PROJECT_DIR"
BASH: Final[str] = "Bash"
READ: Final[str] = "Read"
GREP: Final[str] = "Grep"
SERENA_TOOLS: Final[str] = "mcp__serena__"
#: Folders whose Python isn't this checkout's code. A worktree's Serena may serve
#: the main checkout, so an agent there edits with its own tools.
_LEFT_ALONE: Final[tuple[str, ...]] = (".claude/worktrees", ".venv")
_REASON: Final[str] = (
    "{file} is existing Python code: change it through Serena (serena-refactor "
    "skill). Use s.edit.replace_content for a few lines, s.edit.replace_symbol_body "
    "for a whole function, s.edit.insert_after_symbol to add one, "
    "s.lsp.rename_symbol to rename. If Serena is down, tell the user; only they "
    "turn this off (delete .serena/enabled)."
)


@dataclass(frozen=True)
class ToolCall:
    """A tool call Claude Code is about to make.

    Attributes:
        tool: The tool's name.
        root: The project's root.
        cwd: The folder the call runs in.
        file_path: The file it names, or "".
        command: The shell command, or "".
        search_path: Where a search looks, or "".
    """

    tool: str
    root: Path
    cwd: Path
    file_path: str = ""
    command: str = ""
    search_path: str = ""

    @classmethod
    def read(cls, payload: str) -> ToolCall:
        """Read the hook's input.

        Args:
            payload: The JSON on stdin.

        Returns:
            The call.

        Raises:
            ToolError: The input isn't JSON.
        """
        call = decode(payload)
        given = call.at("tool_input")
        cwd = Path(call.at("cwd").text(default=str(Path.cwd())))
        return cls(
            tool=call.at("tool_name").text(default=""),
            root=Path(os.environ.get(PROJECT_VARIABLE) or cwd).resolve(),
            cwd=cwd,
            file_path=given.at("file_path").text(default=""),
            command=given.at("command").text(default=""),
            search_path=given.at("path").text(default=""),
        )

    @property
    def is_on(self) -> bool:
        """Whether this checkout's setup has turned the hooks on.

        Returns:
            True when `.serena/enabled` exists.
        """
        return (self.root / ENABLED_FILE).is_file()

    def edited_files(self) -> tuple[Path, ...]:
        """The existing Python files of this project that the call would change.

        Returns:
            Their paths from the root.
        """
        named = (
            [path for run in invocations(self.command) for path in run.edited_python()]
            if self.tool == BASH
            else [self.file_path]
        )
        full = [(self.cwd / path).resolve() for path in named if path]
        inside = [
            path.relative_to(self.root)
            for path in full
            if path.suffix == PYTHON_SUFFIX
            and path.is_file()
            and path.is_relative_to(self.root)
        ]
        return tuple(
            path
            for path in inside
            if not any(path.is_relative_to(folder) for folder in _LEFT_ALONE)
        )

    def is_about_python(self) -> bool:
        """Whether Serena's reminder should hear of the call.

        Returns:
            True for a Serena call, which resets its count, and for a read or a
            search that may touch Python.
        """
        if self.tool.startswith(SERENA_TOOLS):
            return True
        if self.tool == BASH:
            return any(run.reads_python() for run in invocations(self.command))
        if self.tool == READ:
            return self.file_path.endswith(PYTHON_SUFFIX)
        if self.tool == GREP:
            return Path(self.search_path).suffix in ("", PYTHON_SUFFIX)
        return False


@dataclass(frozen=True)
class Refusal(Message):
    """The hook's answer when it blocks a call.

    Attributes:
        permission_decision_reason: What the agent is told.
        hook_event_name: The hook's event.
        permission_decision: The answer.
    """

    permission_decision_reason: str
    hook_event_name: str = "PreToolUse"
    permission_decision: str = "deny"


@dataclass(frozen=True)
class HookAnswer(Message):
    """What the hook prints.

    Attributes:
        hook_specific_output: The decision.
    """

    hook_specific_output: Refusal


def refusal(call: ToolCall) -> HookAnswer | None:
    """Block a call that edits existing Python without Serena.

    Args:
        call: The call.

    Returns:
        The answer to print, or None to let the call go ahead.
    """
    edited: tuple[Path, ...] = call.edited_files() if call.is_on else ()
    if not edited:
        return None
    return HookAnswer(Refusal(_REASON.format(file=edited[0].as_posix())))
