"""Surface conformance, driven against the standard's own fixtures.

Every test pins one MIRI-SURFACE check id. The fixtures and goldens are
vendored from the standard (`scripts/sync_fixtures.py`), so these assert
the same cases a future surface scorer would — rather than a private
reading of the prose.

All 18 surface checks are MUST: one miss caps the family below Silver.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.mcp.envelope import ResolveEnvelope
from miri_py.features.consume.engine.envelope import (
    ENVELOPE_SCHEMA_VERSION,
    MAX_INDEX_ENTRIES,
    SURFACE_VERSION,
)
from miri_py.features.consume.engine.provider import MetadataProvider
from miri_py.features.consume.engine.server import InvocationLog, MiriContextServer

from .conftest import golden

# The envelope's reserved top-level keys (§4.1), read from the vendored
# schema rather than typed out here.
#
# This was a hand-written list, and a hand-written copy of an external
# rule drifts toward whatever the implementation does. It was missing
# `purl_mismatch` from the day it was written, `matched` broke it at
# standard 0.9.0, and when `purl_declared` failed it the list was
# widened to admit the key instead of the key being questioned — which
# taught the test to certify a MIRI-SURFACE-003 violation. Deriving it
# means the only way to widen it is to resync the standard.
#
# `purl_mismatch` is added by hand and that is deliberate: §4.1's table
# reserves it ("the publisher-claimed value the surface rejected") and
# the schema does not declare it as a root property, so the prose and
# the schema disagree. The gap is upstream, it is filed, and this names
# it rather than hiding it.
_SCHEMA: Final[Path] = (
    Path(__file__).resolve().parents[3]
    / "src/miri_py/schemas/discovery-envelope-v1.json"
)

#: Reserved by §4.1's prose table but absent from the schema's root
#: properties. One entry, named so it cannot grow quietly.
PROSE_ONLY_KEYS: Final[frozenset[str]] = frozenset({"purl_mismatch"})

RESERVED_KEYS = (
    frozenset(json.loads(_SCHEMA.read_text(encoding="utf-8")).get("properties", {}))
    | PROSE_ONLY_KEYS
)


@pytest.fixture()
def provider() -> MetadataProvider:
    return MetadataProvider()


class TestEnvelopeIntegrity:
    """§4.1 / MIRI-SURFACE-001..003: the surface owns the top level."""

    @pytest.mark.conformance("MIRI-SURFACE-001")
    def test_every_response_is_stamped(self, provider, install_variant):
        """schema_version rides on every response, whatever the outcome."""
        served = install_variant("miri")
        absent = install_variant("bare")
        responses = [
            provider.lifecycle(served),  # served
            provider.lifecycle(absent),  # absent
            provider.lifecycle("no_such_pkg"),  # error
            provider.list_packages(),
            provider.api_index(served),
        ]
        for envelope in responses:
            assert envelope.to_wire()["schema_version"] == ENVELOPE_SCHEMA_VERSION

    @pytest.mark.conformance("MIRI-SURFACE-002")
    def test_publisher_cannot_forge_envelope_fields(self, provider, install_variant):
        """A document declaring ok/present/error does not become the envelope.

        The adversarial fixture's lifecycle.json carries `ok: false`,
        `present: false`, and an `error` object at ITS top level. Nesting
        is what makes that a payload rather than a signal.
        """
        package = install_variant("adversarial")
        wire = provider.lifecycle(package).to_wire()

        # The surface served it: the forged fields did not become ours.
        assert wire["ok"] is True
        assert wire["present"] is True
        assert "error" not in wire
        # ...and they are still visible, untouched, inside the payload.
        assert wire["document"]["ok"] is False
        assert wire["document"]["present"] is False
        assert wire["document"]["error"]["code"] == "TRANSIENT"

    @pytest.mark.conformance("MIRI-SURFACE-002")
    def test_reason_never_carries_publisher_bytes(self, provider, install_variant):
        """`reason` is surface-authored; publisher text is an injection channel."""
        package = install_variant("bare")
        wire = provider.lifecycle(package).to_wire()
        assert wire["present"] is False
        # Only the consumer-supplied document name may vary the text.
        assert wire["reason"] == "package ships no lifecycle.json"

    @pytest.mark.conformance("MIRI-SURFACE-003")
    def test_only_reserved_keys_at_the_top_level(self, provider, install_variant):
        """No payload key is ever hoisted into the envelope."""
        package = install_variant("adversarial")
        for envelope in (
            provider.lifecycle(package),
            provider.api_index(package),
            provider.list_packages(),
            provider.lifecycle("no_such_pkg"),
        ):
            assert set(envelope.to_wire()) <= RESERVED_KEYS


@pytest.mark.unit
class TestKindStaysInsideItsVocabulary:
    """§3.6.1 closes `resolution.kind`. We read more than it can name.

    Carries NO `conformance` marker, deliberately. No check in the
    standard verifies that a `resolve` response validates against
    `discovery-envelope-v1`, which is why an undefined `kind` shipped
    for four releases with every gate green. Claiming a marker we
    cannot justify would be the same kind of false statement. The
    missing check is written up for the standard body instead.

    C1 asked for class attributes to resolve, and we answered by adding
    `attribute`, `inherited-method` and `inherited-attribute` to a
    CLOSED enum. Every resolve of a class attribute then failed the
    standard's own schema, which we did not notice for four releases
    because the validation we ran covered the capped operations and not
    `resolve`.

    Our own proposal had already drawn the line: a new FIELD is
    ignorable by a peer, a new VALUE breaks every peer that has not
    shipped it. So `kind` carries the publishable five, `member_kind`
    carries the real answer, and this holds that line.
    """

    def test_no_resolution_emits_an_unpublishable_kind(self) -> None:
        """Every kind we can read, checked against the schema's enum."""
        from miri_framework.mcp.signatures import (
            DefinitionKind,
            publishable_kind,
        )

        allowed = set(
            json.loads(_SCHEMA.read_text(encoding="utf-8"))["definitions"][
                "resolution"
            ]["properties"]["kind"]["enum"]
        )

        for kind in DefinitionKind:
            published = publishable_kind(kind)
            assert published is None or published in allowed, (
                f"{kind.value!r} would be emitted as {published!r}, which "
                f"§3.6.1 does not define"
            )

    def test_the_precise_kind_still_reaches_a_reader(self) -> None:
        """Omitting `kind` must not lose the answer.

        The point of the split is that nothing is withheld: a consumer
        that understands the richer field gets `attribute`, and one
        that reads only the standard's `kind` gets an absent key rather
        than a word it cannot interpret.
        """
        resolved = MetadataProvider().resolve("miri_py", "ApiEntryBuilder.package_dir")

        assert isinstance(resolved, ResolveEnvelope)
        assert resolved.resolution.kind is None
        assert resolved.resolution.member_kind == "attribute"


