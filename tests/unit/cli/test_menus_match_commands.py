"""A help menu that names a command the CLI does not have is a lie.

`miri lint` was removed in 0.7.0. It survived in three menus — the
`--help` Quick Start, the `--help` Categories line, and the bare `miri`
table — for four releases, because nothing related what those menus say
to what the group actually registers. A docs review found it, not the
test suite.

Two tests, in both directions. Everything a menu offers must be a
command, so no reader is sent to one that exits 2; and everything
registered must appear somewhere, so a new command is not invisible.

Neither test names a command. They read the registered set and the
rendered output, so adding or removing one needs no edit here.
"""

from __future__ import annotations

import re
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

#: Words that appear in menu prose and are not commands. Kept small on
#: purpose: a long list here would start hiding real mistakes.
_PROSE: Final[frozenset[str]] = frozenset(
    {
        "miri",
        "pkg",
        "src",
        "whl",
        "dist",
        "py3",
        "none",
        "any",
        "my",
        "package",
        "help",
        "command",
    }
)

#: `miri <word>` in a menu line — the shape a reader copies.
_INVOCATION: Final[re.Pattern[str]] = re.compile(r"\bmiri ([a-z][a-z-]{2,})\b")


def _registered() -> set[str]:
    """Every command the group actually has.

    Returns:
        Registered command names.
    """
    return set(miri.commands)


def _offered(output: str) -> set[str]:
    """Commands a rendered menu invites the reader to run.

    Args:
        output: Rendered CLI output.

    Returns:
        The names following `miri ` that are not obvious prose.
    """
    return {word for word in _INVOCATION.findall(output) if word not in _PROSE}


@pytest.mark.unit
class TestMenusOfferOnlyRealCommands:
    """Nothing a menu suggests may exit 2 as an unknown command."""

    @pytest.mark.parametrize("argv", [[], ["--help"]], ids=["bare", "help"])
    def test_every_command_a_menu_offers_is_registered(self, argv: list[str]) -> None:
        """The regression: `lint` outlived its command in three menus."""
        result = CliRunner().invoke(miri, argv)

        unknown = _offered(result.output) - _registered()

        assert not unknown, (
            f"`miri {argv}` offers commands that do not exist: {sorted(unknown)} — "
            "a reader copying one gets exit 2"
        )


@pytest.mark.unit
class TestEveryCommandIsDiscoverable:
    """A command nobody can find is a command nobody uses."""

    def test_the_help_output_mentions_every_registered_command(self) -> None:
        """`--help` lists commands itself, so this is Click's own table.

        It guards the Categories line beside it, which is hand-written
        and was missing `score` and `conformance` while still naming a
        command that had been removed.
        """
        result = CliRunner().invoke(miri, ["--help"])

        missing = {name for name in _registered() if name not in result.output}

        assert not missing, f"not shown by --help: {sorted(missing)}"

    def test_the_bare_menu_mentions_every_registered_command(self) -> None:
        """The bare table is entirely hand-written, so it drifts fastest.

        It omitted `consume`, `mcp` and `trigger` completely, and the
        reader of a bare `miri` has no other list to fall back on.
        """
        result = CliRunner().invoke(miri, [])

        missing = {name for name in _registered() if name not in result.output}

        assert not missing, f"not shown by bare `miri`: {sorted(missing)}"


@pytest.mark.unit
class TestSubcommandHelpIsCurrent:
    """A subcommand's own help drifts out of sight of the group's."""

    @pytest.mark.parametrize("name", sorted(miri.commands))
    def test_no_subcommand_help_offers_a_removed_command(self, name: str) -> None:
        """`validate --help` sent readers to `miri lint` for years.

        The group's menus were checked; the subcommands' were not, so a
        reference that moved into a command docstring was invisible.
        `lint` went in 0.7.0 and the text outlived it through four
        releases, which is how long nobody reads help they did not
        change.
        """
        result = CliRunner().invoke(miri, [name, "--help"])

        unknown = _offered(result.output) - _registered()

        assert not unknown, (
            f"`miri {name} --help` points at commands that do not exist: "
            f"{sorted(unknown)} — a reader following one gets exit 2"
        )
