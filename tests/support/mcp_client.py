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
from typing import Any, Final, TypeVar

import anyio
from mcp import Client
from mcp.types import CallToolResult

from miri_framework.json_types import JsonValue
from miri_py.app.mcp import Workspace, WorkspaceSource
from miri_py.app.mcp.server import build_server
from miri_py.core.mcp.origin import ORIGIN_KEY, RELAYED_POINTER

T = TypeVar("T")

#: The JSON contract's recording of `miri score --json`: a real
#: lint-report-v1 document. A client checks a tool's result against the
#: tool's output schema, so a test that stands in for the scorer has to
#: hand back a whole report.
RECORDED_SCORE: Final[Path] = (
    Path(__file__).parents[1] / "fixtures" / "json_contract" / "score.json"
)
RECORDING_OUTPUT: Final[str] = "output"
#: The recording masks what differs between runs (the JSON contract test's
#: MASKED_KEYS). A report read back as a document gets valid stand-ins, so it
#: still passes lint-report-v1: a digest of the right shape, and a time.
RECORDED_MASKS: Final[tuple[tuple[str, str], ...]] = (
    ('"sha256": "<SHA256>"', '"sha256": "' + "0" * 64 + '"'),
    ('"elapsed_ms": "<DURATION>"', '"elapsed_ms": 0'),
)


def recorded_score_report() -> dict[str, JsonValue]:
    """A whole lint-report-v1 document, as `miri score --json` printed it.

    The fields the recording masks get valid stand-ins (`RECORDED_MASKS`).

    Returns:
        A fresh copy of the recorded report.
    """
    text = RECORDED_SCORE.read_text(encoding="utf-8")
    for masked, stand_in in RECORDED_MASKS:
        text = text.replace(masked, stand_in)
    recording = json.loads(text)
    report: dict[str, JsonValue] = recording[RECORDING_OUTPUT]
    return report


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
    assert reassembled(result) == body
    assert result.is_error is (body.get("ok") is False)
    return body


def _put_back(value: JsonValue, pointers: dict[str, str]) -> JsonValue:
    """A rendered document with each relayed string put back at its pointer.

    Args:
        value: Part of the server's rendered document.
        pointers: Each pointer the server left, and the text it stands for.

    Returns:
        The same structure, with the pointers replaced.
    """
    if isinstance(value, dict):
        return {key: _put_back(item, pointers) for key, item in value.items()}
    if isinstance(value, list):
        return [_put_back(item, pointers) for item in value]
    if isinstance(value, str):
        return pointers.get(value, value)
    return value


def reassembled(result: CallToolResult) -> JsonValue:
    """The document a result's content blocks say, every block checked for its marker.

    The first block is the server's JSON with a pointer where each relayed
    string was; each later block is one relayed string (MCP Conformance
    §5.2).

    Args:
        result: The raw tool result.

    Returns:
        The document the blocks rebuild, to compare with the structured
        content.
    """
    for block in result.content:
        assert block.meta is not None and ORIGIN_KEY in block.meta, block
    first, *relayed = result.content
    pointers = {
        RELAYED_POINTER.format(index=index): getattr(block, "text", "")
        for index, block in enumerate(relayed, start=1)
    }
    return _put_back(json.loads(getattr(first, "text", "")), pointers)
