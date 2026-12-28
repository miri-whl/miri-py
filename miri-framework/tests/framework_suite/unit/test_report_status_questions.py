"""A report's records answer whether their check failed or was skipped.

The PDF, the summary card and the triage each compared a record's status
with `WireStatus` themselves. The record that holds the status answers now.
"""

import pytest

from miri_framework.reporting.lint_report import ReportOutcome, WireStatus
from miri_framework.reporting.presentation import CheckRow

#: Each status, with whether it is a failure and whether it is a skip.
ANSWERS = [
    (WireStatus.PASS, False, False),
    (WireStatus.FAIL, True, False),
    (WireStatus.SKIPPED, False, True),
]


@pytest.mark.unit
class TestStatusQuestions:
    """Every status gives one answer to each question."""

    def test_every_status_is_covered(self) -> None:
        """A status added later has to be given its answers here."""
        assert {status for status, _, _ in ANSWERS} == set(WireStatus)

    @pytest.mark.parametrize(("status", "failed", "skipped"), ANSWERS)
    def test_an_outcome_answers(
        self, status: WireStatus, failed: bool, skipped: bool
    ) -> None:
        """The report's own outcome says whether it failed or was skipped.

        Args:
            status: The outcome's status.
            failed: Whether it is a failure.
            skipped: Whether it is a skip.
        """
        outcome = ReportOutcome(status=status)

        assert outcome.is_failed() is failed
        assert outcome.is_skipped() is skipped

    @pytest.mark.parametrize(("status", "failed", "skipped"), ANSWERS)
    def test_a_row_answers(
        self, status: WireStatus, failed: bool, skipped: bool
    ) -> None:
        """A category table's row says the same about its check.

        Args:
            status: The row's status.
            failed: Whether it is a failure.
            skipped: Whether it is a skip.
        """
        row = CheckRow(status=status)

        assert row.failed is failed
        assert row.skipped is skipped
