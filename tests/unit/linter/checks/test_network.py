"""Unit tests for the network-required checks (005, 026, 027) — wire stubbed."""

import json
from http import HTTPStatus
from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.linter.checks.implementations import network as network_module
from miri_py.linter.checks.implementations.network import FetchResult
from miri_py.linter.checks.runner import LinterCapabilities, run_checks
from tests.unit.linter.checks.test_identity_security import (
    LIFECYCLE_MEMBER,
    VALID_LIFECYCLE,
)
from tests.unit.linter.checks.test_implementations import build_wheel

NETWORK = LinterCapabilities(network=True)


def stub_fetch(monkeypatch, responses: dict) -> list:
    """Stub http_fetch with canned URL→(status, body) responses.

    Args:
        monkeypatch: The pytest monkeypatch fixture.
        responses: Mapping of URL substring to (status, body).

    Returns:
        A list that records every fetched URL.
    """
    fetched: list = []

    def fake_fetch(url: str, accept: str | None = None) -> FetchResult:
        """Return the canned response whose key appears in the URL."""
        fetched.append(url)
        for fragment, (status, body) in responses.items():
            if fragment in url:
                return FetchResult(status=status, body=body)
        return FetchResult(status=HTTPStatus.NOT_FOUND, body="")

    monkeypatch.setattr(network_module, "http_fetch", fake_fetch)
    return fetched


def lifecycle_with(extra: dict, support_extra: dict | None = None) -> str:
    """A valid lifecycle document with top-level and support additions."""
    document = json.loads(json.dumps(VALID_LIFECYCLE))
    document.update(extra)
    if support_extra:
        document["support"].update(support_extra)
    return json.dumps(document)


