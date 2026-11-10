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

import json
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

#: What to exit with when this project has no miri AND the absence
#: could not be served. Exiting was the only behaviour, and the host
#: reports it as "failed to connect", which reads the same as a crash:
#: a reporter lost fifteen minutes to it with nothing saying what to
#: do (reported as C6).
_NO_MIRI_EXIT: Final[int] = 1

#: The MCP revision this stub answers `initialize` with. Echoing the
#: client's own value is what the specification asks of a server that
#: supports it, and this stub supports nothing else.
_PROTOCOL_FALLBACK: Final[str] = "2025-06-18"

#: What a reader is told, through the one channel a host shows them.
#: stderr from a server that failed to start is not that channel.
#: No index install is named on purpose. The name is unregistered on
#: PyPI during incubation, so telling a reader to install it from an
#: index would point them at a package nobody here controls. A test
#: enforces that across the tree, and it caught this very string.
_ABSENCE: Final[str] = (
    "miri is not installed in this project, so no package metadata can "
    "be served here. Install it into this project's virtualenv from the "
    "repository (see docs/install.md in the miri-py checkout) and "
    "restart, or add it to this project's development dependencies the "
    "same way. Until then, read packages from their source as usual."
)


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


def _reply(message: dict[str, object], payload: dict[str, object]) -> None:
    """Answer one JSON-RPC request on stdout.

    Args:
        message: The request being answered.
        payload: The `result` to send.
    """
    sys.stdout.write(
        json.dumps({"jsonrpc": "2.0", "id": message.get("id"), "result": payload})
        + "\n"
    )
    sys.stdout.flush()


def _serve_absence() -> int:
    """Connect, and say why there is nothing to serve.

    A server that exits is reported by the host as a connection
    failure, which is what a crashed server looks like too, so the
    reader learns nothing and the cause is invisible (reported as C6).
    This connects, declares no tools, and puts the reason in
    `instructions`, which is the field a host shows its agent.

    Returns:
        Zero once the host closes the stream.
    """
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict) or message.get("id") is None:
            # A notification. Nothing to answer, and answering one is
            # a protocol error rather than a courtesy.
            continue
        method = message.get("method")
        if method == "initialize":
            requested = message.get("params")
            version = _PROTOCOL_FALLBACK
            if isinstance(requested, dict):
                asked = requested.get("protocolVersion")
                version = asked if isinstance(asked, str) else version
            _reply(
                message,
                {
                    "protocolVersion": version,
                    "capabilities": {},
                    "serverInfo": {"name": "miri", "version": "unavailable"},
                    "instructions": _ABSENCE,
                },
            )
            continue
        if method == "tools/list":
            _reply(message, {"tools": []})
            continue
        _reply(message, {"content": [{"type": "text", "text": _ABSENCE}]})
    return 0


def main() -> int:
    """Replace this process with the MIRI MCP server.

    Returns:
        Zero when the absence was served; non-zero when it could not
        be. Otherwise never returns.
    """
    command = _server_command()
    if command is None:
        print(f"miri: {_ABSENCE}", file=sys.stderr)
        try:
            return _serve_absence()
        except OSError:
            # No usable stdio. Exiting is all that is left, and the
            # host will report it the old way.
            return _NO_MIRI_EXIT
    # Replace this process rather than spawning a child: the host talks
    # to the server over this exact stdio pair, and a relay in the
    # middle would have to forward it byte for byte with nothing gained.
    # The argv is built here from a resolved path, never from input.
    os.execv(command[0], command)  # noqa: S606


if __name__ == "__main__":
    raise SystemExit(main())