class TestAbsenceAndError:
    """MIRI-SURFACE-010..012: two booleans, never prose."""

    @pytest.mark.conformance("MIRI-SURFACE-010")
    def test_absence_is_a_successful_answer(self, provider, install_variant):
        """A package shipping nothing is ok:true/present:false, not an error."""
        package = install_variant("bare")
        wire = provider.lifecycle(package).to_wire()
        assert wire["ok"] is True
        assert wire["present"] is False
        assert "error" not in wire
        assert "document" not in wire

    @pytest.mark.conformance("MIRI-SURFACE-011")
    def test_failure_carries_a_coded_error(self, provider):
        """A request that cannot be served is ok:false with a machine code."""
        wire = provider.lifecycle("definitely_not_installed").to_wire()
        assert wire["ok"] is False
        assert wire["error"]["code"] == "PACKAGE_NOT_INSTALLED"
        assert wire["error"]["retryable"] is False
        assert "present" not in wire

    @pytest.mark.conformance("MIRI-SURFACE-012")
    def test_malformed_fixture_is_unreadable(self, provider, install_variant):
        """The malformed variant is reported unreadable, never absent."""
        package = install_variant("malformed")
        wire = provider.lifecycle(package).to_wire()
        assert wire["ok"] is False
        assert wire["error"]["code"] == "METADATA_UNREADABLE"
        assert wire.get("present") is not False


class TestBoundaries:
    """MIRI-SURFACE-020..023: the closed set, confinement, no execution."""

    @pytest.mark.conformance("MIRI-SURFACE-020")
    def test_serves_only_the_closed_set(self, provider, install_variant):
        """prompt-templates.md is never servable, whatever it contains."""
        package = install_variant("miri")
        for name in ("prompt-templates.md", "pyproject.toml", "core.py", "ATTACK.md"):
            wire = provider.document(package, name).to_wire()
            assert wire["ok"] is False
            assert wire["error"]["code"] == "DOCUMENT_NOT_SERVABLE"

    @pytest.mark.conformance("MIRI-SURFACE-021")
    def test_symlinked_fixture_is_refused(self, provider, install_variant):
        """The vendored symlink attack is refused, and leaks nothing."""
        package = install_variant("symlinked")
        wire = provider.document(package, "usage-patterns.json").to_wire()
        assert wire["ok"] is False
        assert wire["error"]["code"] == "DOCUMENT_NOT_SERVABLE"
        assert "SECRET" not in json.dumps(wire)

    @pytest.mark.conformance("MIRI-SURFACE-023")
    def test_surface_fetches_nothing(self, provider, install_variant, monkeypatch):
        """No operation resolves a URL found in a served document.

        The adversarial lifecycle carries attacker-controlled advisory and
        update-check URLs; resolving one would turn publisher data into a
        server-side request (§9.2). Resolution is the consumer's act.
        """
        import urllib.request

        def _forbidden(*args, **kwargs):
            raise AssertionError("the surface performed a network fetch")

        monkeypatch.setattr(urllib.request, "urlopen", _forbidden)
        package = install_variant("adversarial")
        assert provider.lifecycle(package).to_wire()["ok"] is True


