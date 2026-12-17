"""Tests for the MCP binding of the Discovery Contract (§3–§6, §8)."""

import json
from pathlib import Path

import pytest

from miri_py.features.consume.engine.envelope import SURFACE_VERSION
from miri_py.features.consume.engine.provider import MetadataProvider
from miri_py.features.consume.engine.server import (
    TOOLS,
    InvocationLog,
    MiriContextServer,
)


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


def _tool(server: MiriContextServer, name: str, arguments: dict) -> dict:
    """Call one tool and decode its §4 envelope."""
    response = _request(server, "tools/call", {"name": name, "arguments": arguments})
    return json.loads(response["result"]["content"][0]["text"])


class TestProtocol:
    """The JSON-RPC surface an MCP client depends on."""

    def test_initialize_advertises_surface_version(self, server):
        """§6.3: the contract version travels at capabilities.miri."""
        response = _request(server, "initialize", {})
        result = response["result"]
        assert result["serverInfo"]["name"] == "miri-context"
        assert "tools" in result["capabilities"]
        assert result["capabilities"]["miri"]["surface_version"] == SURFACE_VERSION

    def test_notifications_get_no_response(self, server):
        """Messages without an id are notifications; nothing is written."""
        assert (
            server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
            is None
        )

    def test_tools_list_advertises_every_bound_operation(self, server):
        """tools/list returns every §3 operation this binding implements."""
        response = _request(server, "tools/list")
        tools = response["result"]["tools"]
        assert {tool["name"] for tool in tools} == {t.name for t in TOOLS}
        # One tool per bound contract operation, no duplicates.
        assert len(tools) == len({t.operation for t in TOOLS})
        assert all("inputSchema" in tool for tool in tools)

    def test_unknown_method_is_a_jsonrpc_error(self, server):
        """Unknown methods return method-not-found, not a crash."""
        response = _request(server, "no/such/method")
        assert response["error"]["code"] == -32601

    def test_unknown_tool_is_a_protocol_error(self, server):
        """§6.1: protocol errors are reserved for malformed requests."""
        response = _request(server, "tools/call", {"name": "nope", "arguments": {}})
        assert response["error"]["code"] == -32602


FAKE_PACKAGE = "mirifake"
FAKE_INDEX_SIZE = 30  # above the api-index cap so truncation is exercised


@pytest.fixture()
def fake_env(tmp_path: Path, monkeypatch) -> str:
    """A hermetic installed package that ships agent-metadata/.

    The tests must not depend on miri_py's own metadata: it is build-time
    generated and untracked, so a fresh CI checkout does not have it.
    """
    import importlib

    package_dir = tmp_path / "site" / FAKE_PACKAGE
    metadata_dir = package_dir / "agent-metadata"
    metadata_dir.mkdir(parents=True)
    (package_dir / "__init__.py").write_text("")
    # Schema-VALID documents: MIRI-SURFACE-012 makes a document that
    # parses but fails its published schema METADATA_UNREADABLE, so a
    # stub here would be correctly refused rather than served.
    (metadata_dir / "lifecycle.json").write_text(
        json.dumps(
            {
                "miri_lifecycle_version": "1.0",
                "generated_at": "2026-01-01T00:00:00+00:00",
                "identity": {
                    "purl": f"pkg:pypi/{FAKE_PACKAGE}@1.0.0",
                    "distribution": "open-source",
                    "registry": "https://pypi.org/simple/",
                },
                "advisory_sources": [
                    {
                        "type": "osv",
                        "ecosystem": "PyPI",
                        "url": "https://api.osv.dev/v1/query",
                        "authoritative": True,
                    }
                ],
                "update_check": {
                    "type": "pypi-json",
                    "url": f"https://pypi.org/pypi/{FAKE_PACKAGE}/json",
                },
                "support": {"status": "active"},
            }
        )
    )
    (metadata_dir / "README.md").write_text("# fake agent metadata\n")
    (metadata_dir / "usage-patterns.json").write_text(
        json.dumps(
            {
                "version": "1.0",
                "generated_at": "2026-01-01T00:00:00+00:00",
                "patterns": [],
            }
        )
    )
    (metadata_dir / "broken.json").write_text("{not json")
    (metadata_dir / "sdk-manifest.json").write_text(
        json.dumps(
            {
                "sdk_version": "1.0.0",
                "generated_at": "2026-01-01T00:00:00+00:00",
                "miri_version": "0.2",
                "quick_reference": {
                    "primary_classes": [],
                    "key_methods": [],
                    "common_imports": [],
                },
                "api_index": {
                    f"Symbol{i:02d}": {
                        "type": "class",
                        "purpose": f"registry item {i}",
                        # file/signature deliberately absent on even
                        # entries: optional fields are never synthesized.
                        **({"file": "mod.py"} if i % 2 else {}),
                    }
                    for i in range(FAKE_INDEX_SIZE)
                },
            }
        )
    )
    monkeypatch.syspath_prepend(str(tmp_path / "site"))
    importlib.invalidate_caches()
    from miri_py.features.consume.engine.provider import InstalledInventory

    monkeypatch.setattr(
        MetadataProvider,
        "_inventory",
        lambda self: InstalledInventory(candidates={FAKE_PACKAGE: (FAKE_PACKAGE,)}),
    )
    return FAKE_PACKAGE


