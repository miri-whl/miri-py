"""What `miri <command> --help` prints is written for the person who typed it."""

from __future__ import annotations

import inspect

import click
import pytest

from miri_py.app.cli import miri

DOCSTRING_SECTIONS = ("Args:", "Returns:", "Raises:")


@pytest.mark.unit
@pytest.mark.parametrize("name", sorted(miri.commands))
def test_help_leaves_the_docstring_sections_out(name: str) -> None:
    """A command's help stops before the sections written for its maintainers.

    Args:
        name: The command.
    """
    command = miri.commands[name]
    text = command.get_help(click.Context(command, info_name=name))
    assert not [section for section in DOCSTRING_SECTIONS if section in text]


@pytest.mark.unit
@pytest.mark.parametrize("name", sorted(miri.commands))
def test_help_keeps_examples_and_lists_on_their_own_lines(name: str) -> None:
    """An example can be copied, because Click did not join it to the next one.

    Click refills a paragraph unless a line holding only a backspace comes before it.
    The indentation is taken off first, which Python does itself only from 3.13 on.

    Args:
        name: The command.
    """
    command = miri.commands[name]
    printed = command.get_help(click.Context(command, info_name=name)).splitlines()
    shown = {line.strip() for line in printed}
    written = [
        line.strip()
        for line in inspect.cleandoc(command.help or "").partition("\f")[0].splitlines()
        if line.startswith((" ", "- "))
    ]
    assert not [line for line in written if line not in shown]
