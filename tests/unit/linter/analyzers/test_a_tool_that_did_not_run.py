"""A tool that did not run publishes no measurement.

Three findings models filled a number in where nobody took one, the
same defect `BanditFindings.not_measurable` had until the commit before
this, in three of its siblings:

- bandit missing or crashed: no issues, so a perfect 100, and that
  number IS the best-practices layer's score;
- mypy missing or crashed: `score: 0.0` beside `errors: 0`;
- a coverage run that raised or left no report: `line_coverage: 0.0`
  beside `has_tests: true`, which reads "ran and covered nothing".

Each class ends with its control: the case where zero, or a hundred, is
a real reading and has to stay one.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.base import PERFECT_PERCENTAGE
from miri_py.linter.analyzers.findings import (
    NOTE_BANDIT_UNAVAILABLE,
    BanditFindings,
    CoverageMetrics,
    MypyFindings,
)
from miri_py.linter.analyzers.findings.documents import (
    ASSUMED_SECURE_SCORE,
    CoverageDocument,
)

pytestmark = pytest.mark.unit

_BANDIT_DID_NOT_RUN = [
    pytest.param(BanditFindings(note=NOTE_BANDIT_UNAVAILABLE), id="unavailable"),
    pytest.param(BanditFindings(error="boom"), id="failed"),
]

_MYPY_DID_NOT_RUN = [
    pytest.param(MypyFindings.unavailable(), id="unavailable"),
    pytest.param(MypyFindings.failed("boom"), id="failed"),
]


class TestBanditThatDidNotRun:
    """No scan earns no score and claims no count."""

    @pytest.mark.parametrize("findings", _BANDIT_DID_NOT_RUN)
    def test_earns_no_score(self, findings: BanditFindings) -> None:
        """It earned 100, because no issues was a perfect score.

        Args:
            findings: A bandit result carrying the reason it is empty.
        """
        assert findings.security_score() is None

    @pytest.mark.parametrize("findings", _BANDIT_DID_NOT_RUN)
    def test_the_layer_falls_back_to_the_named_assumption(
        self, findings: BanditFindings
    ) -> None:
        """The reader's score is the assumed one a wheel already gets.

        `SecurityMetrics.score()` is what the best-practices layer
        reads, and that layer's score is this number alone.

        Args:
            findings: A bandit result carrying the reason it is empty.
        """
        assert findings.as_metrics().score() == ASSUMED_SECURE_SCORE

    @pytest.mark.parametrize("findings", _BANDIT_DID_NOT_RUN)
    def test_claims_no_count(self, findings: BanditFindings) -> None:
        """Neither the top level nor the details says zero findings.

        Args:
            findings: A bandit result carrying the reason it is empty.
        """
        metrics = findings.as_metrics()
        details = findings.as_details()

        assert metrics.vulnerabilities() is None
        assert metrics.total_vulnerabilities is None
        assert details.issues_count is None
        assert details.high_severity is None

    def test_a_clean_scan_is_still_perfect(self) -> None:
        """The control: a completed run with no findings scores 100."""
        metrics = BanditFindings(issues=[]).as_metrics()

        assert metrics.score() == PERFECT_PERCENTAGE
        assert metrics.vulnerabilities() == 0


class TestMypyThatDidNotRun:
    """No run publishes neither the worst score nor a clean count."""

    @pytest.mark.parametrize("findings", _MYPY_DID_NOT_RUN)
    def test_publishes_null_not_zero(self, findings: MypyFindings) -> None:
        """The four keys stay, so the shape does not move; the values go.

        Args:
            findings: A mypy result carrying the reason it is empty.
        """
        document = findings.as_metrics().as_document()

        assert {document[key] for key in ("score", "errors", "warnings", "notes")} == {
            None
        }

    def test_a_clean_run_still_reads_zero_errors(self) -> None:
        """The control: zero is a reading once mypy has run."""
        document = MypyFindings(score=100.0, errors=0).as_metrics().as_document()

        assert document["errors"] == 0


class TestCoverageThatDidNotFinish:
    """A run with no numbers says so in the numbers too."""

    @pytest.mark.parametrize(
        "document",
        [
            pytest.param(CoverageMetrics.run_failed(2, "boom"), id="raised"),
            pytest.param(CoverageMetrics.produced_no_report(2), id="no-report"),
        ],
    )
    def test_reports_no_coverage(self, document: CoverageDocument) -> None:
        """Tests were found, so `has_tests` stays true; nothing was measured.

        Args:
            document: The published coverage document for that outcome.
        """
        assert document.has_tests is True
        assert document.line_coverage is None
        assert document.covered_lines is None

    def test_no_tests_keeps_its_zeros(self) -> None:
        """The control: with no tests, `has_tests` false carries the meaning."""
        document = CoverageMetrics.no_tests()

        assert document.has_tests is False
        assert document.line_coverage == 0.0
