"""The commands and flags a `--describe` document declares, and their lifecycle.

The lifecycle rules (031, 032, 034 and 038) read the same things: every
command, subcommand and flag, the `lifecycle` block each may carry, and
whether a surface named in words (a changelog entry, a replacement, a
suggestion) is one the document declares. The models read loosely: a
mark the subject spelled wrong is a value the safety test refuses, not a
reason to drop the entry, so a broken document still shows its surfaces.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final, TypeVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

FLAG_PREFIX: Final[str] = "-"
FLAG_VALUE_SEPARATOR: Final[str] = "="
DRY_RUN: Final[str] = "--dry-run"
STATUS_DEPRECATED: Final[str] = "deprecated"
STATUS_REMOVED: Final[str] = "removed"
#: The statuses that make a surface a dead end to point a caller at.
DEAD_ENDS: Final[frozenset[str]] = frozenset({STATUS_DEPRECATED, STATUS_REMOVED})


class LifecycleBlock(BaseModel):
    """A `lifecycle` object, as far as the lifecycle rules read it.

    Each field is kept as the subject wrote it, so a rule can tell an
    absent field from one of the wrong type.

    Attributes:
        status: `active`, `deprecated` or `removed`.
        deprecated_since: The release that began the deprecation.
        removed_in: The release that removes the surface.
        replacement: The surface to use instead.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    status: JsonValue = None
    deprecated_since: JsonValue = None
    removed_in: JsonValue = None
    replacement: JsonValue = None

    @property
    def deprecated(self) -> bool:
        """Whether the block says the surface is deprecated.

        Returns:
            True for status `deprecated`.
        """
        return self.status == STATUS_DEPRECATED


