"""Tests for the MCP context provider: protocol handling and lookup."""

import json
from pathlib import Path

import pytest

from miri_py.mcp.provider import MetadataProvider
from miri_py.mcp.server import TOOLS, InvocationLog, MiriContextServer


@pytest.fixture()
def server(tmp_path: Path) -> MiriContextServer:
    return MiriContextServer(
        MetadataProvider(), InvocationLog(tmp_path / "invocations.jsonl")
    )


def _request(server: MiriContextServer, method: str, params=None, request_id=1):
    """One JSON-RPC round trip through the handler."""
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return server.handle(message)


class TestProtocol:
    """The JSON-RPC surface an MCP client depends on."""

    def test_initialize_reports_tools_capability(self, server):
        """initialize answers with protocol version and tools capability."""
        response = _request(server, "initialize", {})
        assert response["result"]["serverInfo"]["name"] == "miri-context"
        assert "tools" in response["result"]["capabilities"]

    def test_notifications_get_no_response(self, server):
        """Messages without an id are notifications; nothing is written."""
        assert (
            server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
            is None
        )

    def test_tools_list_advertises_all_tools(self, server):
        """tools/list returns every tool with an input schema."""
        response = _request(server, "tools/list")
        tools = response["result"]["tools"]
        assert {tool["name"] for tool in tools} == {t.name for t in TOOLS}
        assert all("inputSchema" in tool for tool in tools)

    def test_unknown_method_is_a_jsonrpc_error(self, server):
        """Unknown methods return method-not-found, not a crash."""
        response = _request(server, "no/such/method")
        assert response["error"]["code"] == -32601

    def test_unknown_tool_is_invalid_params(self, server):
        """tools/call with a bad name returns invalid-params."""
        response = _request(server, "tools/call", {"name": "nope", "arguments": {}})
        assert response["error"]["code"] == -32602


class TestTools:
    """Tool behavior over the real installed environment (miri_py itself)."""

    def test_list_packages_finds_miri_py(self, server):
        """miri_py ships agent-metadata and must appear in the listing."""
        response = _request(
            server, "tools/call", {"name": "miri_list_packages", "arguments": {}}
        )
        listing = json.loads(response["result"]["content"][0]["text"])
        entry = next(item for item in listing if item["package"] == "miri_py")
        assert "lifecycle.json" in entry["documents"]

    def test_lifecycle_returns_document(self, server):
        """The lifecycle tool returns the package's real document."""
        response = _request(
            server,
            "tools/call",
            {"name": "miri_lifecycle", "arguments": {"package": "miri_py"}},
        )
        document = json.loads(response["result"]["content"][0]["text"])
        assert "identity" in document
        assert "advisory_sources" in document

    def test_missing_package_is_a_structured_answer(self, server):
        """A package without metadata gets an explanation, not a crash."""
        response = _request(
            server,
            "tools/call",
            {"name": "miri_lifecycle", "arguments": {"package": "no_such_pkg"}},
        )
        document = json.loads(response["result"]["content"][0]["text"])
        assert "error" in document

    def test_api_index_query_filters_and_caps(self, server):
        """The api_index tool filters by query and reports truncation."""
        response = _request(
            server,
            "tools/call",
            {
                "name": "miri_api_index",
                "arguments": {"package": "miri_py", "query": "registry"},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert "entries" in payload
        assert isinstance(payload["truncated"], bool)
        for entry in payload["entries"].values():
            assert set(entry) == {"type", "purpose", "file"}

    def test_invocations_are_logged(self, server, tmp_path):
        """Every tool call lands in the H5 discovery log."""
        _request(
            server,
            "tools/call",
            {"name": "miri_lifecycle", "arguments": {"package": "miri_py"}},
        )
        log_lines = (tmp_path / "invocations.jsonl").read_text().strip().splitlines()
        assert len(log_lines) == 1
        entry = json.loads(log_lines[0])
        assert entry["tool"] == "miri_lifecycle"
        assert entry["arguments"]["package"] == "miri_py"
