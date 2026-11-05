#!/usr/bin/env python3
"""Launch `miri mcp` with the interpreter that has miri installed.

An MCP server is configured once and started in every project the user
opens, so the command cannot name one project's virtualenv. This finds
the project's interpreter at startup and replaces itself with the real
server, keeping the stdio transport intact — the host talks to `miri
mcp` directly, not through a relay.

Resolution matches `hooks/miri_trigger.py`; the two are separate host
entry points, launched by different mechanisms, so each stands alone.

Standard library only: it runs under whatever ``python3`` the host has.
"""

from __future__ import annotations

import os
import shutil
import sys
from itertools import product
from pathlib import Path
from typing import Final

_PROJECT_ENV: Final[str] = "CLAUDE_PROJECT_DIR"
_VENV_DIRECTORIES: Final[tuple[str, ...]] = (".venv", "venv")
_BIN_DIRECTORIES: Final[tuple[str, ...]] = ("bin", "Scripts")
_CONSOLE_SCRIPT: Final[str] = "miri"
_CONSOLE_SCRIPT_NAMES: Final[tuple[str, ...]] = ("miri", "miri.exe")
_SERVE: Final[str] = "mcp"

#: What to exit with when this project has no miri. The host reports a
#: server that could not start; there is no quieter option for MCP, and
#: a wrong answer would be worse than a visible absence.
_NO_MIRI_EXIT: Final[int] = 1


def _server_command() -> list[str] | None:
    """The argv that serves MIRI metadata for this project.

    Returns:
        The full argv, or None when this project has no miri.
    """
    declared = os.environ.get(_PROJECT_ENV, "")
    root = Path(declared).resolve() if declared else Path.cwd()
    layouts = product(_VENV_DIRECTORIES, _BIN_DIRECTORIES, _CONSOLE_SCRIPT_NAMES)
    for venv, bindir, name in layouts:
        candidate = root / venv / bindir / name
        if candidate.exists():
            return [str(candidate), _SERVE]
    console = shutil.which(_CONSOLE_SCRIPT)
    return [console, _SERVE] if console is not None else None


def main() -> int:
    """Replace this process with the MIRI MCP server.

    Returns:
        Non-zero when no miri is installed; otherwise never returns.
    """
    command = _server_command()
    if command is None:
        print(
            "miri: no miri installed in this project. miri-py is not on "
            "PyPI during incubation, so install it from the repository "
            "(see docs/install.md) to serve package metadata.",
            file=sys.stderr,
        )
        return _NO_MIRI_EXIT
    # Replace this process rather than spawning a child: the host talks
    # to the server over this exact stdio pair, and a relay in the
    # middle would have to forward it byte for byte with nothing gained.
    # The argv is built here from a resolved path, never from input.
    os.execv(command[0], command)  # noqa: S606


if __name__ == "__main__":
    raise SystemExit(main())
