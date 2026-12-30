"""The commands and flags a `--describe` document declares, and their lifecycle.

The lifecycle rules (031, 032, 034 and 038) read the same things: every
command, subcommand and flag, the `lifecycle` block each may carry, and
whether a surface named in words (a changelog entry, a replacement, a
suggestion) is one the document declares. The entries are the shared
`--describe` models (`operators.described`), so a mark the subject spelled
wrong is a value the safety test refuses, not a reason to drop the entry.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from ..operators.described import DescribedCommand, DescribedFlag

FLAG_PREFIX: Final[str] = "-"
FLAG_VALUE_SEPARATOR: Final[str] = "="

#: The commands at one level of a `--describe` document.
Commands = Sequence[DescribedCommand]


@dataclass(frozen=True)
class Marked:
    """One surface: a command, or a flag on one.

    Attributes:
        path: The command's path from the top.
        command: The command's entry.
        flag: The flag's entry; None when the surface is the command.
    """

    path: tuple[str, ...]
    command: DescribedCommand
    flag: DescribedFlag | None = None

    @property
    def entry(self) -> DescribedFlag:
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

    @property
    def deprecated_since(self) -> str | None:
        """The release that began the surface's deprecation.

        Returns:
            The release as the lifecycle block writes it; None when there is
            no block or it names none.
        """
        block = self.entry.lifecycle
        return block.deprecated_since if block is not None else None

    def is_command(self) -> bool:
        """Whether the surface is a command, not a flag on one.

        Returns:
            True when it has no flag.
        """
        return self.flag is None

    def is_deprecated(self) -> bool:
        """Whether the surface's own lifecycle block says deprecated.

        Returns:
            True when it has a block with that status.
        """
        block = self.entry.lifecycle
        return block is not None and block.deprecated

    def runs_bare(self) -> bool:
        """Whether the run policy lets the surface run with no other arguments.

        Returns:
            True when the command is declared safe and the flag, if there is
            one, changes nothing about that.
        """
        return self.command.declared_safe() and (
            self.flag is None or self.flag.leaves_alone()
        )


def every_surface(
    commands: Commands, parents: tuple[str, ...] = ()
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
        for flag in command.flags:
            yield Marked(path, command, flag)
        yield from every_surface(command.subcommands, path)


def find_command(commands: Commands, path: tuple[str, ...]) -> DescribedCommand | None:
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
        level = found.subcommands
    return found


def resolve(
    words: Sequence[str],
    commands: Commands,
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
    level: Commands = commands
    command: DescribedCommand | None = None
    path: tuple[str, ...] = ()
    while rest and not rest[0].startswith(FLAG_PREFIX):
        match = next((entry for entry in level if entry.name == rest[0]), None)
        if match is None:
            break
        command, path, level = match, (*path, match.name), match.subcommands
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
    flags = {flag.name: flag for flag in command.flags}
    if any(name not in flags for name in named):
        return None
    return [Marked(path, command, flags[name]) for name in named]


def resolve_anywhere(words: Sequence[str], commands: Commands) -> list[Marked]:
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
        if surface.is_command():
            found.extend(resolve(words, commands, within=surface.path) or [])
    return found


def deprecated_surfaces(commands: Commands) -> list[Marked]:
    """The surfaces whose lifecycle block says deprecated.

    Args:
        commands: The document's top-level entries.

    Returns:
        Those surfaces, depth first.
    """
    return [surface for surface in every_surface(commands) if surface.is_deprecated()]
