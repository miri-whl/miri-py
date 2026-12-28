"""The `house-rules serena` commands."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import click

from house_rules.config import ConfigError, Settings, find_root, load_settings
from house_rules.constants import DIST_NAME, EXIT_ERROR, TEXT_ENCODING, Command
from house_rules.jsonio import ToolError, encode
from house_rules.serena import checkout, shared
from house_rules.serena.guard import ToolCall, refusal

_SERENA_HOOKS: Final[str] = "serena-hooks"


class _Failure(click.ClickException):
    """An error the command can't get past, with house-rules' own exit code."""

    exit_code = EXIT_ERROR


@contextmanager
def _failing() -> Iterator[None]:
    """Report the errors the commands know as one line.

    Yields:
        Nothing.

    Raises:
        _Failure: A step can't go on.
    """
    try:
        yield
    except (ConfigError, ToolError) as error:
        raise _Failure(str(error)) from error


def _settings() -> Settings:
    """The settings of the repo the command runs in.

    Returns:
        The settings.
    """
    return load_settings(find_root(Path.cwd()))


@click.group(name=str(Command.SERENA))
def _serena() -> None:
    """Set Serena up the same way in every repo."""


@_serena.command("init")
@click.option("--update", is_flag=True, help="Replace the skill with the shipped one.")
def _init(update: bool) -> None:
    """Write the files a repo shares: Serena's settings, the hooks and the skill.

    Run it once per repo and commit the result.
    """
    with _failing():
        for one in shared.write_shared(_settings().root, update=update):
            click.echo(f"{one.path}: {one.outcome}")
    click.echo(f"Commit them. Then each person runs: {DIST_NAME} serena setup")


@_serena.command("setup")
def _setup() -> None:
    """Trust this checkout, check Serena, and turn the hooks on."""
    with _failing():
        checkout.setup(_settings(), click.echo)


@_serena.command("check")
def _check() -> None:
    """Check that Serena finds a known caller here; change nothing."""
    with _failing():
        checkout.check(_settings(), click.echo)


@_serena.command("guard", hidden=True)
def _guard() -> None:
    """The hook that blocks an edit of existing Python without Serena."""
    with _failing():
        answer = refusal(ToolCall.read(sys.stdin.read()))
    if answer is not None:
        click.echo(encode(answer))


@_serena.command("remind", hidden=True)
def _remind() -> None:
    """The hook that passes Python reads and searches on to Serena's reminder."""
    payload = sys.stdin.read()
    with _failing():
        call = ToolCall.read(payload)
    command = checkout.find_command(_SERENA_HOOKS)
    if not command or not call.is_on or not call.is_about_python():
        return
    subprocess.run(  # noqa: S603 - Serena's own hook, our arguments
        [command, "remind", "--client", "claude-code"],
        input=payload,
        encoding=TEXT_ENCODING,
        check=False,
    )


def run(arguments: list[str]) -> int:
    """Run the command line.

    Args:
        arguments: What follows `house-rules serena`.

    Returns:
        0 when it succeeded, 2 when it could not.
    """
    try:
        _serena.main(arguments, prog_name=f"{DIST_NAME} {Command.SERENA}")
    except SystemExit as done:
        return done.code if isinstance(done.code, int) else EXIT_ERROR
    return 0
