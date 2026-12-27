"""The server as an agent sees it, through the SDK's in-process client."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp.types import Tool  # noqa: E402

from miri_py.app.mcp import TOOLS  # noqa: E402
from miri_py.app.mcp import server as server_app  # noqa: E402
from miri_py.core.mcp.confirm import GatedTool  # noqa: E402
from miri_py.features.meta import mcp as meta_tools  # noqa: E402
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

    def test_only_the_gated_tools_are_not_read_only(self, tmp_path: Path) -> None:
        """A client asks before calling the gated tools and cancel_run; the rest it may call freely."""
        listed = _listed(tmp_path)
        writers = {
            name
            for name, tool in listed.items()
            if tool.annotations is not None and not tool.annotations.read_only_hint
        }
        assert writers == {tool.value for tool in GatedTool} | {"cancel_run"}

    def test_running_code_or_losing_data_is_advertised_as_destructive(
        self, tmp_path: Path
    ) -> None:
        """build and analyze_code run the project's build, score_execute the examples.

        init can --force, and generate rewrites the agent-metadata
        documents and deletes a withdrawn one.

        Args:
            tmp_path: The folder the server serves.
        """
        listed = _listed(tmp_path)
        destructive = {
            name
            for name, tool in listed.items()
            if tool.annotations is not None and tool.annotations.destructive_hint
        }
        assert destructive == {
            "init",
            "generate",
            "build",
            "score_execute",
            "analyze_code",
        }

    def test_only_the_network_tools_are_open_world(self, tmp_path: Path) -> None:
        """What --describe says of each tool's command, plus score's network switch.

        check_update, conformance, build and analyze_code run commands
        --describe marks open_world; score and score_execute take network.
        The plan tools run nothing, so they stay closed.
        """
        open_world = {
            name
            for name, tool in _listed(tmp_path).items()
            if tool.annotations and tool.annotations.open_world_hint
        }
        assert open_world == {
            "score",
            "score_execute",
            "check_update",
            "conformance",
            "build",
            "analyze_code",
        }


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
        assert body["error"]["code"] == "VALIDATION"
        assert body["error"]["details"] == {"field": "path"}

    def test_a_missing_wheel_is_an_invalid_package_path(self, tmp_path: Path) -> None:
        """The code the command gives the same mistake."""
        body = document(tmp_path, "score", {"wheel": "dist/none.whl"})
        assert body["error"]["code"] == "VALIDATION"
        assert body["error"]["legacy_code"] == "INVALID_PACKAGE_PATH"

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

        monkeypatch.setattr(meta_tools, "version_info", crash)
        body = document(tmp_path, "version")
        assert body["error"]["code"] == "INTERNAL_ERROR"
        assert body["error"]["message"] == server_app.MESSAGE_CRASHED
        assert PRIVATE_DETAIL not in str(body)
        assert PRIVATE_DETAIL in caplog.text


@pytest.mark.unit
class TestSuggestionsNameRealSurfaces:
    """A tool no command mirrors is never sent to `miri <tool> --help`."""

    def test_run_status_points_at_no_command(self, tmp_path: Path) -> None:
        """`miri run_status` exits 2; the message says what to do instead."""
        body = document(tmp_path, "run_status", {"run": "build-00000000"})
        assert body["error"]["code"] == "VALIDATION"
        assert "run_status without a run" in body["error"]["message"]
        assert not any(
            "miri run_status" in line for line in body["error"]["suggestions"]
        )

    def test_a_mirroring_tool_still_names_its_command(self, tmp_path: Path) -> None:
        """`check` has a command, and its help is the right place to look."""
        body = document(tmp_path, "check", {"path": ".."})
        assert any("miri check --help" in line for line in body["error"]["suggestions"])
