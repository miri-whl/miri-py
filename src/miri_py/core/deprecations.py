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

# A surface belongs here only while it is still advertised and its
# removal is still ahead. The first three are advertised surfaces that do
# nothing, found by the MCP readiness audit (F4); the fourth runs the old
# layered linter (layout audit L1). Each shipped in a published release,
# so MIRI-CLI-037 forbids dropping it outright: it is deprecated in 0.12.0
# and goes in 0.14.0, the next minor release, since no 0.13.0 is planned
# (MIRI-CLI-035).
DEPRECATIONS: Final[tuple[DeprecatedSurface, ...]] = (
    # A stub since 0.2.0: it answers NOT_IMPLEMENTED whatever it is given.
    # `generate` already rewrites every metadata document from source.
    DeprecatedSurface(
        surface="upgrade-metadata",
        deprecated_since="0.12.0",
        removed_in="0.14.0",
        replacement="generate",
    ),
    # `doctor --fix` was stored and never read: it repaired nothing. The
    # report already lists each problem with what to do about it.
    DeprecatedSurface(
        surface="doctor --fix",
        deprecated_since="0.12.0",
        removed_in="0.14.0",
        replacement="doctor",
        kind=SurfaceKind.FLAG,
        carrier="--fix",
    ),
    # `validate --fix-auto` matched error messages by their wording, and
    # since #52 reworded them and made the `__init__.py` ones warnings,
    # it has matched none: it printed "Applying automatic fixes" and wrote
    # nothing. Every file it knew how to create, `init` already plans and
    # creates, with --dry-run.
    DeprecatedSurface(
        surface="validate --fix-auto",
        deprecated_since="0.12.0",
        removed_in="0.14.0",
        replacement="init",
        kind=SurfaceKind.FLAG,
        carrier="--fix-auto",
    ),
    # `analyze-code --include-miri`, on by default, adds a row scored by
    # `MIRILinter`, the layered linter from before the standard numbered
    # its checks. The command labels that row a vendor metric, not a MIRI
    # Standard score; `score` runs the standard's checks. The linter goes
    # with the flag, and the external tools' rows stay.
    DeprecatedSurface(
        surface="analyze-code --include-miri",
        deprecated_since="0.12.0",
        removed_in="0.14.0",
        replacement="score",
        kind=SurfaceKind.FLAG,
        carrier="--include-miri",
    ),
)

# Surfaces 0.1.0 advertised that 0.2.0 removed. Recorded honestly: all
# three were advertised stubs that never did the thing they named, which
# is why they went without a deprecation cycle. The grace period applies
# to working surfaces from 0.2.0 onward (see DEPRECATIONS).
REMOVALS: Final[tuple[RemovedSurface, ...]] = (
    # Deprecated in 0.2.0 and removed in 0.7.0, the release it was
    # promised for. It was first promised for 0.3.0, which never
    # shipped, and re-dated once when the version line jumped to the
    # standard's — re-dating a second time would have made the date
    # meaningless, which is the failure MIRI-CLI-030 exists to catch.
    # The `MIRILinter` library it drove is NOT removed: the deprecation
    # named a CLI command, and the class stays exported from
    # `miri_py.linter` for callers using it directly.
    RemovedSurface(
        surface="lint",
        removed_in="0.7.0",
        replacement="score",
        deprecated_since="0.2.0",
        note="superseded by `score`, which runs the standard's checklist; "
        "`lint` ran the legacy layered validators and said so on every run",
    ),
    # The 0.1.0 stub promised a development server for a project's
    # metadata and never ran one. 0.12.0 reuses the name for the producer
    # MCP server, which serves a project to an agent: the same purpose,
    # now implemented. The removal stays here as history.
    RemovedSurface(
        surface="serve",
        removed_in="0.2.0",
        replacement="",
        note="never implemented; it was an advertised stub",
        reintroduced_in="0.12.0",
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


def deprecation_warning(surface: str) -> str:
    """The stderr line a deprecated surface prints when someone uses it.

    Built from the record, so the warning, `--describe` and `changelog`
    state one set of dates and one replacement. It goes to stderr, never
    stdout, so it cannot corrupt a `--json` payload (MIRI-CLI-011).

    Args:
        surface: The surface as the record names it, such as
            ``"upgrade-metadata"`` or ``"doctor --fix"``.

    Returns:
        The warning line.

    Raises:
        KeyError: When the surface has no deprecation record, which is a
            programming error: only a recorded surface may warn.
    """
    record = RECORD.deprecation_for(surface)
    if record is None:
        raise KeyError(surface)
    return (
        f"warning: `miri {record.surface}` is deprecated since "
        f"{record.deprecated_since} and is removed in {record.removed_in}; "
        f"use `miri {record.replacement}` instead."
    )
