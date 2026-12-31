"""The features' small records answer questions about themselves.

A tool's effects say whether it only reads, a tool result what it scored
and why it reached no verdict, an analysis summary which grade to show, an
init entry whether the run touches it, and a suggestion trigger whether it
is earned.
"""

from __future__ import annotations

import pytest

from miri_py.app.mcp.tools import ToolEffects
from miri_py.features.analyze.engine.integrations import ExternalToolResult
from miri_py.features.analyze.service.report import AnalysisSummary
from miri_py.features.init.service import InitAction, InitEntryKind, InitPlan
from miri_py.features.validate.engine.reporting import MessageKind, SuggestionTrigger


@pytest.mark.unit
@pytest.mark.parametrize(
    ("effects", "expected"),
    [
        (ToolEffects(), True),
        (ToolEffects(mutating=True), False),
        (ToolEffects(destructive=True), False),
    ],
)
def test_a_tool_that_runs_project_code_is_not_read_only(
    effects: ToolEffects, expected: bool
) -> None:
    """Either effect is enough to take the hint away."""
    assert effects.read_only() is expected


@pytest.mark.unit
class TestExternalToolResult:
    """What a tool scored, and why it did not."""

    @pytest.mark.parametrize(
        ("result", "expected"),
        [
            (ExternalToolResult(passed=True), 100.0),
            (ExternalToolResult(passed=False), 0.0),
            (ExternalToolResult(), 0.0),
            (ExternalToolResult(passed=True, score=7), 70.0),
            (ExternalToolResult(passed=True, score=0), 0.0),
            (ExternalToolResult(passed=True, score=12), 100.0),
        ],
    )
    def test_a_rating_wins_over_the_verdict(
        self, result: ExternalToolResult, expected: float
    ) -> None:
        """A rating of zero is a rating, and none goes past 100."""
        assert result.percent() == pytest.approx(expected)

    def test_the_short_explanation_comes_first(self) -> None:
        """The long form stands in only where there is no short one."""
        both = ExternalToolResult(error="short", reason="long")

        assert both.explanation() == "short"
        assert ExternalToolResult(reason="long").explanation() == "long"
        assert ExternalToolResult().explanation() == ""


@pytest.mark.unit
class TestAnalysisSummary:
    """What a run with no score says."""

    def test_no_score_shows_the_stand_in_and_reaches_nothing(self) -> None:
        """A run nobody scored has no grade and is not above any floor."""
        assert AnalysisSummary().grade_or("-") == "-"
        assert not AnalysisSummary().reaches(0.0)

    def test_the_floor_itself_is_reached(self) -> None:
        """An average equal to the floor is enough."""
        summary = AnalysisSummary(average_score=70.0, overall_grade="C")

        assert summary.grade_or("-") == "C"
        assert summary.reaches(70.0)
        assert not summary.reaches(70.1)


@pytest.mark.unit
class TestInitPlan:
    """What a run does to one entry."""

    def test_a_kept_file_is_not_written(self) -> None:
        """The author's file was there and stays."""
        kept = InitPlan(path="a.py", exists=True, action=InitAction.KEEP)

        assert kept.keeps_a_file()
        assert not kept.writes()

    def test_an_appended_file_is_written(self) -> None:
        """A file the run adds to was not left alone."""
        appended = InitPlan(path="a.py", exists=True, action=InitAction.APPEND)

        assert appended.writes()
        assert not appended.keeps_a_file()

    def test_a_kept_directory_is_nothing_to_report(self) -> None:
        """Only files hold something of the author's."""
        folder = InitPlan(
            path="docs",
            kind=InitEntryKind.DIRECTORY,
            exists=True,
            action=InitAction.KEEP,
        )

        assert not folder.keeps_a_file()


@pytest.mark.unit
def test_a_trigger_reads_only_its_own_list() -> None:
    """A phrase among the warnings earns nothing for an error's trigger."""
    trigger = SuggestionTrigger(
        phrase="Missing examples", kind=MessageKind.ERROR, suggestion="Run init"
    )
    message = ["Missing examples directory"]

    assert trigger.is_earned({MessageKind.ERROR: message, MessageKind.WARNING: []})
    assert not trigger.is_earned({MessageKind.ERROR: [], MessageKind.WARNING: message})
