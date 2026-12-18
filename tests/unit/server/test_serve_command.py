"""`miri serve`: describe, print the client config, or refuse without the SDK."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py.app import serve as serve_cmd
from miri_py.app.cli import miri
from miri_py.app.mcp import TOOLS, ClientConfig
from miri_py.app.mcp.clientconfig import SERVER_NAME
from miri_py.app.mcp.extra import SDK_REQUIREMENT, install_hint
from miri_py.core.mcp.workspace import PROJECT_DIR_VARIABLE
from tests.unit.test_install_hints import FROM_AN_INDEX

USAGE_EXIT = 2
EXECUTABLE = "/opt/tools/bin/miri"


def _json(args: list[str], **kwargs: object) -> dict[str, object]:
    """Run `miri --json` with arguments and parse what it prints.

    Args:
        args: The arguments after `--json`.
        **kwargs: Passed to the runner's invoke.

    Returns:
        The printed document.
    """
    result = CliRunner().invoke(miri, ["--json", *args], **kwargs)  # type: ignore[arg-type]
    parsed: dict[str, object] = json.loads(result.stdout)
    return parsed


@pytest.mark.unit
@pytest.mark.cli
class TestDescribing:
    """`--json` alone describes the server and serves nothing."""

    def test_it_lists_the_tools(self) -> None:
        """The list comes from the table, so it cannot go stale."""
        answer = _json(["serve"])
        assert answer["tools"] == sorted(spec.name for spec in TOOLS)
        assert answer["serving"] is False

    def test_it_needs_no_sdk(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A caller can ask what it would serve before installing the extra."""
        monkeypatch.setattr(serve_cmd, "available", lambda: False)
        assert _json(["serve"])["ok"] is True


@pytest.mark.unit
@pytest.mark.cli
class TestPrintingTheConfig:
    """`--print-config` gives a client what it needs to start the server."""

    def test_the_json_names_the_project(self, tmp_path: Path) -> None:
        """Both forms start this install's miri against this project."""
        answer = _json(["serve", "--print-config", "-C", str(tmp_path)])
        assert answer["project"] == str(tmp_path.resolve())
        servers = answer["mcpServers"]
        assert isinstance(servers, dict)
        assert servers[SERVER_NAME]["args"][-1] == str(tmp_path.resolve())

    def test_the_environment_names_the_project(self, tmp_path: Path) -> None:
        """With no -C, Claude Code's project folder is the one served."""
        answer = _json(
            ["serve", "--print-config"], env={PROJECT_DIR_VARIABLE: str(tmp_path)}
        )
        assert answer["project"] == str(tmp_path.resolve())

    def test_a_missing_folder_is_a_usage_error(self, tmp_path: Path) -> None:
        """Reported as the envelope, before anything starts."""
        result = CliRunner().invoke(
            miri, ["--json", "serve", "--print-config", "-C", str(tmp_path / "no")]
        )
        assert result.exit_code == USAGE_EXIT


@pytest.mark.unit
class TestTheClientConfig:
    """The two forms say the same thing."""

    def test_the_claude_line_runs_the_same_command(self, tmp_path: Path) -> None:
        """The `claude mcp add` line and the JSON block start one process."""
        config = ClientConfig.of(tmp_path, EXECUTABLE)
        entry = config.mcp_servers[SERVER_NAME]
        words = shlex.split(config.claude_code)
        assert words[: words.index("--")] == ["claude", "mcp", "add", SERVER_NAME]
        assert words[words.index("--") + 1 :] == [entry.command, *entry.args]

    def test_a_path_with_spaces_is_quoted(self, tmp_path: Path) -> None:
        """A project under a folder with a space still starts."""
        spaced = tmp_path / "my project"
        spaced.mkdir()
        config = ClientConfig.of(spaced, EXECUTABLE)
        assert shlex.split(config.claude_code)[-1] == str(spaced.resolve())


@pytest.mark.unit
@pytest.mark.cli
class TestWithoutTheSdk:
    """Serving, or configuring a client to, without the extra says how to add it."""

    def test_it_refuses_with_the_install_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A config that could not start is refused like serving would be."""
        monkeypatch.setattr(serve_cmd, "available", lambda: False)
        result = CliRunner().invoke(
            miri, ["--json", "serve", "--print-config", "-C", str(tmp_path)]
        )
        assert result.exit_code == USAGE_EXIT
        error = json.loads(result.stdout)["error"]
        assert error["code"] == "USAGE_ERROR"
        assert SDK_REQUIREMENT in error["message"]

    def test_the_hint_never_names_an_index(self) -> None:
        """miri is on no index; the hint installs from a release tag."""
        assert not FROM_AN_INDEX.search(install_hint())
        assert "git+" in install_hint()
