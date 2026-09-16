"""The band a final score falls in.

Four bare cut-points in an if/elif chain, with five string labels in its
branches. This is the fourth five-band scale in the package and agrees
with none of the others; it is named here rather than unified, since
whether any of them are meant to be one scale is an open decision.
"""

from __future__ import annotations

import pytest

from miri_framework.scoring.base import (
    LEVELS_BY_FLOOR_DESCENDING,
    MEDIUM_VIOLATION_LIMIT,
    TOTAL_VIOLATION_LIMIT,
    QualityLevel,
)


class TestBands:
    """Each cut-point, where the chain had it."""

    @pytest.mark.parametrize(
        ("score", "label"),
        [
            (100, "Excellent"),
            (90, "Excellent"),
            (89.9, "Good"),
            (75, "Good"),
            (74.9, "Fair"),
            (60, "Fair"),
            (59.9, "Poor"),
            (40, "Poor"),
            (39.9, "Critical"),
            (0, "Critical"),
        ],
    )
    def test_boundary(self, score: float, label: str) -> None:
        """The label is the member's own value."""
        assert QualityLevel.for_score(score) == label

    def test_below_every_floor(self) -> None:
        """A negative score still resolves."""
        assert QualityLevel.for_score(-1) is QualityLevel.CRITICAL

    def test_each_level_carries_its_floor(self) -> None:
        """The four cut-points live on the members."""
        assert QualityLevel.EXCELLENT.floor == 90.0
        assert QualityLevel.GOOD.floor == 75.0
        assert QualityLevel.FAIR.floor == 60.0
        assert QualityLevel.POOR.floor == 40.0
        assert QualityLevel.CRITICAL.floor == 0.0

    def test_scan_order_is_derived(self) -> None:
        """Sorted from the floors, not restated."""
        floors = [level.floor for level in LEVELS_BY_FLOOR_DESCENDING]

        assert floors == sorted(floors, reverse=True)
        assert set(LEVELS_BY_FLOOR_DESCENDING) == set(QualityLevel)

    @pytest.mark.parametrize("level", list(QualityLevel))
    def test_a_levels_own_floor_earns_it(self, level: QualityLevel) -> None:
        """Each floor resolves back to the level that declares it."""
        assert QualityLevel.for_score(level.floor) is level

    def test_labels_are_unchanged(self) -> None:
        """The strings the chain's branches assigned."""
        assert [level.value for level in LEVELS_BY_FLOOR_DESCENDING] == [
            "Excellent",
            "Good",
            "Fair",
            "Poor",
            "Critical",
        ]

    def test_this_scale_disagrees_with_the_others(self) -> None:
        """A recorded discrepancy, not an accident.

        `ComplianceLevel` bands at 90/75/50/25 and this at 90/75/60/40.
        A package scoring 55 is Standard by one and Poor by the other.
        """
        from miri_py.linter.models.results import ComplianceLevel

        assert {level.floor for level in ComplianceLevel} != {
            level.floor for level in QualityLevel
        }


class TestRecommendationLimits:
    """The two counts above which advice is offered."""

    def test_limits_are_named(self) -> None:
        """Both were bare numbers in their conditions."""
        assert MEDIUM_VIOLATION_LIMIT == 3
        assert TOTAL_VIOLATION_LIMIT == 10
