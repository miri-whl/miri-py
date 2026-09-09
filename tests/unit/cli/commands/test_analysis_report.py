"""The analysis report must carry what each tool actually found.

`analyze-code` built its report as a dict literal holding five
differently-typed values, filled in by indexed assignment. Each runner
then hand-built its own dict of results. Two consequences, both fixed
here: a type checker could say nothing about any of it, and a runner
could quietly disagree with what the summary expected to read.

The subclass-serialisation test below is the one that matters. Pydantic
serialises by the *declared* field type, so a `dict[str, ToolReport]`
holding a `RuffReport` published the base fields and dropped every
subclass field — violations, counts, exit codes — with no error. That is
silent data loss in published output, and only a test comparing what
went in against what came out catches it.
"""

from __future__ import annotations

import pytest

from miri_py.cli.commands.analysis_report import (
    AnalysisReport,
    AnalysisSummary,
    BanditReport,
    MypyReport,
    RuffReport,
    ToolReport,
    grade_for,
    report_for,
)
from miri_py.linter.integrations import ToolOutcome, ToolStatus


@pytest.mark.unit
def test_a_subclass_report_keeps_its_own_fields_through_serialisation() -> None:
    """Declared-type serialisation drops subclass fields silently."""
    report = AnalysisReport()
    report.record(
        "ruff",
        RuffReport(
            status=ToolStatus.COMPLETED,
            score=100.0,
            violation_count=3,
            violations=[{"code": "E501"}],
            exit_code=1,
        ),
    )

    entry = report.to_wire()["tool_results"]["ruff"]

    assert (
        entry["violation_count"] == 3
    ), "subclass fields were dropped; the field needs SerializeAsAny"
    assert entry["violations"] == [{"code": "E501"}]
    assert entry["exit_code"] == 1


@pytest.mark.unit
def test_every_tool_report_type_survives_the_round_trip() -> None:
    """Each runner has its own shape, and all of them must publish."""
    report = AnalysisReport()
    report.record("mypy", MypyReport(status=ToolStatus.COMPLETED, error_count=7))
    report.record("bandit", BanditReport(status=ToolStatus.COMPLETED, high_severity=2))

    published = report.to_wire()["tool_results"]

    assert published["mypy"]["error_count"] == 7
    assert published["bandit"]["high_severity"] == 2


@pytest.mark.unit
def test_a_tool_that_did_not_run_publishes_no_score() -> None:
    """Absent is not zero.

    A tool nobody installed scoring zero would drag the average down and
    grade the package on tools that never looked at it.
    """
    report = AnalysisReport()
    report.record("twine", ToolReport(status=ToolStatus.UNAVAILABLE))

    assert "score" not in report.to_wire()["tool_results"]["twine"]


@pytest.mark.unit
def test_the_average_counts_only_the_tools_that_ran() -> None:
    """Two completed tools at 100 and 50 average 75, not 25 of four."""
    report = AnalysisReport()
    report.record("a", ToolReport(status=ToolStatus.COMPLETED, score=100.0))
    report.record("b", ToolReport(status=ToolStatus.COMPLETED, score=50.0))
    report.record("c", ToolReport(status=ToolStatus.UNAVAILABLE))
    report.record("d", ToolReport(status=ToolStatus.ERROR, error="boom"))
    report.summarise()

    assert report.summary.average_score == 75.0
    assert report.summary.tools_run == 4
    assert report.summary.tools_completed == 2
    assert report.summary.tools_failed == 2


@pytest.mark.unit
def test_a_run_with_nothing_to_score_does_not_divide_by_zero() -> None:
    """Every tool unavailable is a real outcome, not a crash."""
    report = AnalysisReport()
    report.record("a", ToolReport(status=ToolStatus.UNAVAILABLE))
    report.summarise()

    assert report.summary.average_score == 0.0
    assert report.summary.overall_grade == "F"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("score", "grade"),
    [
        (100.0, "A"),
        (90.0, "A"),
        (89.9, "B"),
        (80.0, "B"),
        (70.0, "C"),
        (60.0, "D"),
        (59.9, "F"),
        (0.0, "F"),
    ],
)
def test_grades_fall_on_their_declared_boundaries(score: float, grade: str) -> None:
    """The boundaries are inclusive at the floor."""
    assert grade_for(score) == grade


@pytest.mark.unit
def test_an_external_tool_outcome_becomes_a_report_entry() -> None:
    """The integrations layer produces outcomes; the report holds entries."""
    entry = report_for(
        ToolOutcome(status=ToolStatus.COMPLETED, score=90.0, issues=["x"])
    )

    assert entry.status is ToolStatus.COMPLETED
    assert entry.score == 90.0
    assert entry.issues == ["x"]


@pytest.mark.unit
def test_an_unavailable_outcome_becomes_an_entry_without_a_score() -> None:
    """`ToolOutcome.score` defaults to 0.0; an entry must not publish it."""
    entry = report_for(ToolOutcome(status=ToolStatus.UNAVAILABLE, error="install it"))

    assert entry.score is None
    assert entry.error == "install it"


@pytest.mark.unit
def test_the_summary_of_an_empty_run_is_well_formed() -> None:
    """No tools requested is not an error state."""
    summary = AnalysisSummary.of({})

    assert summary.tools_run == 0
    assert summary.average_score == 0.0