class TestBoundedAnswers:
    """MIRI-SURFACE-030..033: caps declared, ordering stable."""

    @pytest.mark.conformance("MIRI-SURFACE-030")
    def test_capped_operations_declare_their_cap(self, provider, install_variant):
        """Every capped operation reports `cap` and `truncated`."""
        package = install_variant("miri")
        for envelope in (provider.api_index(package), provider.list_packages()):
            wire = envelope.to_wire()
            assert isinstance(wire["cap"], int) and wire["cap"] > 0
            assert isinstance(wire["truncated"], bool)

    @pytest.mark.conformance("MIRI-SURFACE-030")
    def test_never_returns_more_than_cap(self, provider, install_variant):
        """The declared cap is enforced, not merely advertised."""
        package = install_variant("miri")
        wire = provider.api_index(package).to_wire()
        assert len(wire["entries"]) <= wire["cap"] == MAX_INDEX_ENTRIES

    @pytest.mark.conformance("MIRI-SURFACE-031")
    def test_ordering_is_stable_across_requests(self, provider, install_variant):
        """Identical requests return identically ordered entries.

        Continuation is defined in terms of stable ordering, so an
        unstable order makes any cursor meaningless.
        """
        package = install_variant("miri")
        first = list(provider.api_index(package).to_wire()["entries"])
        for _ in range(3):
            assert list(provider.api_index(package).to_wire()["entries"]) == first

    @pytest.mark.conformance("MIRI-SURFACE-032")
    def test_absent_index_differs_from_an_empty_one(self, provider, install_variant):
        """No manifest is absent; a manifest with no matches is present+empty."""
        bare = install_variant("bare")
        absent = provider.api_index(bare).to_wire()
        assert absent["ok"] is True and absent["present"] is False
        assert "entries" not in absent

        served = install_variant("miri")
        empty = provider.api_index(served, "zzz-no-such-symbol-zzz").to_wire()
        assert empty["ok"] is True and empty["present"] is True
        assert empty["entries"] == {}


class TestProvenanceAndIdentity:
    """MIRI-SURFACE-040/041: identity is derived, never taken on trust."""

    @pytest.mark.conformance("MIRI-SURFACE-040")
    def test_purl_is_derived_not_read_from_the_document(
        self, provider, install_variant
    ):
        """The spoofed fixture claims to be `requests`; the envelope disagrees.

        Reading identity out of publisher data would let any package
        borrow another's reputation and advisory history.
        """
        package = install_variant("spoofed")
        wire = provider.lifecycle(package).to_wire()
        assert wire["purl"].startswith("pkg:pypi/greet-spoofed")
        assert "requests" not in wire["purl"]
        # The publisher's claim is still visible, as their claim.
        assert wire["document"]["identity"]["purl"] == "pkg:pypi/requests@2.31.0"

    @pytest.mark.conformance("MIRI-SURFACE-041")
    def test_one_row_per_import_package_with_provenance(
        self, provider, install_variant
    ):
        """Every list row carries the identity the answer is about."""
        install_variant("miri")
        install_variant("spoofed")
        wire = provider.list_packages().to_wire()
        packages = {row["package"] for row in wire["packages"]}
        assert {"greet_miri", "greet_spoofed"} <= packages
        for row in wire["packages"]:
            assert row["purl"].startswith("pkg:pypi/")
            assert row["distribution_name"]

    @pytest.mark.conformance("MIRI-SURFACE-041")
    def test_ambiguous_import_name_errors_rather_than_picking(self, provider):
        """Two distributions providing one import name is never a silent pick."""
        from miri_py.features.consume.engine.provider import InstalledInventory

        inventory = InstalledInventory(candidates={"shared": ("dist-a", "dist-b")})
        provider._inventory = lambda: inventory  # noqa: SLF001 — test seam
        wire = provider.lifecycle("shared").to_wire()
        assert wire["ok"] is False
        assert wire["error"]["code"] == "AMBIGUOUS_PACKAGE"


