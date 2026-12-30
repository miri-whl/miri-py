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

import subprocess

import pytest
from rich.console import Console

from miri_py.features.analyze.cli import (
    SCORE_NOT_RUN,
    _reported_score,
    display_rich_analysis,
    display_table_analysis,
)
from miri_py.features.analyze.engine.integrations import ToolOutcome, ToolStatus
from miri_py.features.analyze.service.report import (
    AnalysisReport,
    AnalysisSummary,
    BanditReport,
    MypyReport,
    RuffReport,
    ToolReport,
    grade_for,
)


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
def test_a_run_with_nothing_to_score_earns_no_grade() -> None:
    """Every tool unavailable is a real outcome, not a crash, and not an F.

    This pinned `0.0` and `F`, which is the defect: a failing grade for a
    run in which nothing was measured. The counts stay, because they
    are true.
    """
    report = AnalysisReport()
    report.record("a", ToolReport(status=ToolStatus.UNAVAILABLE))
    report.summarise()

    assert report.summary.average_score is None
    assert report.summary.min_score is None
    assert report.summary.overall_grade is None
    assert report.summary.tools_failed == 1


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
    entry = ToolReport.from_outcome(
        ToolOutcome(status=ToolStatus.COMPLETED, score=90.0, issues=["x"])
    )

    assert entry.status is ToolStatus.COMPLETED
    assert entry.score == 90.0
    assert entry.issues == ["x"]


@pytest.mark.unit
def test_an_unavailable_outcome_becomes_an_entry_without_a_score() -> None:
    """`ToolOutcome.score` defaults to 0.0; an entry must not publish it."""
    entry = ToolReport.from_outcome(
        ToolOutcome(status=ToolStatus.UNAVAILABLE, error="install it")
    )

    assert entry.score is None
    assert entry.error == "install it"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("stdout", "errors", "score"),
    [
        ("", 0, 100.0),
        ("a.py:1: error: x\na.py:2: note: y\n", 1, 98.0),
        ("a.py:1: error: x\n" * 80, 80, 0.0),
    ],
)
def test_a_mypy_run_counts_its_own_error_lines(
    stdout: str, errors: int, score: float
) -> None:
    """Notes don't count, and the score stops at zero.

    Args:
        stdout: What mypy printed.
        errors: The errors in it.
        score: What that many errors earn.
    """
    run = subprocess.CompletedProcess(["mypy"], 1, stdout, "")

    entry = MypyReport.from_process(run)

    assert entry.completed()
    assert (entry.error_count, entry.score) == (errors, score)
    assert (entry.output, entry.exit_code) == (stdout, 1)


@pytest.mark.unit
def test_the_summary_of_an_empty_run_is_well_formed() -> None:
    """No tools requested is not an error state."""
    summary = AnalysisSummary.of({})

    assert summary.tools_run == 0
    assert summary.average_score is None


@pytest.mark.unit
class TestAScoreColumnDoesNotInventAZero:
    """The reader half of the rule the model above already follows.

    `ToolReport.score` is documented as "absent when the tool did not
    run", and the entry builder is tested right above to keep it absent.
    Both readers then rendered `result.score or 0.0`, so a tool that
    genuinely scored zero and a tool that never started printed the same
    number, beside a status column that already said which had happened.
    """

    def test_a_score_that_was_never_taken_is_marked(self) -> None:
        """Absent renders as the mark, not as a number."""
        assert _reported_score(None, 1) == SCORE_NOT_RUN

    def test_a_real_zero_still_prints_as_zero(self) -> None:
        """The distinction only matters if zero survives it."""
        assert _reported_score(0.0, 1) == "0.0"

    def test_the_mark_is_not_a_number(self) -> None:
        """Whatever the mark is, it must not read as a score.

        Pinned so a later change to something like `0` or `0.0` has to
        come past this test and say why.
        """
        with pytest.raises(ValueError):
            float(SCORE_NOT_RUN)

    def test_the_rich_table_tells_a_zero_from_a_tool_that_never_ran(self) -> None:
        """The default display showed the mark for both."""
        report = AnalysisReport()
        report.record("zero", ToolReport(status=ToolStatus.COMPLETED, score=0.0))
        report.record("absent", ToolReport(status=ToolStatus.UNAVAILABLE))
        report.summarise()
        console = Console(record=True, width=120)

        display_rich_analysis(console, report, verbose=False)
        rows = {
            cells[1].strip(): cells[3].strip()
            for line in console.export_text().splitlines()
            if len(cells := line.split("│")) > 4
        }

        assert rows["zero"] == "0.0"
        assert rows["absent"] == SCORE_NOT_RUN

    @pytest.mark.parametrize(("score", "places"), [(90.0, 1), (12.345, 2), (100.0, 0)])
    def test_precision_is_honoured(self, score: float, places: int) -> None:
        """A score that exists formats as before.

        Args:
            score: The score under test.
            places: Decimal places requested.
        """
        assert _reported_score(score, places) == f"{score:.{places}f}"


@pytest.mark.unit
class TestASummaryWithNothingScoredPrintsNoGrade:
    """The summary's readers follow the summary model.

    Both printed `0.0/100` and `F` for a run where every tool was
    missing, because the model handed them those numbers.
    """

    @staticmethod
    def _nothing_scored() -> AnalysisReport:
        """A run in which the only tool never ran.

        Returns:
            The summarised report.
        """
        report = AnalysisReport()
        report.record("a", ToolReport(status=ToolStatus.UNAVAILABLE))
        report.summarise()
        return report

    def test_the_table(self) -> None:
        """The plain table shows the mark for the average and the grade."""
        console = Console(record=True, width=120)

        display_table_analysis(console, self._nothing_scored())
        text = console.export_text()

        assert f"Average Score: {SCORE_NOT_RUN}/100" in text
        assert f"Overall Grade: {SCORE_NOT_RUN}" in text

    def test_the_panel(self) -> None:
        """The Rich panel prints no number and no letter for the run."""
        console = Console(record=True, width=120)

        display_rich_analysis(console, self._nothing_scored(), verbose=False)
        text = console.export_text()

        assert "0.0/100" not in text
        assert f"({SCORE_NOT_RUN})" in text
