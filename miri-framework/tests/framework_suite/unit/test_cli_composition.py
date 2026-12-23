"""The composition rule, against a set document and a recorded network.

The network is a fake that answers by URL and keeps every request, so a
test can say which host saw the token.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from miri_framework.cli_checks import check_composition_legible, remote
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.http import BinaryFetchResult, FetchResult

from .test_cli_identity import GENERIC, describing, named, statuses

SBOM_URL = "https://github.com/acme/acme/releases/download/v3.2.0/acme.cdx.json"
ASSET_API = "https://api.github.com/repos/acme/acme/releases/assets/7"


class FakeWeb:
    """A network that answers by URL and keeps every request.

    Attributes:
        answers: URL -> (status, body) for every URL it knows.
        requests: (URL, token sent) for each request, in order.
    """

    def __init__(self, answers: dict[str, tuple[int, bytes]]) -> None:
        """Answer these URLs, and 404 every other.

        Args:
            answers: URL -> (status, body).
        """
        self.answers = answers
        self.requests: list[tuple[str, str | None]] = []

    def _answer(self, url: str, bearer_token: str | None) -> tuple[int, bytes]:
        self.requests.append((url, bearer_token))
        status, body = self.answers.get(url, (404, b""))
        return status, body if status == 200 else b""

    def fetch(
        self,
        url: str,
        accept: str | None = None,
        json_body: dict | None = None,
        bearer_token: str | None = None,
    ) -> FetchResult:
        """`http_fetch`'s fake.

        Args:
            url: The URL.
            accept: Ignored.
            json_body: Ignored.
            bearer_token: Recorded.

        Returns:
            The answer.
        """
        status, body = self._answer(url, bearer_token)
        return FetchResult(status=status, body=body.decode())

    def fetch_bytes(
        self, url: str, accept: str | None = None, bearer_token: str | None = None
    ) -> BinaryFetchResult:
        """`http_fetch_bytes`'s fake.

        Args:
            url: The URL.
            accept: Ignored.
            bearer_token: Recorded.

        Returns:
            The answer.
        """
        status, body = self._answer(url, bearer_token)
        return BinaryFetchResult(status=status, content=body)


def cyclonedx(version: str = "3.2.0") -> bytes:
    """A CycloneDX document listing one component at a version.

    Args:
        version: The component's version.

    Returns:
        The document's bytes.
    """
    return json.dumps(
        {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "components": [{"name": "acme", "version": version}],
        }
    ).encode()


def release(*assets: str) -> bytes:
    """GitHub's answer for a release with these assets.

    Args:
        assets: The file names.

    Returns:
        The document's bytes.
    """
    return json.dumps(
        {
            "tag_name": "v3.2.0",
            "assets": [{"name": name, "url": ASSET_API} for name in assets],
        }
    ).encode()


REPOSITORY_API = "https://api.github.com/repos/acme/acme"
RELEASE_API = "https://api.github.com/repos/acme/acme/releases/tags/v3.2.0"


@pytest.mark.unit
class TestCompositionLegible:
    """A directly distributed binary names an SBOM for its release."""

    DEFINITION = named("Composition legible")

    @pytest.fixture()
    def web(self, monkeypatch: pytest.MonkeyPatch) -> FakeWeb:
        """No token, and a network that 404s everything until told otherwise.

        Args:
            monkeypatch: Pytest's patcher.

        Returns:
            The fake, to load with answers.
        """
        fake = FakeWeb({})
        monkeypatch.setattr(remote, "http_fetch", fake.fetch)
        monkeypatch.setattr(remote, "http_fetch_bytes", fake.fetch_bytes)
        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        return fake

    def judged(self, network: bool = True, **identity: object):
        """The rule's outcome for a generic tool with these identity fields.

        Args:
            network: Whether the judge has `--network`.
            identity: Fields over a generic, directly distributed default.

        Returns:
            The outcome.
        """
        block: dict[str, object] = {
            "purl": GENERIC,
            "version": "3.2.0",
            "distribution": "open-source",
            "sbom": SBOM_URL,
        }
        block.update(identity)
        subject = dataclasses.replace(describing(identity=block), network=network)
        return check_composition_legible(subject, self.DEFINITION)

    @pytest.mark.parametrize("purl", ["pkg:pypi/acme@3.2.0", "pkg:generic/acme@3.2.0"])
    def test_a_registry_or_unqualified_purl_is_excluded(
        self, web: FakeWeb, purl: str
    ) -> None:
        """Out of scope, with the reason, and nothing fetched."""
        outcome = self.judged(purl=purl)

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        assert "registry" in outcome.detail()
        assert web.requests == []

    def test_declared_embedded_modules_pass_without_a_fetch(self, web: FakeWeb) -> None:
        """The binary carries its own inventory, as declared."""
        outcome = self.judged(build_info={"embedded_modules": True})

        assert outcome.status is OutcomeStatus.PASSED
        assert "does not open the binary" in outcome.evidence
        assert web.requests == []

    def test_no_sbom_fails(self, web: FakeWeb) -> None:
        """Neither an inventory nor an SBOM."""
        outcome = self.judged(sbom=None)

        assert outcome.status is OutcomeStatus.FAILED

    def test_without_network_it_forfeits_and_fetches_nothing(
        self, web: FakeWeb
    ) -> None:
        """The judge reaches out only with `--network`."""
        outcome = self.judged(network=False)

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert web.requests == []

    def test_a_public_sbom_for_the_release_passes(self, web: FakeWeb) -> None:
        """Fetched without a token, CycloneDX, listing the version."""
        web.answers[SBOM_URL] = (200, cyclonedx())

        outcome = self.judged()

        assert outcome.status is OutcomeStatus.PASSED
        assert web.requests == [(SBOM_URL, None)]

    def test_an_sbom_for_another_release_fails(self, web: FakeWeb) -> None:
        """The document must describe the release under test."""
        web.answers[SBOM_URL] = (200, cyclonedx("3.1.0"))

        outcome = self.judged()

        assert "lists no component at version 3.2.0" in outcome.violations[0].message

    def test_a_document_that_is_no_sbom_fails(self, web: FakeWeb) -> None:
        """JSON is not enough: it must say CycloneDX or SPDX."""
        web.answers[SBOM_URL] = (200, b'{"components": []}')

        outcome = self.judged()

        assert "not a CycloneDX or SPDX document" in outcome.violations[0].message

    def test_spdx_passes(self, web: FakeWeb) -> None:
        """SPDX's packages carry the version as versionInfo."""
        web.answers[SBOM_URL] = (
            200,
            json.dumps(
                {"spdxVersion": "SPDX-2.3", "packages": [{"versionInfo": "3.2.0"}]}
            ).encode(),
        )

        assert self.judged().status is OutcomeStatus.PASSED

    def test_github_404_without_a_token_forfeits(self, web: FakeWeb) -> None:
        """A private repository answers 404 too: the judge can't tell."""
        outcome = self.judged()

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE

    def test_a_private_asset_comes_through_the_api_with_the_token(
        self, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The token reaches api.github.com, and no other host."""
        monkeypatch.setenv("GH_TOKEN", "t0ken")
        web.answers.update(
            {
                REPOSITORY_API: (200, b"{}"),
                RELEASE_API: (200, release("acme.cdx.json")),
                ASSET_API: (200, cyclonedx()),
            }
        )

        outcome = self.judged()

        assert outcome.status is OutcomeStatus.PASSED
        assert web.requests == [
            (SBOM_URL, None),
            (REPOSITORY_API, "t0ken"),
            (RELEASE_API, "t0ken"),
            (ASSET_API, "t0ken"),
        ]

    def test_a_release_without_the_asset_fails(
        self, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The token can read the repository, so a missing asset is missing."""
        monkeypatch.setenv("GH_TOKEN", "t0ken")
        web.answers.update(
            {REPOSITORY_API: (200, b"{}"), RELEASE_API: (200, release("acme.whl"))}
        )

        outcome = self.judged()

        assert statuses(outcome.violations) == [
            "release v3.2.0 of acme/acme has no asset acme.cdx.json"
        ]

    def test_a_missing_release_fails(
        self, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The repository answers, and the tag doesn't."""
        monkeypatch.setenv("GH_TOKEN", "t0ken")
        web.answers[REPOSITORY_API] = (200, b"{}")

        outcome = self.judged()

        assert statuses(outcome.violations) == ["acme/acme has no release v3.2.0"]

    def test_a_token_that_cannot_read_the_repository_forfeits(
        self, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Its 404s say nothing about the release."""
        monkeypatch.setenv("GH_TOKEN", "t0ken")

        outcome = self.judged()

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE

    @pytest.mark.parametrize(
        ("status", "verdict"),
        [
            (404, OutcomeStatus.FAILED),
            (410, OutcomeStatus.FAILED),
            (403, OutcomeStatus.SKIPPED),
            (503, OutcomeStatus.SKIPPED),
            (0, OutcomeStatus.SKIPPED),
        ],
    )
    def test_another_host_fails_only_on_a_clear_answer(
        self, web: FakeWeb, status: int, verdict: OutcomeStatus
    ) -> None:
        """404 and 410 say the file is gone; the rest say the judge can't tell."""
        elsewhere = "https://releases.acme.example/3.2.0/sbom.cdx.json"
        web.answers[elsewhere] = (status, b"")

        assert self.judged(sbom=elsewhere).status is verdict

    def test_a_plain_http_url_is_not_fetched(self, web: FakeWeb) -> None:
        """The judge fetches only https, so it can't tell."""
        outcome = self.judged(sbom="http://releases.acme.example/sbom.json")

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert web.requests == []

    def test_a_shipped_file_is_read_from_disk(
        self, web: FakeWeb, tmp_path: Path
    ) -> None:
        """A path needs no network, and a missing one fails."""
        shipped = tmp_path / "sbom.cdx.json"
        shipped.write_bytes(cyclonedx())

        found = self.judged(network=False, sbom=str(shipped))
        missing = self.judged(network=False, sbom=str(tmp_path / "gone.json"))

        assert found.status is OutcomeStatus.PASSED
        assert missing.status is OutcomeStatus.FAILED
