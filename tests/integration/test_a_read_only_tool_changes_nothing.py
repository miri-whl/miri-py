"""A tool the server marks read-only changes nothing in the project (C4).

`readOnlyHint: true` is what lets a client call a tool without asking the
person first, so it has to be true of what the tool does, not of what
its row says. Each tool `tools/list` marks read-only is called on a
served folder holding the contract project and a wheel, and the folder
is compared file by file, bytes and all, before and after. The list of
tools comes from the listing, so a tool marked read-only later is held
to it without a change here.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

import pytest

from miri_framework.json_types import JsonObject
from miri_py.core.mcp import background
from miri_py.core.mcp.background import RunBoard
from tests.integration.test_every_tool_answers_in_its_schema import (
    read_only_calls,
    served_folder,
)

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from tests.support.mcp_client import call, with_client  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.slow]

#: What a folder holds: each path under it, and the bytes of each file
#: (None for a folder), so a new empty folder counts as a change too.
Snapshot: TypeAlias = dict[str, bytes | None]


def snapshot(root: Path) -> Snapshot:
    """Every file and folder under a root, with each file's bytes.

    Args:
        root: The folder.

    Returns:
        Each path relative to the root, with its bytes, or None for a
        folder.
    """
    return {
        path.relative_to(root).as_posix(): (
            path.read_bytes() if path.is_file() else None
        )
        for path in sorted(root.rglob("*"))
    }


def _read_only_tools(root: Path) -> list[str]:
    """The tools the server's listing marks read-only.

    Args:
        root: The folder the server serves.

    Returns:
        Their names.
    """

    async def act(client: Client) -> list[str]:
        listing = await client.list_tools()
        return [
            tool.name
            for tool in listing.tools
            if tool.annotations is not None and tool.annotations.read_only_hint
        ]

    return with_client(root, act)


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """A served folder with the contract project, an example and a wheel.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Returns:
        The folder, and the wheel relative to it.
    """
    root = tmp_path_factory.mktemp("read-only")
    return root, served_folder(root)


def test_every_read_only_tool_has_a_call(served: tuple[Path, str]) -> None:
    """A tool newly marked read-only must be given arguments here.

    Args:
        served: The folder and its wheel.
    """
    root, wheel = served
    assert set(_read_only_tools(root)) == set(read_only_calls(wheel))


@pytest.mark.parametrize("tool", sorted(read_only_calls("")))
def test_the_tool_leaves_the_project_as_it_was(
    served: tuple[Path, str], tool: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Byte for byte, with no file or folder added or removed.

    Args:
        served: The folder and its wheel.
        tool: A tool the listing marks read-only.
        monkeypatch: Moves into the folder, as `miri serve` does, and
            gives the server a fresh run board.
    """
    root, wheel = served
    arguments: JsonObject = read_only_calls(wheel)[tool]
    monkeypatch.chdir(root)
    monkeypatch.setattr(background, "BOARD", RunBoard())
    before = snapshot(root)

    result = call(root, tool, arguments)

    assert not result.is_error, result.structured_content
    assert snapshot(root) == before
