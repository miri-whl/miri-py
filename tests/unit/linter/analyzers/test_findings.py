"""What the analyzers measure, and the arithmetic that belongs to it.

Twenty-four dict literals across two analyzers, in six families of three
or four near-identical variants — measured, no-files, wheel, error —
each spelling its keys and its placeholder numbers again. And in every
family the caller did the arithmetic the counts exist for: a sum, a
division and an empty guard, outside the thing that holds the counts.

These tests pin two things: the derivations against the expressions they
replaced, and the published metrics documents against the dict literals
they replaced, since `AnalysisResult.metrics` is a consumed boundary.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.base import (
    NOTE_NO_PYTHON_FILES,
    PERFECT_PERCENTAGE,
)
from miri_py.linter.analyzers.findings import (
    HIGH_SEVERITY_PENALTY,
    LOW_SEVERITY_PENALTY,
    MEDIUM_SEVERITY_PENALTY,
    WHEEL_ASSUMED_SECURITY_SCORE,
    AnnotationCoverage,
    BanditFindings,
    DocstringCoverage,
    MypyFindings,
    percentage,
)


class TestPercentage:
    """The guard every caller wrote by hand."""

    def test_a_share(self) -> None:
        """An ordinary ratio."""
        assert percentage(1, 4) == 25.0

    def test_complete(self) -> None:
        """All of them is a hundred."""
        assert percentage(4, 4) == PERFECT_PERCENTAGE

    def test_nothing_to_measure_is_complete(self) -> None:
        """`if total > 0 ... else 100.0`, written once."""
        assert percentage(0, 0) == PERFECT_PERCENTAGE

    def test_a_negative_whole_does_not_divide(self) -> None:
        """The guard is `<= 0`, not `== 0`."""
        assert percentage(1, -3) == PERFECT_PERCENTAGE


class TestDocstringCoverage:
    """Documented surface, and the sum the caller used to do."""

    def test_coverage_matches_the_old_expression(self) -> None:
        """(documented_functions + documented_classes) / (totals) * 100."""
        coverage = DocstringCoverage(
            total_functions=8,
            documented_functions=6,
            total_classes=2,
            documented_classes=2,
        )

        assert coverage.total_items == 10
        assert coverage.documented_items == 8
        assert coverage.coverage() == pytest.approx((6 + 2) / (8 + 2) * 100)

    def test_nothing_documented(self) -> None:
        """No docstrings anywhere is zero, not an error."""
        assert DocstringCoverage(total_functions=4).coverage() == 0.0

    def test_nothing_to_document(self) -> None:
        """An empty surface is fully documented."""
        assert DocstringCoverage().coverage() == PERFECT_PERCENTAGE

    def test_metrics_shape(self) -> None:
        """The published keys are the ones the dict literal had."""
        metrics = (
            DocstringCoverage(
                total_functions=2, documented_functions=1, files_analyzed=3
            )
            .as_metrics()
            .as_document()
        )

        assert set(metrics) == {
            "docstring_coverage",
            "total_functions",
            "documented_functions",
            "total_classes",
            "documented_classes",
            "files_analyzed",
        }

    def test_no_files_shape(self) -> None:
        """The no-files document, unchanged."""
        assert DocstringCoverage.no_files().as_document() == {
            "docstring_coverage": 100.0,
            "total_functions": 0,
            "documented_functions": 0,
            "total_classes": 0,
            "documented_classes": 0,
            "note": NOTE_NO_PYTHON_FILES,
        }

    def test_wheel_shape_measures_nothing(self) -> None:
        """Absent measurements are null, not zero.

        Zero would read as "measured, and none" rather than "not
        measured".
        """
        metrics = DocstringCoverage.not_measurable().as_document()

        assert metrics["docstring_coverage"] is None
        assert metrics["wheel_analysis"] is True


class TestAnnotationCoverage:
    """Annotated surface, and the weighted average."""

    def test_overall_matches_the_old_expression(self) -> None:
        """function_coverage * 0.6 + parameter_coverage * 0.4."""
        coverage = AnnotationCoverage(
            total_functions=10,
            annotated_functions=5,
            total_parameters=20,
            annotated_parameters=15,
        )

        assert coverage.function_coverage() == 50.0
        assert coverage.parameter_coverage() == 75.0
        assert coverage.overall_coverage() == pytest.approx(50.0 * 0.6 + 75.0 * 0.4)

    def test_nothing_to_annotate(self) -> None:
        """An empty surface is fully annotated."""
        assert AnnotationCoverage().overall_coverage() == PERFECT_PERCENTAGE

    def test_metrics_include_the_mypy_result(self) -> None:
        """Both details documents are nested, as before."""
        metrics = AnnotationCoverage(
            total_functions=1, annotated_functions=1
        ).as_metrics(MypyFindings(score=90.0, errors=2), file_count=1)

        assert metrics.mypy_score == 90.0
        assert metrics.mypy_errors == 2
        published = metrics.as_document()
        assert "ast_details" in published
        assert "mypy_details" in published

    def test_no_files_shape(self) -> None:
        """The no-files document, unchanged."""
        assert AnnotationCoverage.no_files().as_document() == {
            "annotation_coverage": 100.0,
            "total_functions": 0,
            "annotated_functions": 0,
            "total_parameters": 0,
            "annotated_parameters": 0,
            "mypy_score": 100.0,
            "note": NOTE_NO_PYTHON_FILES,
        }


class TestBanditFindings:
    """Findings, and what they cost."""

    def test_score_matches_the_old_expression(self) -> None:
        """max(100 - (high*25 + medium*10 + low*5), 0)."""
        findings = BanditFindings(
            high_severity=1,
            medium_severity=2,
            low_severity=3,
            issues=[{}] * 6,
        )
        expected = max(100 - (1 * 25 + 2 * 10 + 3 * 5), 0)

        assert findings.security_score() == expected

    def test_penalties_are_named(self) -> None:
        """The three costs were bare numbers in one expression."""
        assert HIGH_SEVERITY_PENALTY == 25.0
        assert MEDIUM_SEVERITY_PENALTY == 10.0
        assert LOW_SEVERITY_PENALTY == 5.0

    def test_no_findings_is_a_perfect_score(self) -> None:
        """Nothing found is nothing wrong."""
        assert BanditFindings().security_score() == PERFECT_PERCENTAGE

    def test_score_floors_at_zero(self) -> None:
        """Many findings do not produce a negative score."""
        assert (
            BanditFindings(high_severity=10, issues=[{}] * 10).security_score() == 0.0
        )

    def test_count_follows_the_findings(self) -> None:
        """It was a field beside the list it counts."""
        assert BanditFindings(issues=[{}, {}]).issues_count == 2

    def test_the_two_count_keys_agree(self) -> None:
        """`vulnerability_count` and `total_vulnerabilities` are one number.

        Published under both names because consumers read both.
        """
        metrics = BanditFindings(issues=[{}, {}, {}]).as_metrics().as_document()

        assert metrics["vulnerability_count"] == metrics["total_vulnerabilities"] == 3

    def test_wheel_carries_an_assumption_not_a_measurement(self) -> None:
        """A wheel's score is assumed; the number is named."""
        assert (
            BanditFindings.not_measurable().as_document()["security_score"]
            == WHEEL_ASSUMED_SECURITY_SCORE
        )

    def test_details_carry_a_note_only_when_there_is_one(self) -> None:
        """A completed run publishes no `note` or `error` key."""
        assert "note" not in BanditFindings(issues=[{}]).as_details().as_document()
        assert (
            "note"
            in BanditFindings(note="bandit not available").as_details().as_document()
        )
        assert "error" in BanditFindings(error="boom").as_details().as_document()


class TestMypyFindings:
    """What mypy reported, in each of its three cases."""

    def test_unavailable(self) -> None:
        """Four counts and the reason, as the dict literal had."""
        metrics = MypyFindings.unavailable().as_metrics().as_document()

        assert set(metrics) == {"score", "errors", "warnings", "notes", "note"}
        assert metrics["note"] == "mypy not available"

    def test_failed(self) -> None:
        """Same four counts, carrying the failure instead."""
        metrics = MypyFindings.failed("boom").as_metrics().as_document()

        assert set(metrics) == {"score", "errors", "warnings", "notes", "error"}
        assert metrics["error"] == "boom"

    def test_completed_run(self) -> None:
        """A real run publishes the full set."""
        metrics = (
            MypyFindings(
                score=90.0,
                errors=1,
                warnings=2,
                notes=3,
                total_issues=3,
                files_checked=4,
            )
            .as_metrics()
            .as_document()
        )

        assert set(metrics) == {
            "score",
            "errors",
            "warnings",
            "notes",
            "total_issues",
            "issues",
            "files_checked",
        }
