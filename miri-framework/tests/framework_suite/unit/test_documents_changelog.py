"""`changelog.json` reads release by release, and the newest is the one written first.

MIRI-PY-041 to 044 read the document through `ShippedChangelog`. These
tests pin what they rely on: the names an entry gives (`symbols`, and the
singular `symbol` some documents write), the sections each side of the
release walks, and which release counts as the newest when the first one
doesn't read.
"""

from __future__ import annotations

import pytest

from miri_framework.documents import (
    CURRENT_SIDE,
    PREVIOUS_SIDE,
    ChangelogSection,
    ShippedChangelog,
)
from miri_framework.json_types import JsonValue


def _changelog(document: JsonValue) -> ShippedChangelog:
    """Read a document that must read.

    Args:
        document: The changelog as a wheel writes it.

    Returns:
        The changelog.
    """
    changelog = ShippedChangelog.read(document)
    assert changelog is not None
    return changelog


@pytest.mark.unit
class TestTheNewestRelease:
    """The release written first, or none."""

    def test_the_first_release_is_the_newest(self) -> None:
        """Newest first, as the schema orders it."""
        changelog = _changelog({"releases": [{"version": "2.0"}, {"version": "1.0"}]})
        newest = changelog.newest()
        assert newest is not None

        assert newest.version == "2.0"

    def test_a_first_release_that_does_not_read_means_no_newest(self) -> None:
        """The second release is not promoted in its place."""
        changelog = _changelog({"releases": [3, {"version": "1.0"}]})

        assert changelog.newest() is None
        assert [release.version for release in changelog.releases] == ["1.0"]

    def test_releases_written_as_an_object_mean_no_newest(self) -> None:
        """The checks used to index into it and raise."""
        assert _changelog({"releases": {"version": "1.0"}}).newest() is None

    @pytest.mark.parametrize(
        ("version", "written"),
        [("1.0", None), (None, None), (12, 12)],
        ids=["string", "null", "number"],
    )
    def test_a_version_that_is_not_a_string_is_kept_as_written(
        self, version: JsonValue, written: JsonValue
    ) -> None:
        """Only a version given with the wrong type comes back.

        Args:
            version: The version as written.
            written: What `misread_version` should give.
        """
        newest = _changelog({"releases": [{"version": version}]}).newest()
        assert newest is not None

        assert newest.misread_version() == written


@pytest.mark.unit
class TestNames:
    """What a release's entries name."""

    def test_symbols_and_the_singular_symbol_are_both_names(self) -> None:
        """An empty `symbol` names nothing."""
        release = _changelog(
            {
                "releases": [
                    {
                        "added": [
                            {"symbols": ["pkg.A", "pkg.B"], "symbol": "pkg.C"},
                            {"symbol": ""},
                        ],
                        "removed": [{"symbols": ["pkg.Old"]}],
                    }
                ]
            }
        ).newest()
        assert release is not None

        assert release.names(ChangelogSection.ADDED) == ["pkg.A", "pkg.B", "pkg.C"]
        assert release.all_names() == {"pkg.A", "pkg.B", "pkg.C", "pkg.Old"}

    def test_a_name_that_is_not_a_string_is_left_out(self) -> None:
        """It names nothing a check can resolve."""
        release = _changelog(
            {"releases": [{"fixed": [{"symbols": ["pkg.A", 3]}, "text"]}]}
        ).newest()
        assert release is not None

        assert release.names(ChangelogSection.FIXED) == ["pkg.A"]

    def test_what_is_not_a_name_is_kept_as_written(self) -> None:
        """A check quotes it instead of passing over it."""
        release = _changelog(
            {
                "releases": [
                    {
                        "added": [{"symbols": ["pkg.A", 3]}, {"symbols": "pkg.B"}],
                        "removed": [{"symbol": ["pkg.C"]}],
                    }
                ]
            }
        ).newest()
        assert release is not None

        assert release.not_names(ChangelogSection.ADDED) == [3, "pkg.B"]
        assert release.not_names(ChangelogSection.REMOVED) == [["pkg.C"]]
        assert release.not_names(ChangelogSection.FIXED) == []

    def test_the_two_sides_cover_every_section_once(self) -> None:
        """Current-side and previous-side names never overlap or miss one."""
        assert sorted(CURRENT_SIDE + PREVIOUS_SIDE) == sorted(ChangelogSection)