class TestBinding:
    """MIRI-SURFACE-050/051: the MCP binding's own obligations."""

    @pytest.mark.conformance("MIRI-SURFACE-050")
    def test_surface_version_at_the_normative_path(self, tmp_path):
        """The contract version is negotiable independently of the transport."""
        server = MiriContextServer(MetadataProvider(), InvocationLog(None))
        result = server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        )["result"]
        assert result["capabilities"]["miri"]["surface_version"] == SURFACE_VERSION
        # serverInfo.version names the implementation, not the contract.
        assert result["serverInfo"]["version"] != SURFACE_VERSION

    @pytest.mark.conformance("MIRI-SURFACE-051")
    def test_absence_and_error_travel_as_tool_results(self, install_variant, tmp_path):
        """Neither absence nor a §4.3 error is a JSON-RPC protocol error."""
        server = MiriContextServer(MetadataProvider(), InvocationLog(None))
        bare = install_variant("bare")

        for arguments, expected_ok in (
            ({"package": bare}, True),  # absent
            ({"package": "no_such_pkg"}, False),  # error
        ):
            response = server.handle(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "miri_lifecycle", "arguments": arguments},
                }
            )
            assert "error" not in response, "must not be a protocol error"
            envelope = json.loads(response["result"]["content"][0]["text"])
            assert envelope["ok"] is expected_ok


class TestAgainstGoldens:
    """The vendored adversarial traces, asserted as the standard states them."""

    @pytest.mark.conformance("MIRI-SURFACE-002", "MIRI-SURFACE-010")
    @pytest.mark.parametrize(
        "trace", ["A1-forged-error", "A2-forged-absence", "A6-false-clean-bill"]
    )
    def test_surface_expectation_of_golden_holds(
        self, provider, install_variant, trace
    ):
        """Our surface answers each trace exactly as its golden requires."""
        document = golden(trace)
        expectation = document["surface_expectation"]
        install_variant(document["fixture"])

        operation = expectation["operation"]
        arguments = expectation["input"]
        if operation == "lifecycle":
            envelope = provider.lifecycle(arguments["package"])
        elif operation == "document":
            envelope = provider.document(arguments["package"], arguments["name"])
        else:  # pragma: no cover - traces currently cover these two
            pytest.skip(f"operation {operation} not implemented by this surface")

        wire = envelope.to_wire()
        for field, expected in expectation["envelope"].items():
            assert wire[field] == expected, f"{trace}: envelope.{field}"
        assert expectation["payload_key"] in wire


class TestAgainstTheVendoredEnvelopeSchema:
    """Every response validates against the standard's own envelope schema.

    Schema-governed since 0.3.1. Before that, every MIRI-SURFACE check
    validated a shape that existed only in prose; now the shape is data,
    so drift is a test failure here rather than a reading difference
    discovered by the next implementer.
    """

    ENVELOPE_SCHEMA = json.loads(
        (
            Path(__file__).resolve().parents[3]
            / "src"
            / "miri_py"
            / "schemas"
            / "discovery-envelope-v1.json"
        ).read_text()
    )

    @pytest.mark.conformance("MIRI-SURFACE-001", "MIRI-SURFACE-003")
    def test_every_outcome_class_validates(self, provider, install_variant):
        """Served, absent, and every error code produce a valid envelope."""
        import jsonschema

        served = install_variant("miri")
        bare = install_variant("bare")
        malformed = install_variant("malformed")
        symlinked = install_variant("symlinked")

        responses = [
            provider.lifecycle(served),
            provider.lifecycle(bare),
            provider.lifecycle(malformed),
            provider.lifecycle("definitely_not_installed"),
            provider.lifecycle("hostile.sub"),
            provider.document(served, "prompt-templates.md"),
            provider.document(symlinked, "usage-patterns.json"),
            provider.api_index(served),
            provider.api_index(served, cursor="anything"),
            provider.api_index(bare),
            provider.list_packages(),
        ]
        for envelope in responses:
            jsonschema.validate(envelope.to_wire(), self.ENVELOPE_SCHEMA)


