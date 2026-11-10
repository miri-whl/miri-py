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

#: Where this plugin declares its own version, relative to this file.
#: The plugin and the miri it launches are installed separately, and a
#: host may serve a cached copy of the plugin indefinitely: one
#: reporter ran version 0.7.1 for seven weeks against a 0.10.7
#: checkout, so two releases of fixes aimed at the plugin never
#: reached them and nothing said why (reported as C19).
_MANIFEST: Final[Path] = (
    Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"
)

#: The environment variable the launched miri reads this version from.
#: It is the only channel: once `execv` replaces this process there is
#: nowhere else to put it.
_PLUGIN_VERSION_ENV: Final[str] = "MIRI_PLUGIN_VERSION"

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
    "miri is not installed in this project's virtualenv, so no package "
    "metadata can be served here. A miri reports on the packages "
    "installed beside it, so one from another environment would answer "
    "about that environment's packages and not this project's. Install "
    "it into this project's virtualenv from the repository (see "
    "docs/install.md in the miri-py checkout) and restart. Until then, "
    "read packages from their source as usual."
)


def _plugin_version() -> str:
    """This plugin's declared version.

    Read from the manifest beside this file rather than written here,
    so the one place a release bumps it is the one place it is read.

    Returns:
        The version, or an empty string when the manifest is missing
        or unreadable. Empty is reported as empty: a launcher that
        cannot say which version it is must not claim one.
    """
    try:
        declared = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(declared, dict):
        return ""
    found = declared.get("version")
    return found if isinstance(found, str) else ""


def _absence_text() -> str:
    """What a reader is told, with this launcher named.

    Returns:
        The absence message, carrying the plugin's own version so a
        reader running a cached plugin can see which one answered
        (reported as C19).
    """
    declared = _plugin_version()
    if not declared:
        return _ABSENCE
    return f"{_ABSENCE} (miri plugin {declared})"


def _project_venv(root: Path) -> Path | None:
    """This project's virtualenv, if it has one.

    Args:
        root: The project directory.

    Returns:
        The venv directory, or None.
    """
    for venv in _VENV_DIRECTORIES:
        for bindir in _BIN_DIRECTORIES:
            if (root / venv / bindir).is_dir():
                return root / venv
    return None


def _server_command() -> list[str] | None:
    """The argv that serves MIRI metadata for THIS project.

    A miri serves the packages installed alongside it, so one from
    another environment answers about that environment. The launcher
    used to fall back to `PATH`, and in a project whose venv had no
    miri it ran an old tool installed elsewhere: that one connected,
    listed its own two packages, and answered PACKAGE_NOT_INSTALLED
    for the SDK sitting in this project's venv, which is false here
    (reported as C10).

    So a project with a virtualenv is served from that virtualenv or
    not at all. `PATH` is used only where there is no project
    environment to be wrong about.

    Returns:
        The full argv, or None when this project has no usable miri.
    """
    declared = os.environ.get(_PROJECT_ENV, "")
    root = Path(declared).resolve() if declared else Path.cwd()
    layouts = product(_VENV_DIRECTORIES, _BIN_DIRECTORIES, _CONSOLE_SCRIPT_NAMES)
    for venv, bindir, name in layouts:
        candidate = root / venv / bindir / name
        if candidate.exists():
            return [str(candidate), _SERVE]
    if _project_venv(root) is not None:
        # There IS an environment here and it has no miri. Serving
        # from somewhere else would answer about the wrong packages.
        return None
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
                    "serverInfo": {
                        "name": "miri",
                        "version": "unavailable",
                        # Which LAUNCHER answered. The miri version is
                        # genuinely unavailable here — there is no miri
                        # — but the plugin's own version is known, and
                        # it is the one a reader needs to check their
                        # host's cache against (reported as C19).
                        "pluginVersion": _plugin_version(),
                    },
                    "instructions": _absence_text(),
                },
            )
            continue
        if method == "tools/list":
            _reply(message, {"tools": []})
            continue
        _reply(message, {"content": [{"type": "text", "text": _absence_text()}]})
    return 0


def main() -> int:
    """Replace this process with the MIRI MCP server.

    Returns:
        Zero when the absence was served; non-zero when it could not
        be. Otherwise never returns.
    """
    command = _server_command()
    if command is None:
        elsewhere = shutil.which(_CONSOLE_SCRIPT)
        if elsewhere:
            # Name the one we declined, so the reader is not left
            # wondering why a miri they can see is not being used.
            print(
                f"miri: found a miri at {elsewhere}, which runs outside "
                "this project's environment and cannot see its packages. "
                "Not using it.",
                file=sys.stderr,
            )
        print(f"miri: {_absence_text()}", file=sys.stderr)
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
    #
    # The version goes through the environment, because `execv` is the
    # end of this process: the server cannot ask the launcher anything
    # afterwards, and the handshake is where a stale plugin has to be
    # named (reported as C19).
    declared = _plugin_version()
    if declared:
        os.environ[_PLUGIN_VERSION_ENV] = declared
    os.execv(command[0], command)  # noqa: S606


if __name__ == "__main__":
    raise SystemExit(main())
