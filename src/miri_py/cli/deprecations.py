"""The canonical record of every deprecated CLI surface.

One source of truth, consumed by both `--describe` (the `lifecycle` block
on a command) and `changelog --since` (the release's `deprecated` list).
Two copies of this data is how a deprecation ends up announced in one
surface and invisible in the other — which the standard checks for from
both directions (MIRI-CLI-031/032/036/038).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field


class LifecycleStatus(StrEnum):
    """The lifecycle states a CLI surface can be in (cli-describe-v1)."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    REMOVED = "removed"


class DeprecatedSurface(BaseModel):
    """One deprecated surface: what, when, until when, and what replaces it.

    Attributes:
        surface: The command or flag name as invoked.
        deprecated_since: Release that deprecated it — required by
            MIRI-CLI-032 whenever status is deprecated.
        removed_in: Release that will remove it. Declared ahead of time so
            a consumer can plan; the standard requires at least one minor
            release of overlap (MIRI-CLI-035).
        replacement: The surface to use instead. Must name a surface that
            still exists in `--describe` (MIRI-CLI-038).
    """

    model_config = ConfigDict(frozen=True)

    surface: str = Field(default="")
    deprecated_since: str = Field(default="")
    removed_in: str = Field(default="")
    replacement: str = Field(default="")


# Every currently-deprecated surface. `lint` was superseded by `score` in
# 0.2.0 and keeps working through 0.3.0, satisfying the one-minor-release
# grace period.
DEPRECATIONS: Final[tuple[DeprecatedSurface, ...]] = (
    DeprecatedSurface(
        surface="lint",
        deprecated_since="0.2.0",
        removed_in="0.3.0",
        replacement="score",
    ),
)

DEPRECATIONS_BY_SURFACE: Final[dict[str, DeprecatedSurface]] = {
    entry.surface: entry for entry in DEPRECATIONS
}


def deprecation_for(surface: str) -> DeprecatedSurface | None:
    """The deprecation record for one surface, if it has one.

    Args:
        surface: The command or flag name.

    Returns:
        Its record, or None when the surface is active.
    """
    return DEPRECATIONS_BY_SURFACE.get(surface)


def deprecations_in(release: str) -> tuple[DeprecatedSurface, ...]:
    """Deprecations announced by one release.

    Args:
        release: The release version (e.g. ``"0.2.0"``).

    Returns:
        The surfaces that release deprecated — what
        ``changelog --since`` must report for it (MIRI-CLI-036).
    """
    return tuple(entry for entry in DEPRECATIONS if entry.deprecated_since == release)
