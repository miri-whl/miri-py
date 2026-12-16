"""The server as an agent sees it, through the SDK's in-process client."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp.types import Tool  # noqa: E402

from miri_py.server import TOOLS  # noqa: E402
from miri_py.server import app as server_app  # noqa: E402
from miri_py.server.tools import reads  # noqa: E402
from tests.support.mcp_client import document, with_client  # noqa: E402

PRIVATE_DETAIL = "the private detail a trace names"


def _listed(project: Path) -> dict[str, Tool]:
    """The tools the server lists, by name.

    Args:
        project: The folder it serves.

    Returns:
        The listed tools.
    """

    async def act(client: Any) -> dict[str, Tool]:
        listed = await client.list_tools()
        return {tool.name: tool for tool in listed.tools}

    return with_client(project, act)


@pytest.mark.unit
class TestListing:
    """What a client learns before calling anything."""

    def test_every_row_is_served(self, tmp_path: Path) -> None:
        """The table and the listing agree."""
        assert set(_listed(tmp_path)) == {spec.name for spec in TOOLS}

    def test_the_workspace_is_never_an_argument(self, tmp_path: Path) -> None:
        """The server binds it; an agent cannot point a tool elsewhere."""
        for tool in _listed(tmp_path).values():
            assert "workspace" not in tool.input_schema.get("properties", {})

    def test_descriptions_stop_before_the_docstring_sections(
        self, tmp_path: Path
    ) -> None:
        """The schema carries each argument; Args would repeat it."""
        for tool in _listed(tmp_path).values():
            assert tool.description
            assert "Args:" not in tool.description

    def test_every_tool_is_advertised_read_only(self, tmp_path: Path) -> None:
        """Nothing served here writes into the project."""
        for tool in _listed(tmp_path).values():
            assert tool.annotations is not None
            assert tool.annotations.read_only_hint is True
            assert tool.annotations.destructive_hint is False

    def test_only_the_network_tools_are_open_world(self, tmp_path: Path) -> None:
        """score may reach endpoints when asked, check_update always does."""
        open_world = {
            name
            for name, tool in _listed(tmp_path).items()
            if tool.annotations and tool.annotations.open_world_hint
        }
        assert open_world == {"score", "check_update"}


@pytest.mark.unit
class TestAnswering:
    """Success, refusal and crash each come back as a document."""

    def test_a_success_is_the_command_s_envelope(self, tmp_path: Path) -> None:
        """`version` answers what `miri version --json` prints."""
        body = document(tmp_path, "version")
        assert body["ok"] is True
        assert body["command"] == "version"

    def test_a_refusal_is_the_error_envelope(self, tmp_path: Path) -> None:
        """A path out of the project is refused with the field named."""
        body = document(tmp_path, "check", {"path": ".."})
        assert body["ok"] is False
        assert body["error"]["code"] == "USAGE_ERROR"
        assert body["error"]["details"] == {"field": "path"}

    def test_a_missing_wheel_is_an_invalid_package_path(self, tmp_path: Path) -> None:
        """The code the command gives the same mistake."""
        body = document(tmp_path, "score", {"wheel": "dist/none.whl"})
        assert body["error"]["code"] == "INVALID_PACKAGE_PATH"

    def test_a_crash_keeps_its_trace_in_the_log(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """The client gets INTERNAL_ERROR and a fixed message, never the text."""

        def crash() -> None:
            """Fail the way a bug would.

            Raises:
                RuntimeError: Always.
            """
            raise RuntimeError(PRIVATE_DETAIL)

        monkeypatch.setattr(reads, "version_info", crash)
        body = document(tmp_path, "version")
        assert body["error"]["code"] == "INTERNAL_ERROR"
        assert body["error"]["message"] == server_app.MESSAGE_CRASHED
        assert PRIVATE_DETAIL not in str(body)
        assert PRIVATE_DETAIL in caplog.text
