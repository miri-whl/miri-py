"""What the style analyzer measures.

Ten dict literals in three families — the published style metrics, the
flake8 result and the two formatter results — plus a per-finding record
built inline. flake8 read its findings from JSON with a plain-text
fallback, the same two-vocabulary shape mypy had.
"""

from __future__ import annotations

import json

import pytest

from miri_py.linter.analyzers.findings import (
    MAX_STYLE_ISSUE_PENALTY,
    Flake8Findings,
    Flake8TextIssue,
    FormatterCheck,
    FormatterTool,
    StyleMetrics,
)
from miri_py.linter.analyzers.style_analyzer import (
    _flake8_issues,
    _flake8_text_issues,
)


class TestFlake8Score:
    """What findings cost."""

    def test_clean_run(self) -> None:
        """No findings is a perfect score."""
        assert Flake8Findings(file_count=10).score() == 100.0

    def test_density_penalty(self) -> None:
        """max(100 - (issues/files * 10), 0)."""
        findings = Flake8Findings(total_issues=5, file_count=10)

        assert findings.score() == pytest.approx(max(100 - (5 / 10 * 10), 0))

    def test_score_floors_at_zero(self) -> None:
        """A very noisy package does not go negative."""
        assert Flake8Findings(total_issues=1000, file_count=1).score() == 0.0

    def test_no_files_is_not_a_division(self) -> None:
        """Nothing checked scores perfectly rather than dividing."""
        assert Flake8Findings().score() == 100.0

    def test_a_failed_run_measures_nothing(self) -> None:
        """None, not zero.

        A tool that did not run has measured nothing, and a fabricated
        zero is indistinguishable from a package that failed every
        check. `black` and `isort` already answered None here.
        """
        assert Flake8Findings(error="boom").score() is None

    def test_a_failed_run_says_so(self) -> None:
        """The details carry the reason."""
        assert "error" in Flake8Findings(error="boom").as_details().as_document()


class TestFlake8Parsing:
    """Both output forms."""

    def test_json_records_pass_through(self) -> None:
        """flake8's own schema is a boundary, kept as it comes."""
        raw = json.dumps([{"filename": "a.py", "code": "E501"}])

        assert _flake8_issues(raw) == [{"filename": "a.py", "code": "E501"}]

    def test_text_fallback(self) -> None:
        """`file:line:col: message` becomes the same four keys."""
        parsed = _flake8_text_issues("a.py:12:5: E501 line too long")

        assert parsed == [
            {
                "filename": "a.py",
                "line": "12",
                "column": "5",
                "message": "E501 line too long",
            }
        ]

    def test_text_fallback_skips_short_lines(self) -> None:
        """A line without all four fields is not a finding."""
        assert _flake8_text_issues("not a finding") == []

    def test_blank_lines_are_skipped(self) -> None:
        """Whitespace carries nothing."""
        assert _flake8_text_issues("\n\n  \n") == []

    def test_no_output(self) -> None:
        """Nothing on stdout is no findings."""
        assert _flake8_issues("") == []

    def test_malformed_json_falls_back_to_text(self) -> None:
        """The fallback is reached, not raised through."""
        assert _flake8_issues("a.py:1:1: E1 x") == [
            {"filename": "a.py", "line": "1", "column": "1", "message": "E1 x"}
        ]

    def test_the_constructed_record_has_a_type(self) -> None:
        """The text record is ours, so it is modelled."""
        record = Flake8TextIssue(filename="a.py", line="1", column="2", message="m")

        assert record.model_dump(mode="json") == {
            "filename": "a.py",
            "line": "1",
            "column": "2",
            "message": "m",
        }


class TestPep8Compliance:
    """The overall figure, from files and density."""

    def test_matches_the_old_expression(self) -> None:
        """file_compliance minus a capped density penalty."""
        style = StyleMetrics(
            flake8=Flake8Findings(total_issues=5, files_with_issues=3, file_count=10),
            total_files=10,
        )
        file_compliance = ((10 - 3) / 10) * 100
        penalty = min(5 / 10 * 10, 50)

        assert style.pep8_compliance() == pytest.approx(
            max(file_compliance - penalty, 0)
        )

    def test_no_findings_leaves_file_compliance_alone(self) -> None:
        """With no issues there is no density penalty."""
        style = StyleMetrics(flake8=Flake8Findings(file_count=10), total_files=10)

        assert style.pep8_compliance() == 100.0

    def test_the_penalty_is_capped(self) -> None:
        """Density cannot cost more than the cap."""
        style = StyleMetrics(
            flake8=Flake8Findings(
                total_issues=10_000, files_with_issues=0, file_count=10
            ),
            total_files=10,
        )

        assert style.pep8_compliance() == pytest.approx(100.0 - MAX_STYLE_ISSUE_PENALTY)

    def test_no_files(self) -> None:
        """An empty package is compliant."""
        assert StyleMetrics().pep8_compliance() == 100.0


class TestPublishedShapes:
    """The two documents, unchanged."""

    def test_no_files_shape(self) -> None:
        """Seven metrics and the shared note."""
        metrics = StyleMetrics.no_files().as_document()

        assert metrics["pep8_compliance"] == 100.0
        assert metrics["flake8_score"] == 100.0
        assert metrics["black_compliance"] == 100.0
        assert metrics["isort_compliance"] == 100.0
        assert metrics["note"] == "No Python files found"

    def test_wheel_shape_measures_nothing(self) -> None:
        """Every measurement absent, not zero."""
        metrics = StyleMetrics.not_measurable().as_document()

        assert metrics["pep8_compliance"] is None
        assert metrics["flake8_score"] is None
        assert metrics["wheel_analysis"] is True

    def test_all_three_tools_report_unmeasured_the_same_way(self) -> None:
        """The invariant three separate representations used to break."""
        assert Flake8Findings(error="x").score() is None
        for tool in FormatterTool:
            assert FormatterCheck.unavailable(tool).compliance() is None
