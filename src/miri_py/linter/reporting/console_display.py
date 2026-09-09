"""How the console decides what to show, and how much of it.

The overall-score panel was an if/elif chain of four bare cut-points
carrying five styles and five star strings. Each display limit was
written three times per site — once to slice the list, once to test
whether it overflowed, once to subtract in the "+N more" line — and the
errors block and the warnings block were the same seven lines twice.

Split out of `enhanced_console`, which the extraction pushed over the
700-line cap.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from .violation_analyzer import ViolationItem


class ScoreBand(StrEnum):
    """A band of the overall score, and how the console renders it.

    The four cut-points, five styles and five star strings were an
    if/elif chain of bare numbers. Each member carries its own floor now,
    so the band and its presentation cannot drift apart.

    This is the fourth five-band scale in the package and it agrees with
    none of the others — `ComplianceLevel` bands at 90/75/50/25,
    `scoring.base` at 90/75/60/40, `analysis_report` at 90/80/70/60, and
    this at 80/60/40/20. Whether any of them are meant to be the same
    scale is an open question; they are named here rather than unified,
    so the disagreement is at least visible.

    Attributes:
        floor: The lowest score that earns this band.
        style: The Rich style the panel is drawn in.
        stars: The rating shown beside the score.
    """

    floor: float
    style: str
    stars: str

    def __new__(cls, value: str, floor: float, style: str, stars: str) -> ScoreBand:
        """Build a member carrying its floor and presentation.

        Args:
            value: The band's name.
            floor: The lowest score that earns it.
            style: The Rich style to draw in.
            stars: The star rating to show.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.floor = floor
        member.style = style
        member.stars = stars
        return member

    EXCELLENT = ("excellent", 80.0, "green", "⭐⭐⭐⭐⭐")
    GOOD = ("good", 60.0, "yellow", "⭐⭐⭐⭐")
    FAIR = ("fair", 40.0, "orange3", "⭐⭐⭐")
    POOR = ("poor", 20.0, "red3", "⭐⭐")
    CRITICAL = ("critical", 0.0, "red", "⭐")

    @classmethod
    def for_score(cls, score: float) -> ScoreBand:
        """The band a score falls in.

        Args:
            score: The overall score.

        Returns:
            The highest band whose floor the score reaches.
        """
        for band in BANDS_BY_FLOOR_DESCENDING:
            if score >= band.floor:
                return band
        return cls.CRITICAL


# The bands, highest floor first — the order `for_score` asks in.
BANDS_BY_FLOOR_DESCENDING: Final[tuple[ScoreBand, ...]] = tuple(
    sorted(ScoreBand, key=lambda band: band.floor, reverse=True)
)
# How many of each kind the console shows before summarising the rest.
# Each of these was written three times per site — once to slice, once
# to compare, once to subtract in the "+N more" line.
MAX_SHOWN_ERRORS: Final[int] = 10
MAX_SHOWN_WARNINGS: Final[int] = 10
MAX_SHOWN_SUGGESTIONS: Final[int] = 10
MAX_SHOWN_TOOL_ISSUES: Final[int] = 3
MAX_SHOWN_CATEGORY_EXAMPLES: Final[int] = 2
# The layer whose panel carries the discovery and tool sections.
STANDARD_WHL_LAYER: Final[str] = "Standard WHL Compliance"
# Longer messages are cut to this and marked.
MAX_MESSAGE_LENGTH: Final[int] = 30
ELLIPSIS: Final[str] = "..."


def overflow(total: int, limit: int) -> int:
    """How many items a display limit leaves out.

    Args:
        total: How many there are.
        limit: How many are shown.

    Returns:
        The remainder, never negative.
    """
    return max(total - limit, 0)


def _severity_block(
    violations: list[ViolationItem],
    heading: str,
    noun: str,
    limit: int,
    show_all: bool,
) -> list[str]:
    """The lines one severity group contributes to a layer panel.

    The errors block and the warnings block were the same seven lines
    twice over, each spelling its limit three times — once to slice,
    once to compare, once to subtract.

    Args:
        violations: The violations at this severity.
        heading: The label above them.
        noun: What to call them in the overflow line.
        limit: How many to show.
        show_all: Whether the caller asked for every one.

    Returns:
        The lines, empty when there are no violations.
    """
    if not violations:
        return []

    shown = violations if show_all else violations[:limit]
    lines = [heading]
    lines.extend(f"  • {violation.message}" for violation in shown)

    hidden = 0 if show_all else overflow(len(violations), limit)
    if hidden:
        lines.append(f"  • (+{hidden} more {noun})")

    return lines


def shortened(message: str) -> str:
    """A message cut to the width the table allows.

    Args:
        message: The violation message.

    Returns:
        The message, marked when it was cut.
    """
    if len(message) <= MAX_MESSAGE_LENGTH:
        return message
    return message[:MAX_MESSAGE_LENGTH] + ELLIPSIS
