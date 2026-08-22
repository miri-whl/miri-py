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


FAKE_PACKAGE = "mirifake"
FAKE_INDEX_SIZE = 30  # above MAX_INDEX_ENTRIES so the cap is exercised


@pytest.fixture()
def fake_env(tmp_path: Path, monkeypatch) -> str:
    """A hermetic installed package that ships agent-metadata/.

    The tests must not depend on miri_py's own metadata: it is generated
    at build time and untracked, so a fresh CI checkout does not have it
    (the exact environment split that broke CI on 2026-08-21).
    """
    import importlib

    package_dir = tmp_path / "site" / FAKE_PACKAGE
    metadata_dir = package_dir / "agent-metadata"
    metadata_dir.mkdir(parents=True)
    (package_dir / "__init__.py").write_text("")
    (metadata_dir / "lifecycle.json").write_text(
        json.dumps(
            {
                "identity": {"purl": f"pkg:pypi/{FAKE_PACKAGE}@1.0.0"},
                "advisory_sources": [],
            }
        )
    )
    (metadata_dir / "migration-guide.json").write_text(json.dumps({"changes": []}))
    (metadata_dir / "sdk-manifest.json").write_text(
        json.dumps(
            {
                "api_index": {
                    f"Symbol{i:02d}": {
                        "type": "class",
                        "purpose": f"registry item {i}",
                        "file": "mod.py",
                    }
                    for i in range(FAKE_INDEX_SIZE)
                }
            }
        )
    )
    monkeypatch.syspath_prepend(str(tmp_path / "site"))
    importlib.invalidate_caches()
    monkeypatch.setattr(
        MetadataProvider,
        "_installed_candidates",
        lambda self: {FAKE_PACKAGE: FAKE_PACKAGE},
    )
    return FAKE_PACKAGE


class TestTools:
    """Tool behavior over a hermetic environment (no repo-state deps)."""

    def test_list_packages_finds_shipping_package(self, server, fake_env):
        """A package shipping agent-metadata appears in the listing."""
        response = _request(
            server, "tools/call", {"name": "miri_list_packages", "arguments": {}}
        )
        listing = json.loads(response["result"]["content"][0]["text"])
        entry = next(item for item in listing if item["package"] == fake_env)
        assert "lifecycle.json" in entry["documents"]

    def test_lifecycle_returns_document(self, server, fake_env):
        """The lifecycle tool returns the package's real document."""
        response = _request(
            server,
            "tools/call",
            {"name": "miri_lifecycle", "arguments": {"package": fake_env}},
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

    def test_api_index_query_filters_and_caps(self, server, fake_env):
        """The api_index tool filters by query and enforces the cap."""
        from miri_py.mcp.provider import MAX_INDEX_ENTRIES

        response = _request(
            server,
            "tools/call",
            {
                "name": "miri_api_index",
                "arguments": {"package": fake_env, "query": "registry"},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        # All 30 fixture entries match "registry" — the cap must bite.
        assert len(payload["entries"]) == MAX_INDEX_ENTRIES
        assert payload["truncated"] is True
        for entry in payload["entries"].values():
            assert set(entry) == {"type", "purpose", "file"}

    def test_invocations_are_logged_even_for_misses(self, server, tmp_path):
        """Every tool call lands in the H5 discovery log, hits or not."""
        _request(
            server,
            "tools/call",
            {"name": "miri_lifecycle", "arguments": {"package": "no_such_pkg"}},
        )
        log_lines = (tmp_path / "invocations.jsonl").read_text().strip().splitlines()
        assert len(log_lines) == 1
        entry = json.loads(log_lines[0])
        assert entry["tool"] == "miri_lifecycle"
        assert entry["arguments"]["package"] == "no_such_pkg"


class TestRealEnvironmentSmoke:
    """The real miri_py metadata, when the dev tree has generated it."""

    @pytest.mark.skipif(
        not (
            Path(__file__).resolve().parents[3] / "src" / "miri_py" / "agent-metadata"
        ).is_dir(),
        reason="miri_py agent-metadata is build-time generated and untracked; "
        "run `miri build` to create it",
    )
    def test_miri_py_is_discoverable_when_metadata_exists(self, server):
        """With generated metadata on disk, miri_py itself is listed."""
        response = _request(
            server, "tools/call", {"name": "miri_list_packages", "arguments": {}}
        )
        listing = json.loads(response["result"]["content"][0]["text"])
        assert any(item["package"] == "miri_py" for item in listing)
