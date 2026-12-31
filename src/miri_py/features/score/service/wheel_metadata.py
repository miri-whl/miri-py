"""Whether a wheel ships agent metadata, asked without scoring it."""

from __future__ import annotations

from pathlib import Path

from ..engine.context import WheelContext


def ships_agent_metadata(wheel: Path) -> bool:
    """Whether a consumer who installs a wheel can open its metadata.

    Read through the same context the checks use, so a build's warning and
    the score cannot disagree about which documents count.

    Args:
        wheel: The wheel.

    Returns:
        False when no import package in it carries `agent-metadata/`. A
        file that is not a readable archive answers True: that is another
        problem, and this must not name the wrong one.
    """
    context = WheelContext(wheel)
    return context.archive is None or context.has_agent_metadata_dir