class SurfaceEntry(BaseModel):
    """A command's or a flag's entry, as far as the lifecycle rules read it.

    Attributes:
        name: The command or flag.
        mutating: Its `mutating` mark, as written.
        destructive: Its `destructive` mark, as written.
        open_world: Its `open_world` mark, as written (describe-v2).
        uses_model: Its `uses_model` mark, as written (describe-v2).
        lifecycle: Its `lifecycle` value, as written.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str
    mutating: JsonValue = None
    destructive: JsonValue = None
    open_world: JsonValue = None
    uses_model: JsonValue = None
    lifecycle: JsonValue = None

    def block(self) -> LifecycleBlock | None:
        """The entry's lifecycle block.

        Returns:
            The block; None when the entry carries none. A value that is
            not an object reads as a block whose status is that value, so
            it is never mistaken for a deprecation.
        """
        if self.lifecycle is None:
            return None
        if isinstance(self.lifecycle, dict):
            return LifecycleBlock.model_validate(self.lifecycle)
        return LifecycleBlock(status=self.lifecycle)

    def leaves_alone(self) -> bool:
        """Whether a flag's entry says passing it changes nothing a command didn't.

        Returns:
            True when no mark on the flag is anything but false or absent.
        """
        return all(
            mark is None or mark is False
            for mark in (self.mutating, self.destructive, self.open_world)
        )


Entry = TypeVar("Entry", bound=SurfaceEntry)


class CommandEntry(SurfaceEntry):
    """A command's entry, with its flags and subcommands.

    Attributes:
        flags: Its flag entries, as written.
        subcommands: Its subcommand entries, as written.
    """

    flags: JsonValue = Field(default=None)
    subcommands: JsonValue = Field(default=None)

    def flag_entries(self) -> list[SurfaceEntry]:
        """Its flags that have a name.

        Returns:
            The flag entries.
        """
        return _entries(self.flags, SurfaceEntry)

    def subcommand_entries(self) -> list[CommandEntry]:
        """Its subcommands that have a name.

        Returns:
            The subcommand entries.
        """
        return _entries(self.subcommands, CommandEntry)

    def declared_safe(self) -> bool:
        """Whether the entry declares the command safe to run with no arguments.

        The J4 run policy, as `DescribedCommand.declared_safe` states it: all
        four marks present and false.

        Returns:
            True when they are.
        """
        return all(
            mark is False
            for mark in (
                self.mutating,
                self.destructive,
                self.open_world,
                self.uses_model,
            )
        )

    def offers_dry_run(self) -> bool:
        """Whether the command declares a `--dry-run` flag.

        Returns:
            True when it does.
        """
        return any(flag.name == DRY_RUN for flag in self.flag_entries())


def _entries(value: JsonValue, model: type[Entry]) -> list[Entry]:
    """The entries in a list that read as the model, in order.

    Args:
        value: The list, as written.
        model: The entry's model.

    Returns:
        The entries; one that does not read is left out.
    """
    found: list[Entry] = []
    for item in value if isinstance(value, list) else []:
        try:
            found.append(model.model_validate(item))
        except ValidationError:
            continue
    return found


def command_entries(commands: JsonValue) -> list[CommandEntry]:
    """A document's top-level commands.

    Args:
        commands: Its `commands` array.

    Returns:
        The command entries.
    """
    return _entries(commands, CommandEntry)


@dataclass(frozen=True)
class Marked:
    """One surface: a command, or a flag on one.

    Attributes:
        path: The command's path from the top.
        command: The command's entry.
        flag: The flag's entry; None when the surface is the command.
    """

    path: tuple[str, ...]
    command: CommandEntry
    flag: SurfaceEntry | None = None

    @property
    def entry(self) -> SurfaceEntry:
        """The surface's own entry.

        Returns:
            The flag's entry, else the command's.
        """
        return self.flag if self.flag is not None else self.command

    @property
    def words(self) -> tuple[str, ...]:
        """The surface as a caller types it.

        Returns:
            The command path, and the flag when there is one.
        """
        return self.path if self.flag is None else (*self.path, self.flag.name)

    @property
    def said(self) -> str:
        """The surface in words.

        Returns:
            Its words, space-separated.
        """
        return " ".join(self.words)


def every_surface(
    commands: list[CommandEntry], parents: tuple[str, ...] = ()
) -> Iterator[Marked]:
    """Each command, subcommand and flag, depth first.

    Args:
        commands: The entries at one level.
        parents: The path above them.

    Yields:
        Each surface.
    """
    for command in commands:
        path = (*parents, command.name)
        yield Marked(path, command)
        for flag in command.flag_entries():
            yield Marked(path, command, flag)
        yield from every_surface(command.subcommand_entries(), path)


def find_command(
    commands: list[CommandEntry], path: tuple[str, ...]
) -> CommandEntry | None:
    """The command at a path.

    Args:
        commands: The top-level entries.
        path: The command path.

    Returns:
        Its entry, or None when the path names none.
    """
    level, found = commands, None
    for name in path:
        found = next((command for command in level if command.name == name), None)
        if found is None:
            return None
        level = found.subcommand_entries()
    return found


def resolve(
    words: Sequence[str],
    commands: list[CommandEntry],
    within: tuple[str, ...] = (),
) -> list[Marked] | None:
    """The surfaces a surface written in words names.

    Leading words descend through commands and subcommands while they
    match. Each word starting `-` after that must be one of the reached
    command's flags (`--flag=value` names `--flag`); any other word is an
    operand or a flag's value and is not judged. Words that start with a
    flag name flags of the command at `within`, which is how a deprecated
    flag's replacement such as `--output archive` names a flag beside it.

    Args:
        words: The surface, split on spaces.
        commands: The document's top-level entries.
        within: The command a leading flag belongs to.

    Returns:
        The command when no flag is named, else each named flag; None when
        the first word is no command, or a flag is not on the command.
    """
    rest = list(words)
    level: list[CommandEntry] = commands
    command: CommandEntry | None = None
    path: tuple[str, ...] = ()
    while rest and not rest[0].startswith(FLAG_PREFIX):
        match = next((entry for entry in level if entry.name == rest[0]), None)
        if match is None:
            break
        command, path, level = match, (*path, match.name), match.subcommand_entries()
        rest.pop(0)
    if command is None:
        if not (rest and rest[0].startswith(FLAG_PREFIX) and within):
            return None
        command, path = find_command(commands, within), within
        if command is None:
            return None
    named = [
        word.split(FLAG_VALUE_SEPARATOR, 1)[0]
        for word in rest
        if word.startswith(FLAG_PREFIX)
    ]
    if not named:
        return [Marked(path, command)]
    flags = {flag.name: flag for flag in command.flag_entries()}
    if any(name not in flags for name in named):
        return None
    return [Marked(path, command, flags[name]) for name in named]


def resolve_anywhere(
    words: Sequence[str], commands: list[CommandEntry]
) -> list[Marked]:
    """The surfaces words name, a bare flag on any command that has it.

    A changelog may name a deprecated flag without its command
    (`--export`); it then names that flag wherever it is declared.

    Args:
        words: The surface, split on spaces.
        commands: The document's top-level entries.

    Returns:
        Every surface the words name; empty when they name none.
    """
    direct = resolve(words, commands)
    if direct is not None or not (words and words[0].startswith(FLAG_PREFIX)):
        return direct or []
    found: list[Marked] = []
    for surface in every_surface(commands):
        if surface.flag is None:
            found.extend(resolve(words, commands, within=surface.path) or [])
    return found


def deprecated_surfaces(commands: list[CommandEntry]) -> list[Marked]:
    """The surfaces whose lifecycle block says deprecated.

    Args:
        commands: The document's top-level entries.

    Returns:
        Those surfaces, depth first.
    """
    found: list[Marked] = []
    for surface in every_surface(commands):
        block = surface.entry.block()
        if block is not None and block.deprecated:
            found.append(surface)
    return found