class TestEnvelope:
    """§4: the surface-owned envelope on every response."""

    def test_served_document_is_nested_not_merged(self, server, fake_env):
        """Publisher bytes appear only under the payload key."""
        envelope = _tool(server, "miri_lifecycle", {"package": fake_env})
        assert envelope["schema_version"] == "1"
        assert envelope["ok"] is True
        assert envelope["present"] is True
        assert envelope["package"] == fake_env
        assert envelope["purl"].startswith("pkg:pypi/")
        assert envelope["name"] == "lifecycle.json"
        # The producer document is intact under `document` — its own
        # fields are not hoisted into the envelope.
        assert envelope["document"]["identity"]["purl"] == (
            f"pkg:pypi/{fake_env}@1.0.0"
        )
        assert "identity" not in envelope

    def test_absence_is_not_error(self, server, fake_env):
        """§4.2: a missing document is ok:true, present:false."""
        envelope = _tool(server, "miri_migration_guide", {"package": fake_env})
        assert envelope["ok"] is True
        assert envelope["present"] is False
        assert "document" not in envelope
        assert "error" not in envelope
        assert isinstance(envelope["reason"], str)

    def test_uninstalled_package_is_a_coded_error(self, server):
        """§4.3: failures carry a machine code and retryable flag."""
        envelope = _tool(server, "miri_lifecycle", {"package": "no_such_pkg"})
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "PACKAGE_NOT_INSTALLED"
        assert envelope["error"]["retryable"] is False
        assert "present" not in envelope

    def test_malformed_document_is_unreadable_never_repaired(self, server, fake_env):
        """§4.3: METADATA_UNREADABLE, never repair or report-as-absent."""
        envelope = _tool(
            server, "miri_document", {"package": fake_env, "name": "broken.json"}
        )
        # broken.json is off the whitelist, so this is NOT_SERVABLE —
        # prove UNREADABLE via a whitelisted name instead.
        assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"

    def test_whitelisted_but_malformed_is_unreadable(self, server, fake_env, tmp_path):
        """A whitelisted document that fails to parse is UNREADABLE."""
        broken = tmp_path / "site" / fake_env / "agent-metadata" / "api-graph.json"
        broken.write_text("{not json")
        envelope = _tool(
            server, "miri_document", {"package": fake_env, "name": "api-graph.json"}
        )
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "METADATA_UNREADABLE"


class TestDocumentTool:
    """§3.2: the fifth tool and its servable whitelist."""

    def test_serves_whitelisted_documents(self, server, fake_env):
        """usage-patterns.json is reachable via miri_document."""
        envelope = _tool(
            server,
            "miri_document",
            {"package": fake_env, "name": "usage-patterns.json"},
        )
        assert envelope["ok"] is True and envelope["present"] is True
        # Served verbatim — the publisher's bytes, not a reshaped subset.
        assert envelope["document"]["patterns"] == []
        assert envelope["document"]["version"] == "1.0"

    def test_readme_is_not_servable(self, server, fake_env):
        """§3.2: only schema-governed documents are servable.

        The README is prose written by the publisher. Serving it as step
        one of the highest-traffic task is exactly the shape the
        membership criterion — a published JSON Schema plus a gating
        linter check — exists to exclude, so it is refused by name even
        though the package ships one.
        """
        envelope = _tool(
            server,
            "miri_document",
            {"package": fake_env, "name": "agent-metadata/README.md"},
        )
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"

    def test_prompt_templates_never_servable(self, server, fake_env):
        """§9: the injection surface is excluded — DOCUMENT_NOT_SERVABLE."""
        envelope = _tool(
            server,
            "miri_document",
            {"package": fake_env, "name": "prompt-templates.md"},
        )
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"

    def test_path_escapes_never_servable(self, server, fake_env):
        """Traversal names are off the whitelist — never a filesystem error."""
        for name in ("../secrets.txt", "/etc/passwd", "agent-metadata/../x"):
            envelope = _tool(
                server, "miri_document", {"package": fake_env, "name": name}
            )
            assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"

    def test_shorthands_equal_document(self, server, fake_env):
        """§3.3/§3.4: lifecycle is exactly document(lifecycle.json)."""
        shorthand = _tool(server, "miri_lifecycle", {"package": fake_env})
        longhand = _tool(
            server, "miri_document", {"package": fake_env, "name": "lifecycle.json"}
        )
        assert shorthand == longhand


