"""The command reference, drawn from the commands themselves.

What a command does and what it may change come from `miri --describe`; what a
flag takes and its default come from Click. `website/commands.yaml` holds only
the groups and the page's words, and the build fails when a command is in no
group, so a new one can't be left off the site.
"""

from __future__ import annotations

import inspect
import re
import textwrap
from collections import Counter
from dataclasses import dataclass
from typing import Final

import click
from markupsafe import Markup
from pydantic import BaseModel, ConfigDict

from miri_py.app.cli import miri
from miri_py.features.meta.cli.describe import build_describe_document

from .config import DrawnPage, SiteError, Strict
from .markdown import inline
from .records import Heading, Page

PROGRAM: Final[str] = "miri"
#: Click's mark for a block of help whose lines stay as written.
AS_WRITTEN: Final[str] = "\b"
#: Click's mark for where the help ends and the maintainers' docstring goes on.
HELP_END: Final[str] = "\f"
#: The emoji a command's help opens with, which the site leaves out.
LEADING_SYMBOL: Final[re.Pattern[str]] = re.compile(r"^[^\w`]+")
#: What each kind of value is called on the page.
VALUE_NAMES: Final[dict[str, str]] = {
    "text": "text",
    "integer": "a number",
    "integer range": "a number",
    "float": "a number",
    "float range": "a number",
    "path": "a path",
    "directory": "a folder",
    "file": "a file",
}
SWITCH: Final[str] = "a switch"
REPEATABLE: Final[str] = ", repeatable"
EVERY_COMMAND: Final[str] = "every-command"
FOR_EVERY: Final[str] = "for-every-command"

ERROR_NO_GROUP: Final[str] = "  - commands.yaml: {name} is in no group"
ERROR_NO_COMMAND: Final[str] = "  - commands.yaml: miri has no command {name}"
ERROR_TWO_GROUPS: Final[str] = "  - commands.yaml: {name} is in two groups"


class CommandGroupWords(Strict):
    """One group of commands.

    Attributes:
        key: Its page's name: `commands-<key>.html`.
        title: Its name.
        text: What its commands do.
        commands: Which they are, in order.
    """

    key: str
    title: str
    text: str
    commands: tuple[str, ...]


class CommandWords(Strict):
    """`website/commands.yaml`.

    Attributes:
        title: The reference's title.
        lede: The line under it, as inline Markdown.
        common: What the flags every command takes are for, as inline Markdown.
        groups: The groups, in order.
    """

    title: str
    lede: str
    common: str
    groups: tuple[CommandGroupWords, ...]

    def problems(self, commands: frozenset[str]) -> list[str]:
        """What is wrong with the groups.

        Args:
            commands: The commands miri has.

        Returns:
            One message per command left out, listed twice or unknown.
        """
        counts = Counter(name for group in self.groups for name in group.commands)
        listed = frozenset(counts)
        return [
            *(ERROR_NO_GROUP.format(name=name) for name in sorted(commands - listed)),
            *(ERROR_NO_COMMAND.format(name=name) for name in sorted(listed - commands)),
            *(
                ERROR_TWO_GROUPS.format(name=name)
                for name, count in counts.items()
                if count > 1
            ),
        ]


class DescribedFlag(BaseModel):
    """What the site reads of a flag in `miri --describe`.

    Attributes:
        name: The flag.
        destructive: Whether it makes the command run project code or replace files.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    destructive: bool


class DescribedCommand(BaseModel):
    """What the site reads of a command in `miri --describe`.

    Attributes:
        name: The command.
        description: Its first line of help.
        flags: Its flags.
        mutating: Whether it writes.
        destructive: Whether it runs project code or replaces files.
        open_world: Whether it can reach the network.
        error_codes: The codes a failure can carry.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    description: str
    flags: tuple[DescribedFlag, ...]
    mutating: bool
    destructive: bool
    open_world: bool
    error_codes: tuple[str, ...]

    @property
    def grave_flags(self) -> tuple[str, ...]:
        """The flags that make it run project code or replace files."""
        return tuple(flag.name for flag in self.flags if flag.destructive)


class DescribeDocument(BaseModel):
    """What the site reads of `miri --describe`.

    Attributes:
        commands: Every command.
    """

    model_config = ConfigDict(frozen=True)

    commands: tuple[DescribedCommand, ...]


@dataclass(frozen=True, slots=True)
class FlagView:
    """One flag as a table shows it.

    Attributes:
        names: The ways to type it.
        takes: The kind of value it takes.
        default: Its default, or empty.
        text: What it does.
    """

    names: tuple[str, ...]
    takes: str
    default: str
    text: str


@dataclass(frozen=True, slots=True)
class HelpBlock:
    """One block of a command's help.

    Attributes:
        text: Its words.
        label: What its lines are, such as `Examples`. Empty for a paragraph.
    """

    text: str
    label: str = ""

    @classmethod
    def parse(cls, block: str) -> HelpBlock:
        """Read one block of help.

        A block marked for its lines to stay, whose first line is a heading, keeps them
        under that heading. Any other block is a paragraph.

        Args:
            block: Its text in the docstring.

        Returns:
            The block.
        """
        marked = block.strip("\n")
        text = marked.removeprefix(AS_WRITTEN).strip("\n")
        heading, _, rest = text.partition("\n")
        if text == marked or not heading.endswith(":"):
            return cls(" ".join(text.split()))
        return cls(textwrap.dedent(rest), heading.rstrip(":"))


