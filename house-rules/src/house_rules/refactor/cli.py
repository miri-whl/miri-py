"""The `house-rules refactor` commands."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine, Iterator
from pathlib import Path
from typing import Final, TypeVar

import click

from house_rules.config import ConfigError, Settings, find_root, load_settings
from house_rules.constants import DIST_NAME, EXIT_ERROR, Command
from house_rules.jsonio import ToolError
from house_rules.refactor.actions import (
    Family,
    Move,
    find_family,
    find_uses,
    plan_move,
)
from house_rules.refactor.wire import Place

_Result = TypeVar("_Result")
_INDENT: Final[str] = "  "
_SOURCE_FILE: Final[click.Path] = click.Path(
    exists=True, dir_okay=False, resolve_path=True, path_type=Path
)
_NEW_FILE: Final[click.Path] = click.Path(resolve_path=True, path_type=Path)


class _Failure(click.ClickException):
    """An error the command can't get past, with house-rules' own exit code."""

    exit_code = EXIT_ERROR


@click.group(name=str(Command.REFACTOR))
def _refactor() -> None:
    """Ask Pyrefly who uses a name, or move a file and fix its imports."""


@_refactor.command("uses")
@click.argument("file", type=_SOURCE_FILE)
@click.argument("name")
def _uses(file: Path, name: str) -> None:
    """List every use of NAME, which FILE defines.

    NAME is a function, a class, or Class/method. A name inside a string, such as
    an entry in __all__, is not found.
    """
    settings = _settings_for(file)
    for place in _run(find_uses(settings.root, file, name)):
        click.echo(_shown(settings, place))


@_refactor.command("tree")
@click.argument("file", type=_SOURCE_FILE)
@click.argument("name")
def _tree(file: Path, name: str) -> None:
    """List the classes built on the class NAME, which FILE defines."""
    settings = _settings_for(file)
    for line in _tree_lines(settings, _run(find_family(settings.root, file, name))):
        click.echo(line)


@_refactor.command("move")
@click.argument("old", type=_SOURCE_FILE)
@click.argument("new", type=_NEW_FILE)
@click.option("--apply", "applied", is_flag=True, help="Make the change.")
def _move(old: Path, new: Path, applied: bool) -> None:
    """Move the file OLD to NEW and fix the imports that name it.

    Without --apply it only says what would change. It also lists the lines that
    name the module as text, such as a patch string, which it leaves to you.
    """
    settings = _settings_for(old)
    planned = _run(plan_move(settings, old, new))
    if applied:
        try:
            planned.apply()
        except OSError as error:
            raise _Failure(str(error)) from error
    for line in _move_lines(settings, planned, applied):
        click.echo(line)


def _settings_for(file: Path) -> Settings:
    """The settings of the repo a file is in.

    Args:
        file: The file.

    Returns:
        The settings.

    Raises:
        _Failure: They don't read.
    """
    try:
        return load_settings(find_root(file.parent))
    except ConfigError as error:
        raise _Failure(str(error)) from error


def _run(question: Coroutine[None, None, _Result]) -> _Result:
    """Wait for an answer.

    Args:
        question: The question.

    Returns:
        Its answer.

    Raises:
        _Failure: It can't be answered.
    """
    try:
        return asyncio.run(question)
    except ToolError as error:
        raise _Failure(str(error)) from error


def _shown(settings: Settings, place: Place) -> str:
    """A place as `file:line`, from the repo's root when inside it.

    Args:
        settings: The repo's settings.
        place: The place.

    Returns:
        The text to print.
    """
    return f"{_relative(settings, place.path)}:{place.line}"


def _relative(settings: Settings, path: Path) -> str:
    """A path from the repo's root when inside it.

    Args:
        settings: The repo's settings.
        path: The path.

    Returns:
        The text to print.
    """
    inside = path.is_relative_to(settings.root)
    return (path.relative_to(settings.root) if inside else path).as_posix()


def _tree_lines(settings: Settings, family: Family, depth: int = 0) -> Iterator[str]:
    """A family tree, indented by generation.

    Args:
        settings: The repo's settings.
        family: The tree.
        depth: How far down this class is.

    Yields:
        One line for each class.
    """
    item = family.item
    yield f"{_INDENT * depth}{item.name}  {_shown(settings, item.place)}"
    for child in family.children:
        yield from _tree_lines(settings, child, depth + 1)


def _move_lines(settings: Settings, planned: Move, applied: bool) -> Iterator[str]:
    """What a move changed, or would change, and what is left to check.

    Args:
        settings: The repo's settings.
        planned: The move.
        applied: Whether it was made.

    Yields:
        The lines to print.
    """
    old, new = (_relative(settings, path) for path in (planned.old, planned.new))
    yield f"{'Moved' if applied else 'Would move'} {old} to {new}"
    yield f"Files with imports {'fixed' if applied else 'to fix'}: {len(planned.fixes)}"
    for fix in planned.fixes:
        yield f"{_INDENT}{_relative(settings, fix.path)}"
    yield f"Lines that name it as text, to check by hand: {len(planned.mentions)}"
    for mention in planned.mentions:
        yield f"{_INDENT}{_shown(settings, mention.place)}: {mention.text.strip()}"
    if not applied:
        yield "Nothing changed. Add --apply to make the move."


def run(arguments: list[str]) -> int:
    """Run the command line.

    Args:
        arguments: What follows `house-rules refactor`.

    Returns:
        0 when it was answered, 2 when it could not be.
    """
    try:
        _refactor.main(arguments, prog_name=f"{DIST_NAME} {Command.REFACTOR}")
    except SystemExit as done:
        return done.code if isinstance(done.code, int) else EXIT_ERROR
    return 0
