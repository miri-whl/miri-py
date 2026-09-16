"""How a finding's severity is decided, and why that is a problem.

Every finding arrives carrying a real `RuleSeverity` — one of five
values the rule itself declares. `record_issues` collapses that into
`errors` or `warnings`, two `list[str]` fields, and the severity is
gone. `_convert_to_violation_count` then reconstructs all five by
grepping the message text.

So a finding's severity depends on how its message happens to be worded
rather than on what the rule declared. These tests pin the behaviour as
it stands and record the two defects in it, so that carrying the
declared severity through — which would move every published score — is
a decision someone makes deliberately rather than a change that slips
in.
"""

from __future__ import annotations

import pytest

from miri_framework.scoring.base import ViolationSeverity
from miri_py.linter.models.report import (
    DEFAULT_ERROR_SEVERITY,
    DEFAULT_WARNING_SEVERITY,
    ERROR_PHRASES,
    WARNING_PHRASES,
    _severity_of,
)


class TestErrorWording:
    """What an error's words make it."""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("security vulnerability found", ViolationSeverity.CRITICAL),
            ("missing readme", ViolationSeverity.CRITICAL),
            ("package is corrupted", ViolationSeverity.CRITICAL),
            ("invalid metadata", ViolationSeverity.HIGH),
            ("missing required field", ViolationSeverity.HIGH),
            ("missing changelog", ViolationSeverity.MEDIUM),
            ("coverage is low", ViolationSeverity.MEDIUM),
            ("something else entirely", ViolationSeverity.MINOR),
        ],
    )
    def test_classification(self, message: str, expected: ViolationSeverity) -> None:
        """Each band, as the if/elif chain had it."""
        assert _severity_of(message, ERROR_PHRASES, DEFAULT_ERROR_SEVERITY) is expected

    def test_order_decides_between_overlapping_markers(self) -> None:
        """The needles overlap, so the order of the table matters.

        `missing readme` is critical, `missing required` is high, and a
        bare `missing` is a minor warning marker. A message carrying two
        of them takes whichever the table tests first.
        """
        assert (
            _severity_of(
                "missing required readme", ERROR_PHRASES, DEFAULT_ERROR_SEVERITY
            )
            is ViolationSeverity.HIGH
        )

    def test_an_unrecognised_error_is_minor(self) -> None:
        """Not LOW — errors floor at minor, warnings at low."""
        assert DEFAULT_ERROR_SEVERITY is ViolationSeverity.MINOR


class TestWarningWording:
    """What a warning's words make it."""

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("security risk", ViolationSeverity.MEDIUM),
            ("deprecated api", ViolationSeverity.MEDIUM),
            ("missing thing", ViolationSeverity.MINOR),
            ("style nit", ViolationSeverity.MINOR),
            ("see the docs", ViolationSeverity.LOW),
        ],
    )
    def test_classification(self, message: str, expected: ViolationSeverity) -> None:
        """Each band, as the if/elif chain had it."""
        assert (
            _severity_of(message, WARNING_PHRASES, DEFAULT_WARNING_SEVERITY) is expected
        )

    def test_information_collides_with_format(self) -> None:
        """A defect, pinned rather than fixed.

        `format` is one of the minor markers and is a substring of
        `information` — the word an informational warning is most likely
        to use. So a warning that says "informational" is graded MINOR
        and counts against the score, while the LOW band it belongs in
        is reachable only by wording that avoids all four markers.

        Fixing it means matching words rather than substrings, which
        reclassifies existing findings and moves published scores.
        """
        assert "format" in "information"
        assert (
            _severity_of(
                "informational note", WARNING_PHRASES, DEFAULT_WARNING_SEVERITY
            )
            is ViolationSeverity.MINOR
        )


class TestTheDeclaredSeverityIsDiscarded:
    """The reason any of this string-matching exists."""

    def test_a_layer_keeps_only_the_message(self) -> None:
        """`errors` and `warnings` are `list[str]`.

        `ValidationIssue` carries a `RuleSeverity`; `record_issues`
        sorts it into one of two lists and the value is gone. Five
        severities in, two buckets, five reconstructed from prose.
        """
        from miri_py.linter.models.results import ValidationResult

        assert ValidationResult.model_fields["errors"].annotation == list[str]
        assert ValidationResult.model_fields["warnings"].annotation == list[str]

    def test_the_same_rule_grades_differently_by_wording(self) -> None:
        """The consequence, stated as a test.

        One CRITICAL rule; two messages; two different counted
        severities.
        """
        as_critical = _severity_of(
            "package is corrupted", ERROR_PHRASES, DEFAULT_ERROR_SEVERITY
        )
        as_minor = _severity_of(
            "the wheel is unusable", ERROR_PHRASES, DEFAULT_ERROR_SEVERITY
        )

        assert as_critical is ViolationSeverity.CRITICAL
        assert as_minor is ViolationSeverity.MINOR
