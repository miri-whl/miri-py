"""How the console decides what to show, and how much of it.

The overall-score panel was an if/elif chain of four bare cut-points
carrying five styles and five star strings. Each display limit was
written three times per site — once to slice the list, once to test
whether it overflowed, once to subtract in the "+N more" line — and the
errors block and the warnings block were the same seven lines twice
over, each spelling its severity as a bare string while
`violation_analyzer` already declared both as constants.

This is the fourth five-band scale in the package and agrees with none
of the others. It is named here, not unified: whether any of the four
are meant to be the same scale is an open decision.
"""

from __future__ import annotations

import pytest

from miri_py.linter.reporting.console_display import (
    BANDS_BY_FLOOR_DESCENDING,
    MAX_MESSAGE_LENGTH,
    MAX_SHOWN_ERRORS,
    ScoreBand,
    overflow,
    shortened,
)


class TestScoreBands:
    """The band a score falls in."""

    @pytest.mark.parametrize(
        ("score", "style"),
        [
            (100, "green"),
            (80, "green"),
            (79.9, "yellow"),
            (60, "yellow"),
            (59.9, "orange3"),
            (40, "orange3"),
            (39.9, "red3"),
            (20, "red3"),
            (19.9, "red"),
            (0, "red"),
        ],
    )
    def test_every_boundary(self, score: float, style: str) -> None:
        """Each cut-point, exactly where the chain had it."""
        assert ScoreBand.for_score(score).style == style

    def test_a_negative_score_is_the_lowest_band(self) -> None:
        """Below every floor still resolves."""
        assert ScoreBand.for_score(-5) is ScoreBand.CRITICAL

    def test_each_band_carries_its_own_floor(self) -> None:
        """The four cut-points live on the members."""
        assert ScoreBand.EXCELLENT.floor == 80.0
        assert ScoreBand.GOOD.floor == 60.0
        assert ScoreBand.FAIR.floor == 40.0
        assert ScoreBand.POOR.floor == 20.0
        assert ScoreBand.CRITICAL.floor == 0.0

    def test_scan_order_is_derived(self) -> None:
        """The order is computed from the floors, not restated."""
        floors = [band.floor for band in BANDS_BY_FLOOR_DESCENDING]

        assert floors == sorted(floors, reverse=True)
        assert set(BANDS_BY_FLOOR_DESCENDING) == set(ScoreBand)

    @pytest.mark.parametrize("band", list(ScoreBand))
    def test_a_bands_own_floor_earns_it(self, band: ScoreBand) -> None:
        """Each floor resolves back to the band that declares it."""
        assert ScoreBand.for_score(band.floor) is band

    def test_stars_descend_with_the_bands(self) -> None:
        """More stars for a higher band, in order."""
        counts = [len(band.stars) for band in BANDS_BY_FLOOR_DESCENDING]

        assert counts == sorted(counts, reverse=True)

    def test_this_scale_disagrees_with_the_others(self) -> None:
        """A deliberate, recorded discrepancy.

        `ComplianceLevel` bands at 90/75/50/25; this one at 80/60/40/20.
        A package scoring 62 is Standard by one and the second band by
        the other. Named rather than unified — see the audit.
        """
        from miri_py.linter.models.results import ComplianceLevel

        theirs = {level.floor for level in ComplianceLevel}
        ours = {band.floor for band in ScoreBand}

        assert theirs != ours


class TestDisplayLimits:
    """How much of a long list is shown."""

    def test_overflow_counts_what_is_hidden(self) -> None:
        """`len(x) - limit`, written once."""
        assert overflow(12, 10) == 2

    def test_nothing_hidden_when_under_the_limit(self) -> None:
        """A short list overflows by nothing, not by a negative."""
        assert overflow(3, 10) == 0

    def test_exactly_at_the_limit_hides_nothing(self) -> None:
        """The boundary the `>` comparison had."""
        assert overflow(MAX_SHOWN_ERRORS, MAX_SHOWN_ERRORS) == 0


class TestMessageShortening:
    """Messages cut to the table's width."""

    def test_a_short_message_is_untouched(self) -> None:
        """Nothing is added when nothing is cut."""
        assert shortened("short") == "short"

    def test_a_long_message_is_marked(self) -> None:
        """The cut is visible, at the declared width."""
        result = shortened("x" * 50)

        assert result.startswith("x" * MAX_MESSAGE_LENGTH)
        assert result.endswith("...")

    def test_exactly_at_the_limit_is_untouched(self) -> None:
        """The boundary the `>` comparison had."""
        exact = "x" * MAX_MESSAGE_LENGTH

        assert shortened(exact) == exact
