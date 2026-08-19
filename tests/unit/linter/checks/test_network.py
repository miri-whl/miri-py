"""Unit tests for the network-required checks (005, 026, 027) — wire stubbed."""

import json
from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry, OutcomeStatus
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

    def fake_fetch(url: str) -> FetchResult:
        """Return the canned response whose key appears in the URL."""
        fetched.append(url)
        for fragment, (status, body) in responses.items():
            if fragment in url:
                return FetchResult(status, body)
        return FetchResult(404, "")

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