def outcome_map_net(wheel_path: Path, registry: CheckRegistry) -> dict:
    """Run all checks with the network capability enabled."""
    return {
        outcome.check_id: outcome
        for outcome in run_checks(wheel_path, registry, NETWORK)
    }


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestAttestations:
    """MIRI-PY-005 against the (stubbed) PyPI integrity API."""

    def test_provenance_present_passes(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A 200 from the integrity API passes 005."""
        stub_fetch(monkeypatch, {"/integrity/": (200, "{}")})
        outcomes = outcome_map_net(build_wheel(tmp_path), registry)
        assert outcomes["MIRI-PY-005"].status is OutcomeStatus.PASSED

    def test_no_provenance_fails(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A 404 means no attestations were published."""
        fetched = stub_fetch(monkeypatch, {"/integrity/": (404, "")})
        outcomes = outcome_map_net(build_wheel(tmp_path), registry)
        outcome = outcomes["MIRI-PY-005"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "PEP 740" in outcome.violations[0].message
        assert any("example-pkg/1.2.0" in url for url in fetched)


@pytest.mark.unit
class TestVex:
    """MIRI-PY-026: the vex URL must serve a real VEX document."""

    def test_absent_vex_passes(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """No vex declared → if-present check passes without fetching."""
        fetched = stub_fetch(monkeypatch, {})
        wheel = build_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE)})
        outcomes = outcome_map_net(wheel, registry)
        assert outcomes["MIRI-PY-026"].status is OutcomeStatus.PASSED
        assert not any("vex" in url for url in fetched)

    def test_openvex_document_passes(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """An OpenVEX @context at the URL satisfies 026."""
        stub_fetch(
            monkeypatch,
            {
                "vex.example": (
                    200,
                    json.dumps(
                        {"@context": "https://openvex.dev/ns/v0.2.0", "statements": []}
                    ),
                )
            },
        )
        wheel = build_wheel(
            tmp_path,
            {LIFECYCLE_MEMBER: lifecycle_with({"vex": "https://vex.example/doc.json"})},
        )
        assert (
            outcome_map_net(wheel, registry)["MIRI-PY-026"].status
            is OutcomeStatus.PASSED
        )

    def test_non_vex_document_fails(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A random JSON page is not a VEX document."""
        stub_fetch(monkeypatch, {"vex.example": (200, json.dumps({"hello": "world"}))})
        wheel = build_wheel(
            tmp_path,
            {LIFECYCLE_MEMBER: lifecycle_with({"vex": "https://vex.example/doc.json"})},
        )
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-026"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "neither OpenVEX nor CycloneDX" in outcome.violations[0].message


@pytest.mark.unit
class TestSecurityPolicy:
    """MIRI-PY-027: policy declared and resolvable."""

    def test_resolvable_policy_passes(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A 200 at the declared policy URL passes 027."""
        stub_fetch(monkeypatch, {"SECURITY.md": (200, "# Security")})
        wheel = build_wheel(
            tmp_path,
            {
                LIFECYCLE_MEMBER: lifecycle_with(
                    {}, {"security_policy": "https://x.example/SECURITY.md"}
                )
            },
        )
        assert (
            outcome_map_net(wheel, registry)["MIRI-PY-027"].status
            is OutcomeStatus.PASSED
        )

    def test_undeclared_policy_fails(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """No security_policy in support is a violation of this SHOULD."""
        stub_fetch(monkeypatch, {})
        wheel = build_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(VALID_LIFECYCLE)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-027"]
        assert outcome.status is OutcomeStatus.FAILED

    def test_dead_policy_url_fails(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A 404 at the policy URL fails 027."""
        stub_fetch(monkeypatch, {"SECURITY.md": (404, "")})
        wheel = build_wheel(
            tmp_path,
            {
                LIFECYCLE_MEMBER: lifecycle_with(
                    {}, {"security_policy": "https://x.example/SECURITY.md"}
                )
            },
        )
        assert (
            outcome_map_net(wheel, registry)["MIRI-PY-027"].status
            is OutcomeStatus.FAILED
        )


@pytest.mark.unit
class TestFetchSchemeValidation:
    """Metadata-supplied URLs must never open local files."""

    def test_file_scheme_rejected(self):
        """A file:// URL is refused without touching the filesystem."""
        from miri_py.linter.checks.implementations.network import http_fetch

        result = http_fetch("file:///etc/passwd")
        assert result.status == 0
        assert result.body == ""


@pytest.mark.unit
class TestAttestationScope:
    """MIRI-PY-005 consults the wheel's declared identity block."""

    def test_private_distribution_is_not_applicable(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A private distribution has no public index; 005 must skip, not 404."""
        fetched = stub_fetch(monkeypatch, {})
        lifecycle = json.loads(json.dumps(VALID_LIFECYCLE))
        lifecycle["identity"]["distribution"] = "private"
        lifecycle["identity"]["registry"] = "https://pypi.acme.internal/simple/"
        wheel = build_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(lifecycle)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-005"]
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        assert not any("/integrity/" in url for url in fetched)

    def test_declared_registry_replaces_pypi_default(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """identity.registry is queried instead of the hardcoded pypi.org."""
        fetched = stub_fetch(monkeypatch, {"pypi.acme.example/integrity/": (200, "{}")})
        lifecycle = json.loads(json.dumps(VALID_LIFECYCLE))
        lifecycle["identity"]["registry"] = "https://pypi.acme.example/simple/"
        wheel = build_wheel(tmp_path, {LIFECYCLE_MEMBER: json.dumps(lifecycle)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-005"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations
        integrity_urls = [url for url in fetched if "/integrity/" in url]
        assert integrity_urls
        assert all("pypi.acme.example" in url for url in integrity_urls)


GUIDE_MEMBER = "example_pkg/agent-metadata/migration-guide.json"

VALID_GUIDE = {
    "from_version": "1.1.x",
    "to_version": "1.2.0",
    "migration_type": "minor",
    "generated_at": "2026-08-18T12:00:00Z",
    "summary": {"breaking_changes": 0, "new_features": 1, "deprecations": 0},
}


def versions_response(*versions: str) -> tuple:
    """A PEP 691 simple-index JSON response listing the given versions."""
    return (200, json.dumps({"versions": list(versions)}))


@pytest.mark.unit
class TestMigrationGuideNetwork:
    """MIRI-PY-009's non-initial-release trigger against the simple index."""

    SIMPLE = "/simple/example-pkg/"

    def test_non_initial_release_without_guide_fails(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """Published priors + no guide = the MUST violation, not a free pass."""
        stub_fetch(monkeypatch, {self.SIMPLE: versions_response("1.0.0", "1.1.0")})
        outcome = outcome_map_net(build_wheel(tmp_path), registry)["MIRI-PY-009"]
        assert outcome.status is OutcomeStatus.FAILED
        assert "migration-guide" in outcome.violations[0].message

    def test_first_release_without_guide_is_not_applicable(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A project unknown to its index is a first release."""
        stub_fetch(monkeypatch, {})  # simple index defaults to 404
        outcome = outcome_map_net(build_wheel(tmp_path), registry)["MIRI-PY-009"]
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_valid_guide_passes(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """to_version matches the wheel; from_version names a published line."""
        stub_fetch(
            monkeypatch, {self.SIMPLE: versions_response("1.0.0", "1.1.0", "1.1.2")}
        )
        wheel = build_wheel(tmp_path, {GUIDE_MEMBER: json.dumps(VALID_GUIDE)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-009"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations

    def test_guide_to_version_must_match_wheel(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """A guide targeting a different version than the wheel fails."""
        stub_fetch(monkeypatch, {self.SIMPLE: versions_response("1.0.0", "1.1.0")})
        guide = dict(VALID_GUIDE, to_version="1.1.0")
        wheel = build_wheel(tmp_path, {GUIDE_MEMBER: json.dumps(guide)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-009"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("to_version" in v.message for v in outcome.violations)

    def test_guide_from_version_must_be_published(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """from_version naming a line that was never published fails."""
        stub_fetch(monkeypatch, {self.SIMPLE: versions_response("1.0.0", "1.1.0")})
        guide = dict(VALID_GUIDE, from_version="0.9.x")
        wheel = build_wheel(tmp_path, {GUIDE_MEMBER: json.dumps(guide)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-009"]
        assert outcome.status is OutcomeStatus.FAILED
        assert any("from_version" in v.message for v in outcome.violations)

    @pytest.mark.parametrize("wildcard", ["x", "*"])
    def test_either_release_line_wildcard_is_conforming(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch, wildcard: str
    ):
        """`1.1.x` and `1.1.*` both name a release line.

        migration-guide-v1's own pattern is
        `^\\d+\\.\\d+(\\.\\d+|\\.[x*])?$`, so both spellings validate
        and the builder that writes these documents strips both. The
        check recognised only `x`, so a schema-valid `from_version:
        "1.1.*"` was read as an exact version, matched no published
        release, and failed this MUST on a conforming wheel.
        """
        stub_fetch(
            monkeypatch, {self.SIMPLE: versions_response("1.0.0", "1.1.0", "1.1.2")}
        )
        guide = dict(VALID_GUIDE, from_version=f"1.1.{wildcard}")
        wheel = build_wheel(tmp_path, {GUIDE_MEMBER: json.dumps(guide)})
        outcome = outcome_map_net(wheel, registry)["MIRI-PY-009"]
        assert outcome.status is OutcomeStatus.PASSED, outcome.violations


@pytest.mark.unit
class TestFetchSsrfHardening:
    """Package-declared URLs cannot steer the fetcher at internal targets."""

    def test_plain_http_is_refused(self):
        """Security-signal URLs must be https; http is refused outright."""
        from miri_py.linter.checks.implementations.network import http_fetch

        result = http_fetch("http://pypi.org/simple/example/")
        assert result.status == 0

    def test_private_address_is_refused(self, monkeypatch):
        """Hosts resolving into RFC 1918 space are refused."""
        from miri_py.linter.checks.implementations import network as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["10.0.0.7"])
        reason = net._unsafe_url_reason("https://internal.example/")
        assert reason is not None and "non-public" in reason

    def test_metadata_endpoint_is_refused(self, monkeypatch):
        """The cloud metadata address (link-local) is refused."""
        from miri_py.linter.checks.implementations import network as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["169.254.169.254"])
        assert net._unsafe_url_reason("https://metadata.example/") is not None

    def test_loopback_is_refused(self, monkeypatch):
        """localhost cannot be reached through declared URLs."""
        from miri_py.linter.checks.implementations import network as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["127.0.0.1"])
        assert net._unsafe_url_reason("https://localhost/") is not None

    def test_public_address_passes(self, monkeypatch):
        """A host resolving only to public space is fetchable."""
        from miri_py.linter.checks.implementations import network as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["151.101.0.223"])
        assert net._unsafe_url_reason("https://pypi.org/") is None

    def test_unresolvable_host_is_refused(self, monkeypatch):
        """A host that does not resolve is refused, not attempted."""
        from miri_py.linter.checks.implementations import network as net

        def _fail(host):
            raise OSError("resolution failed")

        monkeypatch.setattr(net, "_resolve_addresses", _fail)
        assert net._unsafe_url_reason("https://nope.invalid/") is not None

    def test_redirect_to_private_target_raises(self, monkeypatch):
        """A redirect hop into private space is refused mid-flight."""
        from miri_py.linter.checks.implementations import network as net

        monkeypatch.setattr(net, "_resolve_addresses", lambda host: ["192.168.1.5"])
        handler = net._ValidatedRedirectHandler()
        with pytest.raises(net.UnsafeFetchUrl, match="refused"):
            handler.redirect_request(
                None, None, 302, "Found", {}, "https://internal.example/loot"
            )