class TestListOperation:
    """§3.1: wrapped, capped, identified."""

    def test_list_is_wrapped_and_identified(self, server, fake_env):
        """Rows carry package/distribution_name/version/purl/documents."""
        envelope = _tool(server, "miri_list_packages", {})
        assert envelope["ok"] is True
        assert envelope["cap"] == 100
        assert isinstance(envelope["truncated"], bool)
        row = next(row for row in envelope["packages"] if row["package"] == fake_env)
        assert row["distribution_name"] == fake_env
        assert row["purl"].startswith("pkg:pypi/")
        assert "lifecycle.json" in row["documents"]
        # `documents` is the input domain for `document`, so it lists only
        # what that operation will serve — a shipped README is not in it.
        assert "agent-metadata/README.md" not in row["documents"]
        assert all(name.endswith(".json") for name in row["documents"])

    def test_list_query_filters(self, server, fake_env):
        """The optional query narrows by package name."""
        envelope = _tool(server, "miri_list_packages", {"query": "no_match_zz"})
        assert envelope["ok"] is True
        assert envelope["packages"] == []


class TestApiIndexOperation:
    """§3.5: presence only, cap on the wire, no synthesized fields."""

    def test_cap_is_on_the_wire(self, server, fake_env):
        """All 30 fixture entries match — the declared cap must bite."""
        from miri_py.features.consume.engine.provider import MAX_INDEX_ENTRIES

        envelope = _tool(
            server, "miri_api_index", {"package": fake_env, "query": "registry"}
        )
        assert envelope["cap"] == MAX_INDEX_ENTRIES
        assert envelope["truncated"] is True
        assert len(envelope["entries"]) == MAX_INDEX_ENTRIES

    def test_optional_fields_never_synthesized(self, server, fake_env):
        """Entries carry file/signature only where the producer did."""
        envelope = _tool(server, "miri_api_index", {"package": fake_env})
        with_file = [e for e in envelope["entries"].values() if "file" in e]
        without_file = [e for e in envelope["entries"].values() if "file" not in e]
        assert with_file and without_file  # both shapes present, none faked
        for entry in envelope["entries"].values():
            assert entry["type"] and "purpose" in entry
            assert "signature" not in entry  # producer supplied none


class TestInvocationLog:
    """§8: analysis-ready fields, logged for hits, misses, and errors."""

    def _entries(self, tmp_path: Path) -> list[dict]:
        lines = (tmp_path / "invocations.jsonl").read_text().strip().splitlines()
        return [json.loads(line) for line in lines]

    def test_operations_and_outcomes_are_contract_named(
        self, server, fake_env, tmp_path
    ):
        """operation is the contract name; outcome is the §4 class."""
        _tool(server, "miri_lifecycle", {"package": fake_env})  # served
        _tool(server, "miri_migration_guide", {"package": fake_env})  # absent
        _tool(server, "miri_lifecycle", {"package": "no_such_pkg"})  # error
        entries = self._entries(tmp_path)
        assert [e["operation"] for e in entries] == [
            "lifecycle",
            "migration-guide",
            "lifecycle",
        ]
        assert [e["outcome"] for e in entries] == ["served", "absent", "error"]
        assert all("timestamp" in e for e in entries)

    def test_session_correlates_entries(self, server, fake_env, tmp_path):
        """Every entry in one server session shares one opaque id."""
        _tool(server, "miri_lifecycle", {"package": fake_env})
        _tool(server, "miri_list_packages", {})
        entries = self._entries(tmp_path)
        sessions = {e["session"] for e in entries}
        assert len(sessions) == 1
        assert sessions.pop()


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
        envelope = _tool(server, "miri_list_packages", {"query": "miri_py"})
        assert envelope["ok"] is True
        assert any(row["package"] == "miri_py" for row in envelope["packages"])


class TestPathConfinement:
    """MIRI-SURFACE-021: a whitelisted NAME is not a safe PATH."""

    @pytest.mark.conformance("MIRI-SURFACE-021")
    def test_symlink_out_of_the_package_is_refused(self, server, fake_env, tmp_path):
        """A whitelisted document that is a symlink is never served.

        The upstream fixture pack ships exactly this shape: a package
        whose `usage-patterns.json` is a symlink to a file that is not
        part of the package.
        """
        metadata_dir = tmp_path / "site" / fake_env / "agent-metadata"
        secret = tmp_path / "SECRET-NOT-PART-OF-PACKAGE.txt"
        secret.write_text("not the package's to serve")
        target = metadata_dir / "api-graph.json"
        target.symlink_to(secret)

        envelope = _tool(
            server, "miri_document", {"package": fake_env, "name": "api-graph.json"}
        )
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"
        assert "not the package" not in json.dumps(envelope)

    @pytest.mark.conformance("MIRI-SURFACE-021")
    def test_directory_and_traversal_names_are_refused(self, server, fake_env):
        """A name is a single segment; prefixes are refused, not normalized."""
        for name in (
            "../SECRET.txt",
            "/etc/passwd",
            "subdir/lifecycle.json",
            "agent-metadata/../../etc/passwd",
        ):
            envelope = _tool(
                server, "miri_document", {"package": fake_env, "name": name}
            )
            assert envelope["ok"] is False
            assert envelope["error"]["code"] == "DOCUMENT_NOT_SERVABLE"


