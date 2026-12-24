"""`migration-guide.json` reads once, and an entry that doesn't read is left out.

The deprecation checks (MIRI-PY-028 to 032, and 030 and 034 on the
previous release) and MIRI-PY-009 read the guide through
`ShippedMigrationGuide`. These tests pin the deprecations they iterate,
the raw values their messages quote, and what counts as a guide that
reports nothing.
"""

from __future__ import annotations

import pytest

from miri_framework.documents import ShippedMigrationGuide
from miri_framework.json_types import JsonObject


def _guide(document: JsonObject) -> ShippedMigrationGuide:
    """Read a document that must read.

    Args:
        document: The guide as a wheel writes it.

    Returns:
        The guide.
    """
    guide = ShippedMigrationGuide.read(document)
    assert guide is not None
    return guide


@pytest.mark.unit
class TestDeprecations:
    """The entries the deprecation checks walk."""

    def test_an_entry_that_is_not_an_object_is_left_out(self) -> None:
        """It names nothing, so no check can match it."""
        guide = _guide({"deprecations": [3, {"deprecated": "Client.old"}]})

        assert [entry.name() for entry in guide.deprecations] == ["Client.old"]
        assert [item.index for item in guide.dropped("deprecations")] == [0]

    def test_an_entry_without_a_name_gives_an_empty_one(self) -> None:
        """MIRI-PY-028 reports it as listing ''."""
        entry = _guide({"deprecations": [{"replacement": "new"}]}).deprecations[0]

        assert entry.name() == ""

    def test_a_removal_version_of_the_wrong_type_keeps_its_value(self) -> None:
        """MIRI-PY-032 quotes what was written."""
        entry = _guide({"deprecations": [{"removal_version": 2}]}).deprecations[0]

        assert entry.removal_version is None
        assert entry.written("removal_version") == 2


@pytest.mark.unit
class TestReportsNothing:
    """The all-zeros guide MIRI-PY-009's vacuity clause looks for."""

    def test_an_empty_guide_reports_nothing(self) -> None:
        """No lists, every count zero."""
        guide = _guide({"deprecations": [], "summary": {"total": 0}})

        assert guide.reports_nothing()

    def test_a_nonzero_count_reports_something(self) -> None:
        """A count is a claim, even with both lists empty."""
        assert not _guide({"summary": {"breaking": 1}}).reports_nothing()

    def test_a_flag_is_not_a_count(self) -> None:
        """`true` is not a number of anything."""
        assert _guide({"summary": {"has_breaking": True}}).reports_nothing()

    def test_an_unread_deprecation_still_counts_as_listed(self) -> None:
        """The list isn't empty, whatever is in it."""
        assert not _guide({"deprecations": [3]}).reports_nothing()

    def test_a_breaking_change_reports_something(self) -> None:
        """Read as written: the clause asks only whether there is one."""
        assert not _guide({"breaking_changes": ["renamed"]}).reports_nothing()
