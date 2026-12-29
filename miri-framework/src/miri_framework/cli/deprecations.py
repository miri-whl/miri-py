"""Deprecation and removal records: the model, and the lookups.

One canonical record of a CLI's retiring surfaces, consumed by both
`--describe` (the lifecycle block) and `changelog --since` (the
release's deprecated list) — two copies of this data is how a
deprecation ends up announced in one surface and invisible in the
other, which the standard checks from both directions
(MIRI-CLI-031/032/036/038). The framework owns the record SHAPES and
the lookup discipline; which surfaces are actually retiring is the
product's data, injected as a `DeprecationRecord`.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class LifecycleStatus(StrEnum):
    """The lifecycle states a CLI surface can be in (cli-describe-v1)."""

    ACTIVE = "active"
    DEPRECATED = "deprecated"
    REMOVED = "removed"

    def is_dead_end(self) -> bool:
        """Whether a replacement that leads here leads nowhere.

        Returns:
            True for a surface that is deprecated or removed itself.
        """
        return self is not LifecycleStatus.ACTIVE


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
        deprecated_since: The release that ANNOUNCED the removal, empty
            when there was no cycle (an advertised stub withdrawn
            outright). Carried here because removing a surface must not
            erase the announcement: MIRI-CLI-036 requires the
            deprecation to appear in the changelog of the release that
            made it, and that release is in the past forever. Keeping
            the fact only on the deprecation list meant the record
            vanished on the day the promise was kept.
        reintroduced_in: The release that brought the name back as a
            new, working surface; empty while it stays retired. The
            removal is history and stays in the changelog of the release
            that made it, but a live command answers for the name from
            then on, never the removal error.
        also_spelled: Other names the same surface was invoked by, such as
            the ``--no-`` form of a flag.
    """

    model_config = ConfigDict(frozen=True)

    surface: str = Field(default="")
    removed_in: str = Field(default="")
    replacement: str = Field(default="")
    note: str = Field(default="")
    deprecated_since: str = Field(default="")
    reintroduced_in: str = Field(default="")
    also_spelled: tuple[str, ...] = Field(default=())

    def answers_to(self, surface: str) -> bool:
        """Whether a name on the command line is this surface.

        Args:
            surface: A command, or a command and one of its flags.

        Returns:
            True for the surface's name or another spelling of it.
        """
        return surface == self.surface or surface in self.also_spelled

    def is_retired(self) -> bool:
        """Whether the name is still gone.

        Returns:
            False once a later release brought the name back.
        """
        return not self.reintroduced_in

    def announcement(self) -> DeprecatedSurface:
        """The deprecation this removal was announced as.

        Returns:
            The record the announcing release's changelog reports.
        """
        return DeprecatedSurface(
            surface=self.surface,
            deprecated_since=self.deprecated_since,
            removed_in=self.removed_in,
            replacement=self.replacement,
        )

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


class DeprecationRecord(BaseModel):
    """A product's full retiring-surface record, with its lookups.

    Attributes:
        deprecations: Every currently-deprecated surface.
        removals: Every surface an earlier release advertised and this
            one does not.
    """

    model_config = ConfigDict(frozen=True)

    deprecations: tuple[DeprecatedSurface, ...] = Field(default=())
    removals: tuple[RemovedSurface, ...] = Field(default=())

    def deprecation_for(self, surface: str) -> DeprecatedSurface | None:
        """The deprecation record for one surface, if it has one.

        Args:
            surface: The command or flag name.

        Returns:
            Its record, or None when the surface is active.
        """
        for entry in self.deprecations:
            if entry.surface == surface:
                return entry
        return None

    def deprecation_on_flag(self, flag: str) -> DeprecatedSurface | None:
        """The deprecation a flag carries, if any.

        Args:
            flag: The flag name as invoked, e.g. ``"--format"``.

        Returns:
            Its record, or None when nothing about the flag is retiring.
        """
        for entry in self.deprecations:
            if entry.carrier and entry.carrier == flag:
                return entry
        return None

    def removal_for(self, surface: str) -> RemovedSurface | None:
        """The removal record for a surface an earlier release advertised.

        Args:
            surface: The command as invoked, or the command and one flag,
                such as ``"doctor --fix"``.

        Returns:
            Its record, or None when the name was never a surface here
            or a later release brought it back.
        """
        for entry in self.removals:
            if entry.answers_to(surface) and entry.is_retired():
                return entry
        return None

    def deprecations_in(self, release: str) -> tuple[DeprecatedSurface, ...]:
        """Deprecations announced by one release.

        Args:
            release: The release version string.

        Returns:
            The surfaces that release deprecated — what
            ``changelog --since`` must report for it (MIRI-CLI-036).
        """
        announced = tuple(
            entry for entry in self.deprecations if entry.deprecated_since == release
        )
        # A surface removed since then still announced its removal in
        # this release, and the changelog of a past release does not
        # change when a later one keeps the promise.
        kept = tuple(
            entry.announcement()
            for entry in self.removals
            if entry.deprecated_since == release
        )
        return announced + kept

    def command_deprecations(self) -> tuple[DeprecatedSurface, ...]:
        """Deprecations that name a whole command.

        Returns:
            Only the command records — the ones `--describe` renders as
            a command lifecycle block.
        """
        return tuple(entry for entry in self.deprecations if entry.is_command())
