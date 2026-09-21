"""miri-py's retiring CLI surfaces — the DATA half of the record.

The record shapes and the lookup discipline live in
`miri_framework.cli.deprecations`; this module states which of OUR
surfaces are deprecated or removed, and keeps the historical dotted
paths working. `lint` was superseded by `score` in 0.2.0 and keeps
working through 0.3.0, satisfying the one-minor-release grace period.
"""

from __future__ import annotations

from typing import Final

from miri_framework.cli.deprecations import (  # noqa: F401
    DeprecatedSurface,
    DeprecationRecord,
    LifecycleStatus,
    RemovedSurface,
    SurfaceKind,
)

DEPRECATIONS: Final[tuple[DeprecatedSurface, ...]] = (
    # Promised for 0.3.0, which never shipped — the version line went
    # 0.2.0 -> 0.6.0 when the tool's version began tracking the
    # standard's. A promise whose release never happened cannot be kept
    # by pretending it was, so it is re-dated to the next real release
    # rather than quietly dropped. The surface stays advertised and the
    # replacement stays named, which is what separates this from the
    # silent removal MIRI-CLI-030 exists to catch.
    DeprecatedSurface(
        surface="lint",
        deprecated_since="0.2.0",
        removed_in="0.7.0",
        replacement="score",
    ),
)

# Surfaces 0.1.0 advertised that 0.2.0 removed. Recorded honestly: all
# three were advertised stubs that never did the thing they named, which
# is why they went without a deprecation cycle. The grace period applies
# to working surfaces from 0.2.0 onward (see DEPRECATIONS).
REMOVALS: Final[tuple[RemovedSurface, ...]] = (
    RemovedSurface(
        surface="serve",
        removed_in="0.2.0",
        replacement="",
        note="never implemented; it was an advertised stub",
    ),
    RemovedSurface(
        surface="compare-agents",
        removed_in="0.2.0",
        replacement="",
        note="was an advertised stub; the honest replacement is the "
        "kill-or-validate experiment, which is not a CLI surface",
    ),
    RemovedSurface(
        surface="quality-report",
        removed_in="0.2.0",
        replacement="analyze-code",
        note="was an advertised stub",
    ),
    RemovedSurface(
        surface="validate-rules",
        removed_in="0.4.0",
        replacement="",
        note="it validated the legacy rule engine's definitions against "
        "their schema, and that engine is gone — 13 of its 16 rules never "
        "executed and the 3 that did reported files as missing that the "
        "wheel carries. The MIRI Standard checks replacing it are "
        "verified at load: the vendored mirror is content-hash pinned "
        "and its invariants are checked every time it is read",
    ),
)

#: The record every consumer reads — one object, both halves.
RECORD: Final[DeprecationRecord] = DeprecationRecord(
    deprecations=DEPRECATIONS, removals=REMOVALS
)


def deprecation_on_flag(flag: str) -> DeprecatedSurface | None:
    """The deprecation a flag carries, if any.

    Args:
        flag: The flag name as invoked, e.g. ``"--format"``.

    Returns:
        Its record, or None when nothing about the flag is retiring.
    """
    return RECORD.deprecation_on_flag(flag)


def removal_for(surface: str) -> RemovedSurface | None:
    """The removal record for a surface an earlier release advertised.

    Args:
        surface: The command name as invoked.

    Returns:
        Its record, or None when the name was never a surface here.
    """
    return RECORD.removal_for(surface)


def deprecation_for(surface: str) -> DeprecatedSurface | None:
    """The deprecation record for one surface, if it has one.

    Args:
        surface: The command or flag name.

    Returns:
        Its record, or None when the surface is active.
    """
    return RECORD.deprecation_for(surface)


def deprecations_in(release: str) -> tuple[DeprecatedSurface, ...]:
    """Deprecations announced by one release.

    Args:
        release: The release version (e.g. ``"0.2.0"``).

    Returns:
        The surfaces that release deprecated — what
        ``changelog --since`` must report for it (MIRI-CLI-036).
    """
    return RECORD.deprecations_in(release)


def command_deprecations() -> tuple[DeprecatedSurface, ...]:
    """Deprecations that name a whole command.

    Returns:
        Only the command records — the ones `--describe` renders as a
        command lifecycle block.
    """
    return RECORD.command_deprecations()
