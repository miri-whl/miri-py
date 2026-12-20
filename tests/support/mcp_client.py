"""Calling the producer MCP server from a test, through the SDK's in-process client.

The server and its client run in this process over memory streams, so a
test sees exactly what an agent would receive without starting `miri
serve`. Needs the `mcp` extra; a module that imports this should call
`pytest.importorskip("mcp")` first.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, TypeVar

import anyio
from mcp import Client
from mcp.types import CallToolResult

from miri_py.app.mcp import Workspace, WorkspaceSource
from miri_py.app.mcp.server import build_server

T = TypeVar("T")


def with_client(project: Path, act: Callable[[Client], Awaitable[T]]) -> T:
    """Run `act` against a server for one project, and return what it gives.

    Args:
        project: The folder the server serves.
        act: What to do with the connected client.

    Returns:
        What `act` returned.
    """
    workspace = Workspace(root=project.resolve(), source=WorkspaceSource.OPTION)

    async def go() -> T:
        async with Client(build_server(workspace)) as client:
            return await act(client)

    return anyio.run(go)


def call(
    project: Path, name: str, arguments: dict[str, Any] | None = None
) -> CallToolResult:
    """Call one tool on a server for one project.

    Args:
        project: The folder the server serves.
        name: The tool.
        arguments: Its arguments.

    Returns:
        The raw tool result.
    """
    return with_client(project, lambda client: client.call_tool(name, arguments or {}))


def document(
    project: Path, name: str, arguments: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The document a tool returns, checked to be well-formed.

    The text content and the structured content must be the same JSON, and
    the result is an error exactly when the document says `ok: false`.

    Args:
        project: The folder the server serves.
        name: The tool.
        arguments: Its arguments.

    Returns:
        The document.
    """
    result = call(project, name, arguments)
    body = result.structured_content
    assert body is not None, result.content
    first = result.content[0]
    assert json.loads(getattr(first, "text", "")) == body
    assert result.is_error is (body.get("ok") is False)
    return body
