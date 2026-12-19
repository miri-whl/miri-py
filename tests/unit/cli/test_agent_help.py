"""Each line of the "For an agent" help section parses as the CLI reads it (K3).

The section is where an agent learns which forms of miri it can act on,
so a line that names an option a command lost, or leaves out an argument
it needs, sends the agent straight to exit 2. Each line is run through
Click's own parser, the group's and then the command's, with a real
value in place of each placeholder: an unknown command or option, a
missing argument and a value of the wrong type all fail here.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Final

import click
import pytest
from click.testing import CliRunner

from miri_py.app.agent_help import AGENT_LINES, MAX_LINE, TITLE, AgentLine
from miri_py.app.cli import miri

#: An upper-case word in a line: the reader's own value goes there.
PLACEHOLDER: Final[re.Pattern[str]] = re.compile(r"^[A-Z][A-Z_]+$")
WHEEL_NAME: Final[str] = "pkg-1.0.0-py3-none-any.whl"


def _values(tmp_path: Path) -> dict[str, str]:
    """A real value for each placeholder the section uses.

    Args:
        tmp_path: Where a stand-in wheel is written, so the line would
            still parse if the argument came to require an existing file.

    Returns:
        The value for each placeholder.
    """
    wheel = tmp_path / WHEEL_NAME
    wheel.write_bytes(b"")
    return {"WHEEL": str(wheel), "VERSION": "0.11.0", "PACKAGE": "miri_py"}


def _parse(entry: AgentLine, values: dict[str, str]) -> click.Context:
    """Parse one line as `miri` would, without running it.

    Args:
        entry: The line.
        values: A value for each placeholder.

    Returns:
        The innermost context: the command's, or the group's for a line
        with no command.

    Raises:
        click.UsageError: When the line would exit 2.
    """
    program, *words = shlex.split(entry.command)
    assert program == "miri", entry.command
    words = [values[word] if PLACEHOLDER.match(word) else word for word in words]
    group = miri.make_context(program, words)
    remaining = [*group.protected_args, *group.args]
    if not remaining:
        return group
    name, command, rest = miri.resolve_command(group, remaining)
    assert command is not None, f"{entry.command}: no command {name!r}"
    return command.make_context(name, rest, parent=group)


@pytest.mark.unit
@pytest.mark.cli
class TestEveryLineParses:
    """What the section tells an agent to type is what the CLI accepts."""

    @pytest.mark.parametrize("entry", AGENT_LINES, ids=lambda entry: entry.command)
    def test_the_line_parses(self, entry: AgentLine, tmp_path: Path) -> None:
        """Command, options, arguments and their types, through Click."""
        _parse(entry, _values(tmp_path))

    def test_every_placeholder_has_a_value(self, tmp_path: Path) -> None:
        """A new placeholder needs a value here before it can be parsed."""
        named = {
            word
            for entry in AGENT_LINES
            for word in shlex.split(entry.command)
            if PLACEHOLDER.match(word)
        }
        assert named <= set(_values(tmp_path))

    @pytest.mark.parametrize(
        "command",
        [
            "miri serve --no-such-option",
            "miri no-such-command",
            "miri changelog --since",
        ],
    )
    def test_a_broken_line_is_caught(self, command: str, tmp_path: Path) -> None:
        """The parse is strict, so the check above means something."""
        with pytest.raises(click.UsageError):
            _parse(AgentLine(command, ""), _values(tmp_path))

    def test_a_value_of_the_wrong_type_is_caught(self, tmp_path: Path) -> None:
        """Types are checked too: a port is a number."""
        with pytest.raises(click.BadParameter):
            _parse(AgentLine("miri serve --http --port eighty", ""), _values(tmp_path))


@pytest.mark.unit
@pytest.mark.cli
class TestTheSectionIsShown:
    """Both menus carry it, and it fits a terminal."""

    @pytest.mark.parametrize("argv", [["--help"], []], ids=["help", "bare"])
    def test_every_line_is_in_the_menu(self, argv: list[str]) -> None:
        """`miri --help` ends with it; bare `miri` shows it too."""
        output = CliRunner().invoke(miri, argv).output
        assert TITLE in output
        for entry in AGENT_LINES:
            assert entry.command in output
            assert entry.says in output

    def test_no_line_wraps_at_80_columns(self) -> None:
        """A wrapped line splits a command a reader copies."""
        output = CliRunner().invoke(miri, ["--help"]).output
        section = output[output.index(TITLE) :]
        too_long = [line for line in section.splitlines() if len(line) > MAX_LINE]
        assert not too_long
