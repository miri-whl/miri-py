"""Reading pyroma's output.

`validate` was 131 lines at nesting depth 8. The deepest part read the
rating: an `enumerate` whose index was never used, wrapped in a bare
`except (ValueError, IndexError): pass`, inside four more levels of
conditions. The rating marker, the four finding words, the wheel
suffix, the timeout and both pass thresholds were all literals, and the
timeout was written twice — once as the subprocess argument and once
into the message a caller reads.
"""

from __future__ import annotations

import pytest

from miri_py.features.analyze.engine.integrations.pyroma import (
    ISSUE_MARKERS,
    PASSING_SCORE,
    TOLERATED_ISSUES,
    TOOL_TIMEOUT_SECONDS,
    PyromaReading,
    _is_issue,
    _parse_output,
    _score_in,
    _stderr_issues,
)

_REAL_OUTPUT = """Checking /tmp/pkg
Found pkg
------------------------------
Your package scores 8/10
------------------------------
The package should have a license
Missing long_description
"""


class TestScoreLine:
    """The rating pyroma announces."""

    def test_reads_the_rating(self) -> None:
        """`Your package scores 8/10` is an 8."""
        assert _score_in("Your package scores 8/10") == 8

    def test_full_marks(self) -> None:
        """A perfect rating reads as ten, not as one."""
        assert _score_in("Your package scores 10/10") == 10

    def test_other_lines_announce_nothing(self) -> None:
        """Only the rating line carries a rating."""
        assert _score_in("Missing long_description") is None

    def test_unreadable_number_is_no_rating(self) -> None:
        """A malformed rating reports nothing rather than raising.

        The chain caught ValueError and IndexError and passed, leaving
        the score at zero; this reports None and the caller does the
        same thing.
        """
        assert _score_in("Your package scores x/10") is None

    def test_marker_without_a_fraction(self) -> None:
        """The marker alone carries no number."""
        assert _score_in("Your package scores nothing") is None


class TestFindings:
    """Which output lines count as findings."""

    @pytest.mark.parametrize("marker", sorted(ISSUE_MARKERS))
    def test_each_marker_is_a_finding(self, marker: str) -> None:
        """Every declared marker marks a line."""
        assert _is_issue(f"The package {marker} something")

    def test_markers_are_case_insensitive(self) -> None:
        """pyroma capitalises some of these."""
        assert _is_issue("Missing long_description")

    def test_prose_is_not_a_finding(self) -> None:
        """Ordinary output is not a complaint."""
        assert not _is_issue("Checking /tmp/pkg")


class TestParseOutput:
    """The two together, over real output."""

    def test_real_output(self) -> None:
        """Rating and findings, from one pass."""
        reading = _parse_output(_REAL_OUTPUT)

        assert reading.score == 8
        assert reading.issues == [
            "The package should have a license",
            "Missing long_description",
        ]

    def test_the_rating_line_is_never_a_finding(self) -> None:
        """It contains no marker, and the chain used `elif` regardless."""
        reading = _parse_output("Your package scores 2/10")

        assert reading.issues == []

    def test_an_unreadable_rating_line_is_still_not_a_finding(self) -> None:
        """The `elif` meant a malformed rating line was skipped too."""
        reading = _parse_output("Your package scores x/10")

        assert reading.score is None
        assert reading.issues == []

    def test_no_output(self) -> None:
        """Empty stdout yields no rating and no findings."""
        assert _parse_output("") == PyromaReading(score=None, issues=[])

    def test_blank_lines_are_skipped(self) -> None:
        """Whitespace-only lines carry nothing."""
        assert _parse_output("\n\n   \n") == PyromaReading(score=None, issues=[])

    def test_findings_are_stripped(self) -> None:
        """Leading indentation does not reach the report."""
        reading = _parse_output("    Missing something   ")

        assert reading.issues == ["Missing something"]


class TestStderr:
    """Findings taken from stderr."""

    def test_each_line_becomes_one_finding(self) -> None:
        """Blank lines are dropped; the rest are prefixed."""
        assert _stderr_issues("boom\n\nagain") == ["Error: boom", "Error: again"]

    def test_empty_stderr(self) -> None:
        """Nothing on stderr is no findings."""
        assert _stderr_issues("") == []


class TestThresholds:
    """The numbers the pass rule uses, now named."""

    def test_thresholds_are_named(self) -> None:
        """Each was a bare literal in the expression."""
        assert PASSING_SCORE == 7
        assert TOLERATED_ISSUES == 2

    def test_timeout_is_declared_once(self) -> None:
        """It was the subprocess argument and the message, separately.

        The message is interpolated from the constant now, so the two
        cannot disagree.
        """
        from miri_py.features.analyze.engine.integrations import pyroma

        assert TOOL_TIMEOUT_SECONDS == 30
        source = pyroma.__file__
        with open(source, encoding="utf-8") as handle:
            text = handle.read()

        assert "after 30 seconds" not in text