@dataclass(frozen=True, slots=True)
class CommandView:
    """One command as the pages show it.

    Attributes:
        described: Its entry in `miri --describe`.
        group: Its group's title.
        href: Its entry on its group's page.
        usage: How it is typed.
        help: Its help after the first line.
        flags: Its flags.
    """

    described: DescribedCommand
    group: str
    href: str
    usage: str
    help: tuple[HelpBlock, ...]
    flags: tuple[FlagView, ...]

    @property
    def name(self) -> str:
        """The command."""
        return self.described.name

    @property
    def summary(self) -> str:
        """What it does, in a line."""
        return LEADING_SYMBOL.sub("", self.described.description)


@dataclass(frozen=True, slots=True)
class CommandGroupPage:
    """The page of one group of commands.

    Attributes:
        page: Its title, lede and headings.
        commands: Its commands.
    """

    page: Page
    commands: tuple[CommandView, ...]


@dataclass(frozen=True, slots=True)
class CommandReference:
    """The command reference.

    Attributes:
        page: The overview's title, lede and headings.
        common_text: What the flags every command takes are for.
        common: Those flags.
        groups: A page per group.
    """

    page: Page
    common_text: Markup
    common: tuple[FlagView, ...]
    groups: tuple[CommandGroupPage, ...]


def _takes(option: click.Option) -> str:
    """The kind of value a flag takes.

    Args:
        option: The flag.

    Returns:
        Its choices, or the kind in a reader's words.
    """
    if option.is_flag:
        return SWITCH
    match option.type:
        case click.Choice(choices=choices):
            named = " · ".join(str(choice) for choice in choices)
        case kind:
            named = VALUE_NAMES.get(kind.name, kind.name)
    return named + REPEATABLE if option.multiple else named


def _default(option: click.Option) -> str:
    """A flag's default, when it has one worth showing.

    Args:
        option: The flag.

    Returns:
        The default as typed, or empty.
    """
    hidden = option.is_flag or option.multiple or not option.show_default
    return "" if hidden else str(option.default)


def _flag(option: click.Option) -> FlagView:
    """One flag's row.

    Args:
        option: The flag.

    Returns:
        The row.
    """
    return FlagView(
        names=(*option.opts, *option.secondary_opts),
        takes=_takes(option),
        default=_default(option),
        text=option.help or "",
    )


def _options(command: click.Command) -> tuple[click.Option, ...]:
    """A command's flags, without the hidden ones.

    Args:
        command: The command.

    Returns:
        The flags, in the order `--help` lists them.
    """
    options = [p for p in command.params if isinstance(p, click.Option)]
    return tuple(option for option in options if not option.hidden)


def _help(command: click.Command) -> tuple[HelpBlock, ...]:
    """A command's help after its first line, block by block.

    Args:
        command: The command.

    Returns:
        Its paragraphs, and its examples with their lines kept.
    """
    text, _, _ = (command.help or "").partition(HELP_END)
    blocks = inspect.cleandoc(text).split("\n\n")[1:]
    return tuple(HelpBlock.parse(block) for block in blocks)


def _command(described: DescribedCommand, group: CommandGroupWords) -> CommandView:
    """One command's entry.

    Args:
        described: Its entry in `miri --describe`.
        group: The group it is in.

    Returns:
        The entry.
    """
    command = miri.commands[described.name]
    context = click.Context(command, info_name=described.name)
    pieces = command.collect_usage_pieces(context)
    return CommandView(
        described=described,
        group=group.title,
        href=f"{_group_out(group)}#{described.name}",
        usage=" ".join([PROGRAM, described.name, *pieces]),
        help=_help(command),
        flags=tuple(_flag(option) for option in _options(command)),
    )


def _group_out(group: CommandGroupWords) -> str:
    """Where a group's page is written.

    Args:
        group: The group.

    Returns:
        The page, beside the overview.
    """
    return f"{DrawnPage.COMMANDS.value}-{group.key}.html"


def command_reference(words: CommandWords) -> CommandReference:
    """The whole command reference.

    Args:
        words: `website/commands.yaml`.

    Returns:
        The overview and a page per group.

    Raises:
        SiteError: When the groups and miri's commands don't match.
    """
    document = DescribeDocument.model_validate(build_describe_document(miri))
    described = {command.name: command for command in document.commands}
    if problems := words.problems(frozenset(described)):
        raise SiteError("\n".join(problems))
    groups = tuple(
        CommandGroupPage(
            page=Page(
                out=_group_out(group),
                title=group.title,
                lede=inline(group.text),
                toc=tuple(Heading(2, name, name) for name in group.commands),
            ),
            commands=tuple(_command(described[name], group) for name in group.commands),
        )
        for group in words.groups
    )
    return CommandReference(
        page=Page(
            out=DrawnPage.COMMANDS.out,
            title=words.title,
            lede=inline(words.lede),
            toc=(
                Heading(2, EVERY_COMMAND, "Every command"),
                Heading(2, FOR_EVERY, "Flags for every command"),
            ),
        ),
        common_text=inline(words.common),
        common=tuple(_flag(option) for option in _options(miri)),
        groups=groups,
    )
