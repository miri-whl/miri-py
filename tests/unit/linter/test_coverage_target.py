"""The coverage target, as a number of symbols that really reaches it.

The inventory rows and the report's bars each rounded 30% of the surface to
the nearest whole symbol, in two different ways. With 15 public symbols the
bar said 5 and the row said 4, and 4 of 15 is 27%. A wheel that stopped
there was below the target, yet its examples row owed nothing and left the
work order.
"""

from __future__ import annotations

from typing import Final

import pytest

from miri_framework.reporting.lint_report import (
    LintReport,
    ReportScores,
    SubstanceDocument,
    SubstanceMetrics,
)
from miri_framework.reporting.pdf_summary import _substance_bars
from miri_py.features.score.engine.substance_lenses import ExamplesLens, SurfaceLens
from miri_py.features.score.engine.substance_rows import (
    FIX_EXAMPLES_THIN,
    examples_row,
)

#: Sizes where rounding to the nearest symbol fell short of 30%: 14 in both
#: places, 15 in the row only.
SHORT_SIZES: Final[tuple[tuple[int, int], ...]] = ((14, 5), (15, 5))


def _row(total: int, exercised: int) -> SubstanceDocument:
    """The examples row of a wheel with one example.

    Args:
        total: How many symbols the package declares.
        exercised: How many of them the example uses.

    Returns:
        The row.
    """
    names = frozenset(f"symbol_{number}" for number in range(total))
    surface = SurfaceLens(
        names=names,
        label="declared",
        declared=True,
        index_entries=total,
        with_purpose=total,
        purpose_fraction=1.0,
        headline_symbols=(),
        by_module={"core": names},
    )
    examples = ExamplesLens(
        discoverable=("pkg/examples/one.py",),
        orphaned=(),
        used=names,
        exercised=exercised,
        details=(),
        per_file_new=(exercised,),
    )
    return examples_row(examples, surface, "", {FIX_EXAMPLES_THIN: "{gap}"}, "pkg")


@pytest.mark.unit
class TestTheTargetIsReachable:
    """The stated count is the first one that clears the percentage."""

    @pytest.mark.parametrize(("total", "needed"), SHORT_SIZES)
    def test_the_row_and_the_bars_state_the_same_count(
        self, total: int, needed: int
    ) -> None:
        """One package gets one target, in the row and in both bars.

        Args:
            total: How many symbols the package declares.
            needed: The first count at or above 30%.
        """
        report = LintReport(
            scores=ReportScores(substance=SubstanceMetrics(api_symbols=total))
        )
        examples_bar, docs_bar, *_ = _substance_bars(report)

        assert f"({needed} of {total} symbols)" in _row(total, 1).target
        assert examples_bar.value.endswith(f"(target {needed})")
        assert docs_bar.value.endswith(f"(target {needed})")

    @pytest.mark.parametrize(("total", "needed"), SHORT_SIZES)
    def test_one_symbol_short_is_still_owed(self, total: int, needed: int) -> None:
        """A row below its target names its cost, so the work order lists it.

        Args:
            total: How many symbols the package declares.
            needed: The first count at or above 30%.
        """
        short = _row(total, needed - 1)
        met = _row(total, needed)

        assert short.is_work()
        assert "1 short of the 30% target" in short.fix
        assert not met.is_work()
        assert met.score == 1.0
