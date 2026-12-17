"""The work order's order, which cheapest-first got wrong exactly once.

Fourteen owed rows with no ranking is a pile, so the work order sorts
them by effort and a producer reads the first line instead of making a
judgement. That is the right default, and it inverted the one case where
the order carries real consequence: moving files is expensive and
generating a document is cheap, so a wheel whose content installs
orphaned had its only runtime-breaking fix ranked LAST, behind optional
metadata.

The advice that produces is actively wrong. Generating more content into
a directory that installs detached from the package buys nothing — the
new document is as unreachable as the old one. A row that gates the
others has to outrank them, and effort orders what remains.

Found by a review panel reading two reports of one library side by side.
"""

from __future__ import annotations

from typing import Final

import pytest
from rich.console import Console

from miri_framework.reporting.lint_report import SubstanceDocument, SubstanceMetrics
from miri_py.features.score.cli.render import render_work_order

CHEAP: Final[int] = 1
DEAR: Final[int] = 3


def _row(name: str, effort: int, blocking: bool = False) -> SubstanceDocument:
    """One owed row.

    Args:
        name: Its label.
        effort: How many things to touch.
        blocking: Whether the rest wait on it.

    Returns:
        The row.
    """
    return SubstanceDocument(
        name=name,
        present=True,
        fix="do the thing",
        effort=effort,
        effort_unit="thing(s)",
        blocking=blocking,
    )


def _rendered(rows: list[SubstanceDocument]) -> str:
    """The work order as a reader sees it.

    Args:
        rows: The substance rows.

    Returns:
        The rendered text.
    """
    console = Console(record=True, width=100, no_color=True)
    render_work_order(console, SubstanceMetrics(documents=rows))
    return console.export_text()


@pytest.mark.unit
class TestABlockerOutranksACheaperRow:
    """The regression: expensive prerequisites sorted last."""

    def test_the_blocker_is_first_however_dear(self) -> None:
        """A three-file move beats two one-document jobs."""
        text = _rendered(
            [
                _row("generate a document", CHEAP),
                _row("regenerate another", CHEAP),
                _row("move the files", DEAR, blocking=True),
            ]
        )
        lines = [
            line
            for line in text.splitlines()
            if line.strip().startswith(("1.", "2.", "3."))
        ]

        assert "move the files" in lines[0]

    def test_it_says_why_it_is_first(self) -> None:
        """A reader must not read the order as a mistake.

        Without a reason the top line looks like the sort is broken —
        the dearest job first, in a list headed "cheapest".
        """
        text = _rendered([_row("cheap", CHEAP), _row("move", DEAR, blocking=True)])

        assert "unblocks the rest" in text

    def test_the_heading_stops_claiming_cheapest_first(self) -> None:
        """The heading described a sort the rows no longer follow."""
        text = _rendered([_row("cheap", CHEAP), _row("move", DEAR, blocking=True)])

        assert "blockers first" in text


@pytest.mark.unit
class TestNothingElseChanges:
    """The default is still right when nothing gates anything."""

    def test_without_a_blocker_it_is_cheapest_first(self) -> None:
        """The original behaviour, preserved."""
        text = _rendered([_row("dear", DEAR), _row("cheap", CHEAP)])
        lines = [
            line for line in text.splitlines() if line.strip().startswith(("1.", "2."))
        ]

        assert "cheap" in lines[0]
        assert "dear" in lines[1]

    def test_the_heading_is_honest_when_nothing_blocks(self) -> None:
        """No blocker, no promise of one."""
        text = _rendered([_row("dear", DEAR), _row("cheap", CHEAP)])

        assert "cheapest first" in text
        assert "blockers first" not in text

    def test_blockers_sort_among_themselves_by_effort(self) -> None:
        """Two prerequisites still order sensibly."""
        text = _rendered(
            [
                _row("dear blocker", DEAR, blocking=True),
                _row("cheap blocker", CHEAP, blocking=True),
                _row("ordinary", CHEAP),
            ]
        )
        lines = [
            line
            for line in text.splitlines()
            if line.strip().startswith(("1.", "2.", "3."))
        ]

        assert "cheap blocker" in lines[0]
        assert "dear blocker" in lines[1]
        assert "ordinary" in lines[2]

    def test_a_row_with_no_effort_is_not_owed(self) -> None:
        """Unchanged: the work order lists work, not status."""
        text = _rendered([_row("nothing owed", 0)])

        assert "nothing owed" not in text
