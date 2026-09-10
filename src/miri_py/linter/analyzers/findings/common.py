"""What every analyzer's findings share.

The percentage guard each analyzer wrote by hand, and the notes and
sentinels more than one of them reported.
"""

from __future__ import annotations

from ..base import (
    NOTE_NO_PYTHON_FILES,
    PERCENTAGE_MULTIPLIER,
    PERFECT_PERCENTAGE,
    REPORTED_PRECISION,
)

__all__ = [
    "NOTE_NO_PYTHON_FILES",
    "PERCENTAGE_MULTIPLIER",
    "PERFECT_PERCENTAGE",
    "REPORTED_PRECISION",
    "UNMEASURED",
    "percentage",
]

# A metrics key present but unmeasurable reports None rather than a
# number that would read as a measurement.
UNMEASURED: None = None


def percentage(part: int, whole: int) -> float:
    """One count as a percentage of another.

    An empty whole is complete rather than a division: nothing to
    document is fully documented, which is what each caller's
    `if total > 0 ... else 100.0` guard said.

    Args:
        part: How many qualified.
        whole: How many there were.

    Returns:
        The percentage, or 100.0 when there were none.
    """
    if whole <= 0:
        return PERFECT_PERCENTAGE
    return (part / whole) * PERCENTAGE_MULTIPLIER