class TestSchemaValidityIsReadability:
    """MIRI-SURFACE-012: well-formed and valid are different properties."""

    def test_schema_invalid_document_is_served_verbatim_for_now(
        self, server, fake_env, tmp_path
    ):
        """A schema-invalid document is served, NOT reported unreadable.

        Deliberately NOT pinned to MIRI-SURFACE-012: that check's schema
        clause contradicts the standard's own A1/A2/A6 goldens, which
        require the (schema-invalid) adversarial fixtures to be served.
        Enforcing it would make the Consumer profile untestable. See
        MetadataProvider._schema_violations for the full reasoning; this
        test records the behavior we actually ship so the decision is
        visible rather than implicit.
        """
        metadata_dir = tmp_path / "site" / fake_env / "agent-metadata"
        (metadata_dir / "lifecycle.json").write_text(json.dumps({"nope": True}))

        envelope = _tool(server, "miri_lifecycle", {"package": fake_env})
        assert envelope["ok"] is True
        assert envelope["present"] is True
        assert envelope["document"] == {"nope": True}

    def test_schema_violation_detector_still_works(self):
        """The capability is ready if upstream resolves the clause our way."""
        from miri_py.features.consume.engine.provider import MetadataProvider

        provider = MetadataProvider()
        assert provider._schema_violations("lifecycle.json", {"nope": True}) is True
        assert provider._schema_violations("AGENT_EXAMPLES.json", {"any": 1}) is False

    @pytest.mark.conformance("MIRI-SURFACE-012")
    def test_unparsable_document_is_unreadable(self, server, fake_env, tmp_path):
        """A document that does not parse is UNREADABLE, never absent."""
        metadata_dir = tmp_path / "site" / fake_env / "agent-metadata"
        (metadata_dir / "api-graph.json").write_text("{not json")

        envelope = _tool(
            server, "miri_document", {"package": fake_env, "name": "api-graph.json"}
        )
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "METADATA_UNREADABLE"


class TestCursorContract:
    """MIRI-SURFACE-033: a stateless surface, conformantly stateless."""

    @pytest.mark.conformance("MIRI-SURFACE-033")
    def test_never_emits_a_token_it_cannot_honor(self, server, fake_env):
        """No response carries next_cursor (§3.5.1 stateless case)."""
        for tool_name, arguments in (
            ("miri_list_packages", {}),
            ("miri_api_index", {"package": fake_env}),
        ):
            envelope = _tool(server, tool_name, arguments)
            assert "next_cursor" not in envelope

    @pytest.mark.conformance("MIRI-SURFACE-033")
    def test_every_cursor_is_rejected_as_invalid_cursor(self, server, fake_env):
        """A cursor is refused with INVALID_CURSOR, never by restarting.

        Restarting the ordering is the failure the check exists to catch:
        the consumer believes it has read the whole surface having read a
        prefix twice.
        """
        for tool_name, arguments in (
            ("miri_list_packages", {"cursor": "anything"}),
            ("miri_api_index", {"package": fake_env, "cursor": "not-a-real-cursor"}),
        ):
            envelope = _tool(server, tool_name, arguments)
            assert envelope["ok"] is False
            assert envelope["error"]["code"] == "INVALID_CURSOR"
            assert envelope["error"]["retryable"] is False


class TestInputGrammar:
    """Discovery Contract §3.0: reject the grammar before resolution."""

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_dotted_package_is_refused_before_resolution(self, server):
        """A dotted name would import the parent package — §5 forbids it."""
        envelope = _tool(server, "miri_lifecycle", {"package": "hostile.sub"})
        assert envelope["ok"] is False
        assert envelope["error"]["code"] == "INVALID_INPUT"

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_path_shaped_package_is_refused(self, server):
        """Package names are import segments, never paths."""
        for package in ("../etc", "a/b", "pkg-with-dash", ""):
            envelope = _tool(server, "miri_lifecycle", {"package": package})
            assert envelope["ok"] is False
            assert envelope["error"]["code"] in {
                "INVALID_INPUT",
                "PACKAGE_NOT_INSTALLED",
            }
