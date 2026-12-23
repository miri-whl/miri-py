"""An OSV offline archive answers which records cover a version, or that it can't.

`check-update` reads a tool's own advisories from a zip of OSV records
attached to its latest release. The archive is a third party's file, so a
broken one must read as unreadable and never as "no advisories".
"""

import io
import json
import zipfile

import pytest

from miri_framework.cli.distribution import GitHubRelease, covering_records


def archive(*records: object) -> bytes:
    """A zip of OSV records, one JSON file each.

    Args:
        records: The records, written as they are.

    Returns:
        The zip's bytes.
    """
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as zipped:
        for number, record in enumerate(records):
            zipped.writestr(f"record-{number}.json", json.dumps(record))
    return bundle.getvalue()


def ranged(record_id: str, kind: str, *events: dict[str, str]) -> dict:
    """An OSV record affecting one range.

    Args:
        record_id: The record's id.
        kind: The range type.
        events: The range's events.

    Returns:
        The record.
    """
    return {
        "id": record_id,
        "affected": [{"ranges": [{"type": kind, "events": list(events)}]}],
    }


FIXED = ranged("FIXED", "SEMVER", {"introduced": "0"}, {"fixed": "0.12.1"})
LAST = ranged(
    "LAST", "ECOSYSTEM", {"introduced": "0.11.0"}, {"last_affected": "0.11.1"}
)
REOPENED = ranged(
    "REOPENED",
    "SEMVER",
    {"introduced": "0"},
    {"fixed": "0.5.0"},
    {"introduced": "0.9.0"},
)
LISTED = {"id": "LISTED", "affected": [{"versions": ["0.12.0"]}]}
WITHDRAWN = {**LISTED, "id": "WITHDRAWN", "withdrawn": "2026-12-01T00:00:00Z"}
GIT = ranged("GIT", "GIT", {"introduced": "0"})


class TestCoveringRecords:
    """The OSV schema's range rules, read against one archive."""

    @pytest.mark.parametrize(
        ("version", "expected"),
        [
            ("0.4.0", ["FIXED", "REOPENED"]),
            ("0.6.0", ["FIXED"]),
            ("0.11.1", ["FIXED", "LAST", "REOPENED"]),
            ("0.11.2", ["FIXED", "REOPENED"]),
            ("0.12.0", ["FIXED", "LISTED", "REOPENED"]),
            ("0.12.1", ["REOPENED"]),
        ],
    )
    def test_the_records_a_version_falls_in(
        self, version: str, expected: list[str]
    ) -> None:
        """Ranges, listed versions, withdrawals and GIT ranges, together."""
        bundle = archive(FIXED, LAST, REOPENED, LISTED, WITHDRAWN, GIT)

        assert covering_records(bundle, version) == expected

    def test_an_empty_archive_is_an_answer_of_none(self) -> None:
        """No records means nothing covers the version, which is an answer."""
        assert covering_records(archive(), "0.12.0") == []

    @pytest.mark.parametrize(
        "bundle",
        [b"not a zip", archive(["a list, not a record"]), archive({"id": 7})],
        ids=["not-a-zip", "not-a-record", "id-not-a-string"],
    )
    def test_an_unreadable_archive_is_not_an_answer(self, bundle: bytes) -> None:
        """A broken archive is None, which the caller reports as unreachable."""
        assert covering_records(bundle, "0.12.0") is None


class TestGitHubRelease:
    """The latest-release document, read for its version and its files."""

    def test_the_version_drops_the_tag_prefix(self) -> None:
        """`v0.12.0` is version 0.12.0."""
        release = GitHubRelease.parse(json.dumps({"tag_name": "v0.12.0"}))

        assert release is not None
        assert release.version() == "0.12.0"

    def test_an_asset_is_found_by_name(self) -> None:
        """The archive is looked up by its file name."""
        body = json.dumps(
            {
                "tag_name": "v1.0.0",
                "assets": [
                    {"name": "tool-1.0.0.whl", "url": "https://api.github.com/a/1"},
                    {"name": "osv-advisories.zip", "url": "https://api.github.com/a/2"},
                ],
            }
        )
        release = GitHubRelease.parse(body)

        assert release is not None
        found = release.asset_named("osv-advisories.zip")
        assert found is not None and found.url.endswith("/a/2")
        assert release.asset_named("missing.zip") is None

    def test_a_body_that_is_not_a_release_reads_as_none(self) -> None:
        """An unparsable manifest is the tri-state unknown, not an error."""
        assert GitHubRelease.parse("<html>rate limited</html>") is None
