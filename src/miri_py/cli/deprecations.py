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


class SurfaceKind(StrEnum):
    """What kind of surface a lifecycle record is about.

    `--describe` carries a lifecycle block on commands and on flags, so a
    deprecation must say which it is or it cannot be rendered in the
    right place.

    A third case exists that cli-describe-v1 cannot express: a single
    *choice* of an enumerated flag. `--format json` duplicates what
    `--json` already does and should retire while `--format` itself
    stays, and the schema has no slot for that — hence `carrier`, which
    names the flag a choice-level deprecation hangs on. Nothing occupies
    it yet: announcing the deprecation needs a release to announce it in,
    and the release number is not settled. Raised upstream.
    """

    COMMAND = "command"
    FLAG = "flag"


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
            still exists in `--describe` (MIRI-CLI-038) — a command or a
            flag, since both are surfaces a caller invokes.
        kind: Whether this record is about a command or a flag.
        carrier: For a FLAG record, the flag the deprecation attaches to
            in `--describe`. Empty for a command.
    """

    model_config = ConfigDict(frozen=True)

    surface: str = Field(default="")
    deprecated_since: str = Field(default="")
    removed_in: str = Field(default="")
    replacement: str = Field(default="")
    # `exclude=True`: internal to how `--describe` renders the block,
    # never published by `changelog`. See `to_wire`.
    kind: SurfaceKind = Field(default=SurfaceKind.COMMAND, exclude=True)
    carrier: str = Field(default="", exclude=True)

    def is_command(self) -> bool:
        """Whether this deprecation is about a whole command.

        Returns:
            True for a command record.
        """
        return self.kind is SurfaceKind.COMMAND

    def describe(self) -> str:
        """This deprecation as one line for a human reader.

        The renderer was assembling it: surface, arrow, replacement, and
        a conditional tail for `removed_in`. Whether a removal date is
        stated is a property of the record, so the record says it — a
        second renderer would otherwise re-derive the same conditional
        and could word it differently.

        Returns:
            The line, without leading punctuation or indentation, which
            belong to whatever is printing it.
        """
        tail = f", removed in {self.removed_in}" if self.removed_in else ""
        return f"{self.surface} → {self.replacement}{tail}"

    def to_wire(self) -> dict[str, str]:
        """The contract fields, and only those.

        Listed the four field names again as strings, so which fields
        are published was stated twice — once here and once on the
        model — and a renamed field would have gone on publishing under
        its old name. `kind` and `carrier` carry `exclude=True` instead:
        they steer where `--describe` renders the block and are ours,
        not the caller's, and putting them on the wire would invite a
        consumer to branch on an internal that carries no promise.

        Returns:
            What `changelog` publishes: the four fields MIRI-CLI-032
            requires.
        """
        published: dict[str, str] = self.model_dump()
        return published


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

DEPRECATIONS_BY_CARRIER: Final[dict[str, DeprecatedSurface]] = {
    entry.carrier: entry for entry in DEPRECATIONS if entry.carrier
}


def deprecation_on_flag(flag: str) -> DeprecatedSurface | None:
    """The deprecation a flag carries, if any.

    Args:
        flag: The flag name as invoked, e.g. ``"--format"``.

    Returns:
        Its record, or None when nothing about the flag is retiring.
    """
    return DEPRECATIONS_BY_CARRIER.get(flag)


class RemovedSurface(BaseModel):
    """A surface an earlier release advertised and this one does not.

    Invoking one MUST yield a structured error naming what happened
    (MIRI-CLI-033) — a generic "no such command" is indistinguishable
    from a typo, so an agent working from an older release's
    ``--describe`` cannot tell "I misspelled it" from "it is gone, and
    here is what replaced it".

    Attributes:
        surface: The command as it used to be invoked.
        removed_in: The release that removed it.
        replacement: The surface to use instead; empty when the
            capability was withdrawn rather than moved.
        note: Why it went, for the human-facing message.
    """

    model_config = ConfigDict(frozen=True)

    surface: str = Field(default="")
    removed_in: str = Field(default="")
    replacement: str = Field(default="")
    note: str = Field(default="")

    def detail(self) -> str:
        """What to tell someone who reached for this surface.

        `cli/main` built this string from four of these fields, which
        is the record describing itself.

        Returns:
            The explanation.
        """
        detail = f"`{self.surface}` was removed in {self.removed_in}"
        if self.note:
            detail += f" — {self.note}"
        return detail

    def suggestions(self) -> list[str]:
        """What to do instead.

        Returns:
            One suggestion: the replacement when there is one, and an
            explanation of the withdrawal when there is not.
        """
        if self.replacement:
            return [f"use `miri {self.replacement}` instead"]
        return [f"there is no replacement: {self.note or 'the surface was withdrawn'}"]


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

REMOVALS_BY_SURFACE: Final[dict[str, RemovedSurface]] = {
    entry.surface: entry for entry in REMOVALS
}


def removal_for(surface: str) -> RemovedSurface | None:
    """The removal record for a surface an earlier release advertised.

    Args:
        surface: The command name as invoked.

    Returns:
        Its record, or None when the name was never a surface here.
    """
    return REMOVALS_BY_SURFACE.get(surface)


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


def command_deprecations() -> tuple[DeprecatedSurface, ...]:
    """Deprecations that name a whole command.

    Returns:
        Only the command records — the ones `--describe` renders as a
        command lifecycle block.
    """
    return tuple(entry for entry in DEPRECATIONS if entry.is_command())
