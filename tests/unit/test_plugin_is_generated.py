"""The plugin's server list, version and description are written, not typed (K2).

`scripts/write_plugin.py` writes `plugins/miri/.mcp.json` and stamps the
version and description into `plugin.json` and the marketplace entry. A
committed file that differs from what it writes was edited by hand, or
the script was not run after a change; either ships a plugin that says
one thing while the code says another.

The launcher is the other half: `.mcp.json` starts it once per server,
by name, and it must know every name the generator registers. It runs on
the host's python3 and imports nothing from miri, so the names are
checked here rather than shared.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest
from scripts import write_plugin

from miri_framework.mcp.handshake import SERVER_NAME as CONTEXT_SERVER
from miri_py.app.mcp.clientconfig import SERVER_NAME as PRODUCER_SERVER

LAUNCHER_PATH: Final[Path] = write_plugin.PLUGIN / "bin" / "miri_mcp.py"
LAUNCHER_PLACEHOLDER: Final[str] = "${CLAUDE_PLUGIN_ROOT}/"


def _launcher() -> ModuleType:
    """The launcher, loaded from its file as the host runs it.

    Returns:
        The module.
    """
    spec = importlib.util.spec_from_file_location("miri_mcp_launcher", LAUNCHER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
class TestTheCommittedPluginIsGenerated:
    """What is committed is what the script writes."""

    def test_no_generated_file_is_stale(self) -> None:
        """A hand edit, or a change without `make plugin`, fails here."""
        stale = [
            str(path.relative_to(write_plugin.REPO)) for path in write_plugin.stale()
        ]
        assert (
            not stale
        ), f"run make plugin: {stale} differ from scripts/write_plugin.py"

    def test_both_servers_are_registered(self) -> None:
        """The consumer and the producer, under the names the code gives them."""
        servers = write_plugin.mcp_config()[write_plugin.FIELD_SERVERS]
        assert isinstance(servers, dict)
        assert list(servers) == [CONTEXT_SERVER, PRODUCER_SERVER]

    def test_the_check_mode_reports_a_stale_file(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """`--check` fails, and writes nothing, when a file would change."""
        stale_config = tmp_path / ".mcp.json"
        stale_config.write_text("{}\n")
        monkeypatch.setattr(write_plugin, "MCP_CONFIG", stale_config)
        assert write_plugin.main(["--check"]) == write_plugin.CHANGED_EXIT
        assert stale_config.read_text() == "{}\n"


@pytest.mark.unit
class TestTheLauncherKnowsEveryServer:
    """`.mcp.json` names a server; the launcher must start it."""

    def test_every_registered_name_has_a_subcommand(self) -> None:
        """A name the launcher did not know would exit at every start."""
        known = _launcher()._SUBCOMMANDS
        assert set(write_plugin.SERVERS) == set(known)
        assert known[CONTEXT_SERVER] == "mcp"
        assert known[PRODUCER_SERVER] == "serve"

    def test_each_entry_runs_the_launcher_with_its_own_name(self) -> None:
        """The launcher the config names is the one in the plugin."""
        servers = write_plugin.mcp_config()[write_plugin.FIELD_SERVERS]
        assert isinstance(servers, dict)
        for name, entry in servers.items():
            assert isinstance(entry, dict)
            arguments = entry["args"]
            assert isinstance(arguments, list)
            script, argument = arguments
            assert isinstance(script, str)
            assert write_plugin.PLUGIN / script.removeprefix(LAUNCHER_PLACEHOLDER) == (
                LAUNCHER_PATH
            )
            assert argument == name
