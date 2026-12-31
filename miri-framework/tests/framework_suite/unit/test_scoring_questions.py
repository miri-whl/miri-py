"""What the scoring records and the report's artifact answer themselves."""

from __future__ import annotations

import pytest

from miri_framework.naming import escape_name
from miri_framework.reporting.lint_report import ReportArtifact
from miri_framework.scoring.base import (
    MEDIUM_VIOLATION_LIMIT,
    TOTAL_VIOLATION_LIMIT,
    ScoreExplanation,
    ScoringConfig,
    ViolationSeverity,
)


@pytest.mark.unit
class TestTheConfigKeepsAScoreInRange:
    """Every method asks its configuration, so none can forget an end."""

    @pytest.mark.parametrize(
        ("score", "kept"), [(10.0, 20.0), (20.0, 20.0), (50.0, 50.0), (90.0, 70.0)]
    )
    def test_a_score_outside_moves_to_the_nearest_end(
        self, score: float, kept: float
    ) -> None:
        """A score inside the range is left alone.

        Args:
            score: What a formula came to.
            kept: What the method reports.
        """
        config = ScoringConfig(
            method_name="custom", description="A range", min_score=20.0, max_score=70.0
        )

        assert config.clamp(score) == kept


@pytest.mark.unit
class TestTheExplanationAdvises:
    """The recommendations follow from the counts it holds."""

    def test_nothing_counted_means_no_advice(self) -> None:
        """A clean run has nothing to improve."""
        assert ScoreExplanation().recommendations() == []

    def test_the_limits_themselves_are_allowed(self) -> None:
        """Advice starts one above each limit."""
        at_limit = ScoreExplanation(
            total_violations=TOTAL_VIOLATION_LIMIT,
            violations_by_severity={ViolationSeverity.MEDIUM: MEDIUM_VIOLATION_LIMIT},
        )
        above = ScoreExplanation(
            total_violations=TOTAL_VIOLATION_LIMIT + 1,
            violations_by_severity={
                ViolationSeverity.MEDIUM: MEDIUM_VIOLATION_LIMIT + 1
            },
        )

        assert at_limit.recommendations() == []
        assert len(above.recommendations()) == 2

    def test_the_most_severe_comes_first(self) -> None:
        """Critical violations are named before high ones."""
        explanation = ScoreExplanation(
            total_violations=2,
            violations_by_severity={
                ViolationSeverity.HIGH: 1,
                ViolationSeverity.CRITICAL: 1,
            },
        )

        critical, high = explanation.recommendations()

        assert "critical" in critical
        assert "high-severity" in high


@pytest.mark.unit
class TestTheArtifactSpellsItsName:
    """One distribution name, spelled for each place that uses it."""

    def test_whitespace_is_trimmed(self) -> None:
        """A purl of spaces is no purl."""
        artifact = ReportArtifact(name=" pkg ", version=" 1.0 ", purl="  ").trimmed()

        assert (artifact.name, artifact.version) == ("pkg", "1.0")
        assert artifact.purl is None

    def test_the_wheels_own_import_package_wins(self) -> None:
        """The distribution name stands in only when it isn't known."""
        known = ReportArtifact(name="My-Odd.Pkg", import_name="odd")
        unknown = ReportArtifact(name="My-Odd.Pkg")

        assert known.module_name() == "odd"
        assert unknown.module_name() == "my_odd_pkg"

    def test_filenames(self) -> None:
        """A wheel escapes the name; a saved report keeps it."""
        artifact = ReportArtifact(name="My-Odd..Pkg", version="2.0")

        assert artifact.pure_wheel() == "My_Odd_Pkg-2.0-py3-none-any.whl"
        assert artifact.file_stem() == "My-Odd..Pkg-2.0"
        assert escape_name("plain") == "plain"
