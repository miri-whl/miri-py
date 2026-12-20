#!/usr/bin/env python3
"""Write the Claude Code plugin's generated parts from the code (phase 0.12.0, K2).

The plugin in `plugins/miri/` starts two MCP servers, and the names they
are registered under, the version it declares and the description a
marketplace shows each have one source in the code. Typed by hand into
four JSON files, they drift: the plugin version sat two releases behind
once (#53), and its marketplace copy four. So this writes them:

- `plugins/miri/.mcp.json`, entirely: both servers, each started through
  `bin/miri_mcp.py` with its own name, which picks the miri subcommand.
- `version` and `description` in `plugins/miri/.claude-plugin/plugin.json`
  and in the plugin's entry in `.claude-plugin/marketplace.json`. Every
  other field there is hand-kept and left as it is.

`tests/unit/test_plugin_is_generated.py` fails when a committed file
differs from what this writes, so a hand edit or a forgotten run shows
up in CI. Run `make plugin` after changing a server's name, the
description, or the version.

Usage:
    python scripts/write_plugin.py           # write the files
    python scripts/write_plugin.py --check   # exit 1 if any would change
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Final

from miri_framework.json_types import JsonObject
from miri_framework.mcp.handshake import SERVER_NAME as CONTEXT_SERVER
from miri_py._version import package_version
from miri_py.app.mcp.clientconfig import SERVER_NAME as PRODUCER_SERVER

REPO: Final[Path] = Path(__file__).resolve().parent.parent
PLUGIN: Final[Path] = REPO / "plugins" / "miri"
MCP_CONFIG: Final[Path] = PLUGIN / ".mcp.json"
MANIFEST: Final[Path] = PLUGIN / ".claude-plugin" / "plugin.json"
MARKETPLACE: Final[Path] = REPO / ".claude-plugin" / "marketplace.json"
#: How the marketplace names this plugin's folder.
PLUGIN_SOURCE: Final[str] = "./plugins/miri"

#: The servers the plugin starts, in the order a client lists them.
SERVERS: Final[tuple[str, ...]] = (CONTEXT_SERVER, PRODUCER_SERVER)
#: The launcher, run on the host's own python3: it finds this project's
#: miri and replaces itself with the server.
LAUNCHER_COMMAND: Final[str] = "python3"
LAUNCHER: Final[str] = "${CLAUDE_PLUGIN_ROOT}/bin/miri_mcp.py"
DESCRIPTION: Final[str] = (
    "Reads MIRI metadata out of installed wheels, makes this project's own "
    "wheel agent-ready through miri serve, and warns on dependency changes."
)

FIELD_SERVERS: Final[str] = "mcpServers"
FIELD_VERSION: Final[str] = "version"
FIELD_DESCRIPTION: Final[str] = "description"
FIELD_PLUGINS: Final[str] = "plugins"
FIELD_SOURCE: Final[str] = "source"
INDENT: Final[int] = 2
CHANGED_EXIT: Final[int] = 1
MESSAGE_STALE: Final[str] = (
    "{path} is not what scripts/write_plugin.py writes; run make plugin"
)
MESSAGE_WROTE: Final[str] = "wrote {path}"
ERROR_NO_ENTRY: Final[str] = "no plugin with source {source} in {path}"


def mcp_config() -> JsonObject:
    """The plugin's `.mcp.json`: every server, through the one launcher.

    Returns:
        The document.
    """
    return {
        FIELD_SERVERS: {
            name: {"command": LAUNCHER_COMMAND, "args": [LAUNCHER, name], "env": {}}
            for name in SERVERS
        }
    }


def _stamped(entry: JsonObject) -> JsonObject:
    """An entry with the generated fields set, every other field kept.

    Args:
        entry: The manifest, or the plugin's marketplace entry.

    Returns:
        The entry, with this release's version and the description.
    """
    return entry | {FIELD_VERSION: package_version(), FIELD_DESCRIPTION: DESCRIPTION}


def manifest(current: JsonObject) -> JsonObject:
    """`plugin.json`, with the generated fields set.

    Args:
        current: The committed manifest.

    Returns:
        The manifest as it should be.
    """
    return _stamped(current)


def marketplace(current: JsonObject) -> JsonObject:
    """`marketplace.json`, with this plugin's entry stamped.

    Args:
        current: The committed marketplace.

    Returns:
        The marketplace as it should be.

    Raises:
        ValueError: When no entry points at this plugin.
    """
    entries = current.get(FIELD_PLUGINS)
    if not isinstance(entries, list) or not any(
        isinstance(entry, dict) and entry.get(FIELD_SOURCE) == PLUGIN_SOURCE
        for entry in entries
    ):
        raise ValueError(ERROR_NO_ENTRY.format(source=PLUGIN_SOURCE, path=MARKETPLACE))
    stamped = [
        _stamped(entry)
        if isinstance(entry, dict) and entry.get(FIELD_SOURCE) == PLUGIN_SOURCE
        else entry
        for entry in entries
    ]
    return current | {FIELD_PLUGINS: stamped}


def _read(path: Path) -> JsonObject:
    """A committed JSON file.

    Args:
        path: The file.

    Returns:
        Its document.
    """
    document: JsonObject = json.loads(path.read_text(encoding="utf-8"))
    return document


def _text(document: JsonObject) -> str:
    """A document as the plugin's files spell it.

    Args:
        document: The document.

    Returns:
        Two-space JSON with a final newline.
    """
    return json.dumps(document, indent=INDENT) + "\n"


def rendered() -> dict[Path, str]:
    """Each generated file, as this script would write it.

    Returns:
        The text of each file, by path.
    """
    return {
        MCP_CONFIG: _text(mcp_config()),
        MANIFEST: _text(manifest(_read(MANIFEST))),
        MARKETPLACE: _text(marketplace(_read(MARKETPLACE))),
    }


def stale() -> list[Path]:
    """The files whose committed text differs from what this writes.

    Returns:
        Their paths; empty when the plugin is current.
    """
    return [
        path
        for path, text in rendered().items()
        if not path.is_file() or path.read_text(encoding="utf-8") != text
    ]


def _shown(path: Path) -> Path:
    """A path as a message names it: from the repository when inside it.

    Args:
        path: The file.

    Returns:
        The path, relative to the repository where it can be.
    """
    return path.relative_to(REPO) if path.is_relative_to(REPO) else path


def main(argv: list[str] | None = None) -> int:
    """Write the generated parts, or check them.

    Args:
        argv: The command line, without the program name.

    Returns:
        Zero when written or current; one when `--check` finds a stale
        file.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; fail if a file would change",
    )
    arguments = parser.parse_args(argv)
    if arguments.check:
        changed = stale()
        for path in changed:
            print(MESSAGE_STALE.format(path=_shown(path)), file=sys.stderr)
        return CHANGED_EXIT if changed else 0
    for path, text in rendered().items():
        path.write_text(text, encoding="utf-8")
        print(MESSAGE_WROTE.format(path=_shown(path)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
