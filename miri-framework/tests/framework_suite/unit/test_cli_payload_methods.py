"""The CLI payloads answer the questions their commands used to ask.

`check-update` re-derived its four answers from two fields the service
had already read, and `conformance` filtered and subtracted the report's
fields itself. Those derivations are now methods on the payloads.
"""

import pytest

from miri_framework.cli.conformance import (
    ConformanceOutcome,
    ConformanceReport,
    ConformanceStatus,
)
from miri_framework.cli.distribution import UpdatePayload, UpdateState, UpdateUrgency
from miri_framework.engine.models import Level

ADVISORY = "PYSEC-2026-1"
FAMILY = "cli"
FIRST = "first expectation failed"
SECOND = "second expectation failed"
MUST = Level.MUST
PASSED = ConformanceStatus.PASSED
FAILED = ConformanceStatus.FAILED
SKIPPED = ConformanceStatus.SKIPPED


@pytest.mark.unit
class TestUpdateUrgency:
    """An advisory outranks a newer release."""

    @pytest.mark.parametrize(
        ("advisories", "available", "expected"),
        [
            ([ADVISORY], True, UpdateUrgency.SECURITY),
            ([ADVISORY], False, UpdateUrgency.SECURITY),
            ([], True, UpdateUrgency.ROUTINE),
            ([], False, UpdateUrgency.NONE),
        ],
    )
    def test_the_urgency_a_comparison_earns(
        self, advisories: list[str], available: bool, expected: UpdateUrgency
    ) -> None:
        """MIRI-CLI-028: a covered running version is a security update."""
        assert UpdateUrgency.of(advisories, available) is expected


@pytest.mark.unit
class TestUpdateState:
    """Four answers, and not knowing is one of them."""

    @pytest.mark.parametrize(
        ("available", "advisories", "expected"),
        [
            (None, [ADVISORY], UpdateState.UNKNOWN),
            (True, [ADVISORY], UpdateState.SECURITY),
            (True, [], UpdateState.AVAILABLE),
            (False, [], UpdateState.CURRENT),
        ],
    )
    def test_the_state_a_payload_reports(
        self, available: bool | None, advisories: list[str], expected: UpdateState
    ) -> None:
        """An unreachable manifest is UNKNOWN whatever else is known."""
        payload = UpdatePayload(update_available=available, advisories=advisories)
        assert payload.state() is expected


def report(outcomes: list[ConformanceOutcome], *, covered: int) -> ConformanceReport:
    """A family report over some outcomes.

    Args:
        outcomes: The checks that ran.
        covered: How many checks have rules.

    Returns:
        The report, with a family of five checks.
    """
    failed = sum(1 for outcome in outcomes if outcome.failed())
    return ConformanceReport(
        family=FAMILY,
        checks=5,
        covered=covered,
        passed=len(outcomes) - failed,
        failed=failed,
        outcomes=outcomes,
    )


@pytest.mark.unit
class TestConformanceReport:
    """The summary reads what the report knows about itself."""

    def test_failures_are_the_failed_outcomes_in_order(self) -> None:
        """Passed and skipped checks are left out."""
        rows = [
            ConformanceOutcome(check_id="A", level=MUST, status=FAILED),
            ConformanceOutcome(check_id="B", level=MUST, status=PASSED),
            ConformanceOutcome(check_id="C", level=MUST, status=SKIPPED),
            ConformanceOutcome(check_id="D", level=MUST, status=FAILED),
        ]
        assert [row.check_id for row in report(rows, covered=4).failures()] == [
            "A",
            "D",
        ]

    def test_uncovered_is_the_checks_with_no_rule(self) -> None:
        """Five vendored checks, three with rules, leaves two."""
        assert report([], covered=3).uncovered() == 2

    def test_the_first_violation_is_what_a_summary_shows(self) -> None:
        """The first message, or nothing when none was recorded."""
        row = ConformanceOutcome(
            check_id="A", level=MUST, status=FAILED, violations=[FIRST, SECOND]
        )
        silent = ConformanceOutcome(check_id="B", level=MUST, status=FAILED)
        assert row.first_violation() == FIRST
        assert silent.first_violation() == ""

    def test_the_status_keeps_its_wire_spelling(self) -> None:
        """Typing the field did not change what the JSON says."""
        row = ConformanceOutcome(check_id="A", level=MUST, status=PASSED)
        assert row.model_dump(mode="json")["status"] == "passed"
