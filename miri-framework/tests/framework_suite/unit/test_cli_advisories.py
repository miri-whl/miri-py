"""The security-urgency rule, against scripted subjects and a recorded network.

The subject answers `--describe` and `check-update --json`; the judge's own
queries to the advisory sources go to a fake that answers by URL.
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from miri_framework.cli_checks import advisories, check_security_urgency, remote
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.http import BinaryFetchResult, FetchResult

from .test_cli_identity import named, statuses
from .test_cli_updates import answer, scripted

INTERNAL = "https://advisories.acme.invalid/v1/query"
ARCHIVE = "https://downloads.acme.invalid/osv-advisories.zip"
PURL = "pkg:generic/acme@3.2.0?repository_url=https://github.com/acme/acme"


class Advisories:
    """The judge's network: OSV answers by URL, and every query kept.

    Attributes:
        answers: URL -> (status, body).
        queries: (URL, JSON body) for each query, in order.
    """

    def __init__(self) -> None:
        """Answer nothing until told."""
        self.answers: dict[str, tuple[int, bytes]] = {}
        self.queries: list[tuple[str, dict | None]] = []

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
            json_body: Recorded.
            bearer_token: Ignored.

        Returns:
            The answer, 404 for a URL it doesn't know.
        """
        self.queries.append((url, json_body))
        status, body = self.answers.get(url, (404, b""))
        return FetchResult(status=status, body=body.decode())

    def fetch_bytes(
        self, url: str, accept: str | None = None, bearer_token: str | None = None
    ) -> BinaryFetchResult:
        """`http_fetch_bytes`'s fake.

        Args:
            url: The URL.
            accept: Ignored.
            bearer_token: Ignored.

        Returns:
            The answer, 404 for a URL it doesn't know.
        """
        status, body = self.answers.get(url, (404, b""))
        return BinaryFetchResult(status=status, content=body)


def osv(*ids: str) -> bytes:
    """An OSV query response naming these records.

    Args:
        ids: The record ids.

    Returns:
        The body.
    """
    return json.dumps({"vulns": [{"id": record} for record in ids]}).encode()


def archive_covering(record: str, fixed: str) -> bytes:
    """An OSV offline archive with one record affecting versions below `fixed`.

    Args:
        record: The record's id.
        fixed: The first version it no longer affects.

    Returns:
        The zip's bytes.
    """
    document = {
        "id": record,
        "affected": [
            {
                "ranges": [
                    {
                        "type": "ECOSYSTEM",
                        "events": [{"introduced": "0"}, {"fixed": fixed}],
                    }
                ]
            }
        ],
    }
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as written:
        written.writestr(f"{record}.json", json.dumps(document))
    return bundle.getvalue()


def describing(*sources: dict) -> tuple[str, str, int]:
    """A describe answer with these advisory sources.

    Args:
        sources: The entries.

    Returns:
        The scripted output.
    """
    document = {
        "schema_version": "2",
        "identity": {"purl": PURL, "version": "3.2.0", "distribution": "private"},
        "advisory_sources": list(sources),
        "commands": [],
    }
    return json.dumps(document), "", 0


@pytest.mark.unit
class TestSecurityUrgency:
    """A covering record makes the urgency security, and is listed."""

    DEFINITION = named("Security urgency")

    @pytest.fixture()
    def web(self, monkeypatch: pytest.MonkeyPatch) -> Advisories:
        """The judge's network, with no token in the environment.

        Args:
            monkeypatch: Pytest's patcher.

        Returns:
            The fake, to load with answers.
        """
        fake = Advisories()
        monkeypatch.setattr(advisories, "http_fetch", fake.fetch)
        monkeypatch.setattr(remote, "http_fetch", fake.fetch)
        monkeypatch.setattr(remote, "http_fetch_bytes", fake.fetch_bytes)
        monkeypatch.delenv("GH_TOKEN", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        return fake

    def judged(self, reply: tuple[str, str, int], *sources: dict):
        """The outcome for a subject with these sources and this answer.

        Args:
            reply: check-update --json's output.
            sources: The advisory sources.

        Returns:
            The outcome.
        """
        sources = sources or ({"type": "osv-internal", "url": INTERNAL},)
        subject = scripted(
            {"--describe": describing(*sources), "check-update --json": reply}
        )
        return check_security_urgency(subject, self.DEFINITION)

    def test_the_query_names_the_purl_without_its_version(
        self, web: Advisories
    ) -> None:
        """The version goes in its own field, and the qualifiers are dropped."""
        web.answers[INTERNAL] = (200, osv())

        outcome = self.judged(answer())

        assert outcome.status is OutcomeStatus.PASSED
        assert web.queries == [
            (INTERNAL, {"package": {"purl": "pkg:generic/acme"}, "version": "3.2.0"})
        ]

    def test_a_covering_record_with_routine_urgency_fails(
        self, web: Advisories
    ) -> None:
        """The violation example: a routine update lets the vulnerable version run."""
        web.answers[INTERNAL] = (200, osv("ACME-2026-0007"))
        reply = answer(latest="3.4.1", update_available=True, urgency="routine")

        outcome = self.judged(reply)

        assert statuses(outcome.violations) == [
            "ACME-2026-0007 cover 3.2.0, but urgency is 'routine'",
            "an update is reported available and advisories omits ACME-2026-0007, "
            "which cover 3.2.0",
        ]

    def test_security_with_the_record_listed_passes(self, web: Advisories) -> None:
        """The compliant example."""
        web.answers[INTERNAL] = (200, osv("ACME-2026-0007"))
        reply = answer(
            latest="3.4.1",
            update_available=True,
            urgency="security",
            advisories=["ACME-2026-0007"],
        )

        assert self.judged(reply).status is OutcomeStatus.PASSED

    def test_a_record_in_an_archive_counts(self, web: Advisories) -> None:
        """osv-local: the judge reads the archive and finds the covering record."""
        web.answers[ARCHIVE] = (200, archive_covering("ACME-2026-0009", "3.4.1"))

        outcome = self.judged(answer(), {"type": "osv-local", "url": ARCHIVE})

        assert statuses(outcome.violations) == [
            "ACME-2026-0009 cover 3.2.0, but urgency is 'none'"
        ]

    def test_a_source_covering_only_dependencies_is_not_asked(
        self, web: Advisories
    ) -> None:
        """Its records are about someone else's code."""
        outcome = self.judged(
            answer(),
            {"type": "osv-internal", "url": INTERNAL, "authoritative": False},
        )

        assert outcome.status is OutcomeStatus.PASSED
        assert web.queries == []

    def test_an_unreadable_source_forfeits(self, web: Advisories) -> None:
        """Silence is not evidence that nothing covers the version."""
        outcome = self.judged(answer())

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE

    def test_one_covering_record_is_enough_to_judge(self, web: Advisories) -> None:
        """An unreadable archive doesn't excuse what the endpoint found."""
        web.answers[INTERNAL] = (200, osv("ACME-2026-0007"))

        outcome = self.judged(
            answer(),
            {"type": "osv-internal", "url": INTERNAL},
            {"type": "osv-local", "url": ARCHIVE},
        )

        assert outcome.status is OutcomeStatus.FAILED

    def test_an_unreadable_answer_fails(self, web: Advisories) -> None:
        """No shape, nothing to compare."""
        outcome = self.judged(("not json", "", 0))

        assert statuses(outcome.violations) == [
            "check-update --json printed no single JSON object on stdout"
        ]
