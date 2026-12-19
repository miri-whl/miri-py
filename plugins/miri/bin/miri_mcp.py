#!/usr/bin/env python3
"""Launch one of miri's two MCP servers with the miri this project has.

The plugin's `.mcp.json` (written by `scripts/write_plugin.py`) starts
this twice, naming the server: `miri-context` runs `miri mcp`, which
serves installed packages' metadata, and `miri-producer` runs `miri
serve`, which serves this project's own tools. With no name it starts
`miri-context`, as it did before there were two.

An MCP server is configured once and started in every project the user
opens, so the command cannot name one project's virtualenv. This finds
the project's miri at startup and replaces itself with the real server,
keeping the stdio transport intact: the host talks to the server
directly, not through a relay.

When the server cannot run here, the launcher still connects and says
why, in the field a host shows its agent. `miri serve` needs miri's mcp
extra, which most projects never install, so the producer is probed
first: a plugin left on everywhere must not fail to connect everywhere.

Resolution matches `hooks/miri_trigger.py`; the two are separate host
entry points, launched by different mechanisms, so each stands alone.

Standard library only: it runs under whatever ``python3`` the host has.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from itertools import product
from pathlib import Path
from typing import Final

_PROJECT_ENV: Final[str] = "CLAUDE_PROJECT_DIR"
_VENV_DIRECTORIES: Final[tuple[str, ...]] = (".venv", "venv")
_BIN_DIRECTORIES: Final[tuple[str, ...]] = ("bin", "Scripts")
_CONSOLE_SCRIPT: Final[str] = "miri"
_CONSOLE_SCRIPT_NAMES: Final[tuple[str, ...]] = ("miri", "miri.exe")

#: The two servers, by the names `.mcp.json` registers them under, and
#: the miri subcommand each runs. The names are the generator's too:
#: `miri_framework.mcp.handshake.SERVER_NAME` and
#: `miri_py.app.mcp.clientconfig.SERVER_NAME`, checked by a test, since
#: this file runs on the host's python3 and imports neither.
_CONTEXT: Final[str] = "miri-context"
_PRODUCER: Final[str] = "miri-producer"
_SUBCOMMANDS: Final[dict[str, str]] = {_CONTEXT: "mcp", _PRODUCER: "serve"}

#: What a host is told when `.mcp.json` names a server this launcher
#: does not know: a plugin and launcher out of step.
_UNKNOWN_SERVER_EXIT: Final[int] = 2

#: How the producer is probed before it is started: the one command that
#: needs the mcp extra and answers without serving.
_PROBE: Final[tuple[str, ...]] = ("--json", "serve", "--print-config")
_PROBE_TIMEOUT_SECONDS: Final[float] = 30.0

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

#: The producer's absence: no miri in this project at all.
_PRODUCER_ABSENCE: Final[str] = (
    "miri is not installed in this project's virtualenv, so its "
    "miri-producer tools (score the wheel, then plan and run init, "
    "generate and build) cannot be served here. Install miri with its "
    "mcp extra into this project's virtualenv from the repository (see "
    "docs/install.md in the miri-py checkout) and restart."
)

#: The producer's absence when miri is here and cannot serve, most often
#: for want of the mcp extra; the reason is what `miri serve` said.
_PRODUCER_REFUSED: Final[str] = (
    "The miri in this project cannot serve the miri-producer tools: {reason}"
)
_PRODUCER_SILENT: Final[str] = "it did not answer within {seconds:.0f} seconds"
_PRODUCER_UNREADABLE: Final[str] = "it answered something other than JSON"

_ABSENCES: Final[dict[str, str]] = {_CONTEXT: _ABSENCE, _PRODUCER: _PRODUCER_ABSENCE}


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


def _absence_text(reason: str = _ABSENCE) -> str:
    """What a reader is told, with this launcher named.

    Args:
        reason: Why the server cannot run here.

    Returns:
        The absence message, carrying the plugin's own version so a
        reader running a cached plugin can see which one answered
        (reported as C19).
    """
    declared = _plugin_version()
    if not declared:
        return reason
    return f"{reason} (miri plugin {declared})"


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


def _server_command(subcommand: str) -> list[str] | None:
    """The argv that runs one server for THIS project.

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

    Args:
        subcommand: The miri subcommand that serves: `mcp` or `serve`.

    Returns:
        The full argv, or None when this project has no usable miri.
    """
    declared = os.environ.get(_PROJECT_ENV, "")
    root = Path(declared).resolve() if declared else Path.cwd()
    layouts = product(_VENV_DIRECTORIES, _BIN_DIRECTORIES, _CONSOLE_SCRIPT_NAMES)
    for venv, bindir, name in layouts:
        candidate = root / venv / bindir / name
        if candidate.exists():
            return [str(candidate), subcommand]
    if _project_venv(root) is not None:
        # There IS an environment here and it has no miri. Serving
        # from somewhere else would answer about the wrong packages.
        return None
    console = shutil.which(_CONSOLE_SCRIPT)
    return [console, subcommand] if console is not None else None


def _producer_refusal(miri: str) -> str | None:
    """Why this project's miri cannot serve the producer, if it cannot.

    `miri serve --print-config --json` needs what serving needs, the mcp
    extra above all, and answers at once without serving. Its error is
    the reason, install line included.

    Args:
        miri: The miri to ask.

    Returns:
        None when it can serve; else what it said, for the absence.
    """
    try:
        finished = subprocess.run(  # noqa: S603 - a resolved path, fixed arguments
            [miri, *_PROBE],
            capture_output=True,
            text=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _PRODUCER_SILENT.format(seconds=_PROBE_TIMEOUT_SECONDS)
    except OSError as failure:
        return str(failure)
    if finished.returncode == 0:
        return None
    try:
        answer = json.loads(finished.stdout)
    except ValueError:
        return _PRODUCER_UNREADABLE
    error = answer.get("error") if isinstance(answer, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    return message if isinstance(message, str) else _PRODUCER_UNREADABLE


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


def _serve_absence(reason: str) -> int:
    """Connect, and say why there is nothing to serve.

    A server that exits is reported by the host as a connection
    failure, which is what a crashed server looks like too, so the
    reader learns nothing and the cause is invisible (reported as C6).
    This connects, declares no tools, and puts the reason in
    `instructions`, which is the field a host shows its agent.

    Args:
        reason: Why the server cannot run here.

    Returns:
        Zero once the host closes the stream.
    """
    text = _absence_text(reason)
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
                    "instructions": text,
                },
            )
            continue
        if method == "tools/list":
            _reply(message, {"tools": []})
            continue
        _reply(message, {"content": [{"type": "text", "text": text}]})
    return 0


def main(argv: list[str]) -> int:
    """Replace this process with the MCP server `.mcp.json` named.

    Args:
        argv: This script's arguments: the server's name, or none for
            `miri-context`.

    Returns:
        Zero when the absence was served; non-zero when it could not
        be, or the server's name is unknown. Otherwise never returns.
    """
    server = argv[0] if argv else _CONTEXT
    if server not in _SUBCOMMANDS:
        print(
            f"miri: no server {server!r}; this launcher starts "
            f"{', '.join(_SUBCOMMANDS)}. Update the plugin.",
            file=sys.stderr,
        )
        return _UNKNOWN_SERVER_EXIT
    command = _server_command(_SUBCOMMANDS[server])
    reason = _ABSENCES[server]
    if command is not None and server == _PRODUCER:
        refused = _producer_refusal(command[0])
        if refused is not None:
            command, reason = None, _PRODUCER_REFUSED.format(reason=refused)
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
        print(f"miri: {_absence_text(reason)}", file=sys.stderr)
        try:
            return _serve_absence(reason)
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
    raise SystemExit(main(sys.argv[1:]))
