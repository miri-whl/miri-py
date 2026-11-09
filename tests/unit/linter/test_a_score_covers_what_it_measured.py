"""A number nobody computed must not reach a reader as a measurement.

`BestPracticesResult` scored itself as
`security * 0.4 + 85.0 * 0.3 + 80.0 * 0.3`. Both literals sat in
`best_practices.py` under a TODO, so sixty per cent of the layer was a
constant: it could not fall below 49.5 or rise above 89.5 for any
package on earth, and it reached `miri analyze-code` as part of the
average printed beside an Overall Grade.

That is the defect this project argues against to the standards body.
`truncated`, the absent-payload rule and `MIRI-CONSUMER-011` all exist
so a reader can tell a measurement from a gap. The argument applies to
our own output, and it was not being applied.

The layer is scored over the security scan alone now, and names what
it does not cover instead of scoring it.
"""

from __future__ import annotations

import pytest

from miri_py.linter.constants.measurement import (
    UNMEASURED_DIMENSIONS,
    UNMEASURED_NOTE,
)
from miri_py.linter.models.layers import (
    BestPracticesResult,
    PerformanceMetrics,
    SecurityAssessment,
)


def _result(security_score: float) -> BestPracticesResult:
    """One layer result at a given security score.

    Args:
        security_score: What the scan reported.

    Returns:
        The layer result.
    """
    return BestPracticesResult(
        is_valid=True,
        score=0.0,
        security_assessment=SecurityAssessment(security_score=security_score),
        performance_metrics=PerformanceMetrics(package_size_mb=1.0),
    )


@pytest.mark.unit
class TestTheScoreMovesWithThePackage:
    """A summary that cannot separate two artifacts has failed."""

    def test_the_full_range_is_reachable(self) -> None:
        """It was pinned between 49.5 and 89.5 whatever the input.

        Those two bounds are what the constants forced, and they are
        the measurement that made this a defect rather than a tidying
        job.
        """
        assert _result(0.0).overall_best_practices_score == 0.0
        assert _result(100.0).overall_best_practices_score == 100.0

    def test_a_worse_package_scores_lower(self) -> None:
        """The only thing a summary number owes a reader."""
        assert (
            _result(10.0).overall_best_practices_score
            < _result(90.0).overall_best_practices_score
        )


@pytest.mark.unit
class TestTheGapIsNamedRatherThanScored:
    """An absent number says 'not measured'; 85.0 said 'this is it'."""

    def test_the_unmeasured_dimensions_are_reported(self) -> None:
        """A reader is told what the score does not cover."""
        assert _result(50.0).unmeasured == UNMEASURED_DIMENSIONS
        assert "performance" in UNMEASURED_DIMENSIONS
        assert "maintainability" in UNMEASURED_DIMENSIONS

    @pytest.mark.parametrize(
        "field", ["performance_score", "dependency_count", "import_time_ms"]
    )
    def test_no_unmeasured_metric_carries_a_number(self, field: str) -> None:
        """Each of these was a literal published as a measurement.

        Args:
            field: The metric that must stay unset.
        """
        assert getattr(_result(50.0).performance_metrics, field) is None

    def test_maintainability_is_unset(self) -> None:
        """80.0, hardcoded, weighted at 0.3."""
        assert _result(50.0).maintainability_score is None

    def test_the_measured_dimension_still_carries_its_value(self) -> None:
        """Removing the fabrications must not remove the real one."""
        assert _result(50.0).performance_metrics.package_size_mb == 1.0

    def test_the_note_names_both_gaps(self) -> None:
        """It is printed wherever the blend is, so it has to say both."""
        for dimension in UNMEASURED_DIMENSIONS:
            assert dimension in UNMEASURED_NOTE
