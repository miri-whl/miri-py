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
# removal is still ahead. MIRI-CLI-037 forbids dropping a published one
# outright, so it waits here for at least one minor release
# (MIRI-CLI-035) and moves to REMOVALS when it goes.
DEPRECATIONS: Final[tuple[DeprecatedSurface, ...]] = ()

# What earlier releases advertised and this one does not. The surfaces
# 0.2.0 removed went without a deprecation cycle because they were stubs
# that never did the thing they named; the grace period applies to every
# surface since (see DEPRECATIONS).
REMOVALS: Final[tuple[RemovedSurface, ...]] = (
    # The four that 0.12.0 deprecated. Three did nothing, found by the MCP
    # readiness audit (F4); the fourth ran the old layered linter (layout
    # audit L1). There was no 0.13.0, so 0.14.0 is the next minor release.
    RemovedSurface(
        surface="upgrade-metadata",
        removed_in="0.14.0",
        replacement="generate",
        deprecated_since="0.12.0",
        note="it was never implemented; `generate` rewrites every metadata "
        "document from source",
    ),
    RemovedSurface(
        surface="doctor --fix",
        removed_in="0.14.0",
        replacement="doctor",
        deprecated_since="0.12.0",
        note="it never repaired anything; the report lists each problem "
        "with what to do about it",
    ),
    RemovedSurface(
        surface="validate --fix-auto",
        removed_in="0.14.0",
        replacement="init",
        deprecated_since="0.12.0",
        note="it fixed nothing; `init` creates the missing scaffold files",
    ),
    # 0.12.0's warning told people to pass `--no-include-miri`, so a
    # script may hold either spelling.
    RemovedSurface(
        surface="analyze-code --include-miri",
        removed_in="0.14.0",
        replacement="score",
        deprecated_since="0.12.0",
        note="the old linter's row is gone, so leave out --include-miri "
        "and --no-include-miri; `score` runs the standard's checks",
        also_spelled=("analyze-code --no-include-miri",),
    ),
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


def removal_for(surface: str) -> RemovedSurface | None:
    """The removal record for a surface an earlier release advertised.

    Args:
        surface: The command as invoked, or the command and one flag.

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


def deprecation_warning(surface: str) -> str:
    """The stderr line a deprecated surface prints when someone uses it.

    Built from the record, so the warning, `--describe` and `changelog`
    state one set of dates and one replacement. It goes to stderr, never
    stdout, so it cannot corrupt a `--json` payload (MIRI-CLI-011).

    Args:
        surface: The surface as the record names it, such as
            ``"lint"`` or ``"doctor --fix"``.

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