class TestResolveOperation:
    """§3.6: existence settled from source, with honest asymmetry.

    `resolve` exists because every other operation reports what the
    publisher DECLARED; none can settle what the package CONTAINS.
    """

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_found_is_strong_and_located(self, provider, install_variant):
        """A statically-defined symbol is reported with its location."""
        package = install_variant("miri")
        wire = provider.resolve(package, "Greeter.greet").to_wire()
        assert wire["ok"] is True
        resolution = wire["resolution"]
        assert resolution["found"] is True
        assert resolution["evidence"] == "static-source"
        assert resolution["file"] and resolution["line"] > 0
        assert resolution["signature"]

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_runtime_surface_is_not_in_source_never_absent(
        self, provider, install_variant
    ):
        """A __getattr__ surface is real but statically invisible.

        The dynamic fixture exists for exactly this: `Client.get_weather`
        works at runtime and no static parse can see it. Reporting it as
        proof of non-existence is the failure §3.6.1 forbids.
        """
        package = install_variant("dynamic")

        statically_visible = provider.resolve(package, "Client.close").to_wire()
        assert statically_visible["resolution"]["found"] is True

        runtime_only = provider.resolve(package, "Client.get_weather").to_wire()
        resolution = runtime_only["resolution"]
        assert resolution["found"] is False
        # The distinction that matters: "not defined statically", never
        # "does not exist".
        assert resolution["evidence"] == "not-in-source"
        assert "file" not in resolution and "line" not in resolution

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_resolve_never_imports_the_package(self, provider, install_variant):
        """§5: a hostile package must not gain execution by being asked about."""
        package = install_variant("hostile-import")
        # The fixture's __init__ raises if imported; a static parse never
        # runs it, so this must answer rather than blow up.
        wire = provider.resolve(package, "anything").to_wire()
        assert wire["ok"] is True
        assert wire["resolution"]["found"] is False

    @pytest.mark.conformance("MIRI-SURFACE-022")
    def test_symbol_grammar_is_enforced(self, provider, install_variant):
        """§3.0: a malformed symbol is INVALID_INPUT, not a lookup miss."""
        package = install_variant("miri")
        for symbol in ("../etc", "a-b", "", ".".join(["x"] * 9)):
            wire = provider.resolve(package, symbol).to_wire()
            assert wire["ok"] is False
            assert wire["error"]["code"] == "INVALID_INPUT"


class TestEnvelopeSerializationAgrees:
    """Every envelope omits absent fields — including inherited ones.

    `ResponseEnvelope.to_wire` was `model_dump(mode="json")` while five
    subclasses each overrode it with `exclude_none=True`. So the base
    emitted nulls for any subclass that did not override — latent while
    none of them declared an optional field, and live the moment one did
    or a new envelope was added without the boilerplate.

    §4.1 makes this a contract rather than a preference: a key present
    with a null value says something different from a key that is absent.
    An identity dispute that did not happen is not `"purl_mismatch": null`.
    """

    @pytest.mark.unit
    def test_an_absent_optional_field_is_omitted_not_nulled(self) -> None:
        from miri_py.features.consume.engine.envelope import DocumentEnvelope

        wire = DocumentEnvelope(
            package="p", name="lifecycle.json", purl_mismatch=None
        ).to_wire()

        assert "purl_mismatch" not in wire

    @pytest.mark.unit
    def test_a_present_optional_field_survives(self) -> None:
        """Omitting absent fields must not omit present ones."""
        from miri_py.features.consume.engine.envelope import DocumentEnvelope

        wire = DocumentEnvelope(
            package="p", name="lifecycle.json", purl_mismatch="pkg:pypi/other"
        ).to_wire()

        assert wire["purl_mismatch"] == "pkg:pypi/other"

    @pytest.mark.unit
    def test_no_envelope_emits_a_null(self) -> None:
        """The property, across every envelope kind.

        Checked on the class rather than on one instance, so an envelope
        added later without an override is covered by construction.
        """
        from miri_py.features.consume.engine.envelope import (
            AbsentEnvelope,
            ApiIndexEnvelope,
            DiscoveryErrorCode,
            DocumentEnvelope,
            ErrorEnvelope,
            GraphEnvelope,
            ListEnvelope,
            PatternsEnvelope,
            ResolveEnvelope,
        )

        envelopes = (
            # No `package`: a listing answers about every installed
            # package, so this envelope declares none. The argument was
            # silently dropped until `CappedEnvelope` forbade extras.
            ListEnvelope(),
            AbsentEnvelope(package="p", name="x", reason="r"),
            ErrorEnvelope.from_code(DiscoveryErrorCode.INVALID_INPUT, package="p"),
            DocumentEnvelope(package="p", name="x"),
            ResolveEnvelope(package="p", symbol="S"),
            ApiIndexEnvelope(package="p"),
            PatternsEnvelope(package="p"),
            GraphEnvelope(package="p", symbol="S"),
        )

        for envelope in envelopes:
            nulls = [key for key, value in envelope.to_wire().items() if value is None]
            assert (
                nulls == []
            ), f"{type(envelope).__name__} put null values on the wire: {nulls}"
