"""The tool table says what each tool does, in the terms `--describe` uses.

A tool's read-only and destructive hints are what a client shows a person
before it lets an agent call the tool unasked, so they must agree with the
safety annotations the CLI publishes for the command the tool mirrors.
"""

from __future__ import annotations

import inspect
import json
from typing import Any, Final

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri
from miri_py.server import TOOLS, Access, ToolSpec
from miri_py.server.tools import ToolEffects

WORKSPACE_PARAMETER: Final[str] = "workspace"


@pytest.fixture(scope="module")
def described() -> dict[str, dict[str, Any]]:
    """Each command's row in `miri --describe`, by name.

    Returns:
        The rows.
    """
    result = CliRunner().invoke(miri, ["--describe"])
    assert result.exit_code == 0, result.output
    return {row["name"]: row for row in json.loads(result.stdout)["commands"]}


def _risky(row: dict[str, Any]) -> bool:
    """Whether a command, or any of its flags, writes or runs code.

    Args:
        row: The command's `--describe` row.

    Returns:
        True when something in it is mutating or destructive.
    """
    flags = row.get("flags", [])
    return bool(
        row.get("mutating")
        or row.get("destructive")
        or any(flag.get("mutating") or flag.get("destructive") for flag in flags)
    )


@pytest.mark.unit
class TestTheTable:
    """Each row is well-formed."""

    def test_names_are_unique(self) -> None:
        """Two rows with one name would register one tool over the other."""
        names = [spec.name for spec in TOOLS]
        assert len(names) == len(set(names))

    @pytest.mark.parametrize("spec", TOOLS, ids=[spec.name for spec in TOOLS])
    def test_every_body_takes_the_workspace_first(self, spec: ToolSpec) -> None:
        """The server binds the workspace; the agent never passes it."""
        first = next(iter(inspect.signature(spec.answer).parameters))
        assert first == WORKSPACE_PARAMETER

    @pytest.mark.parametrize("spec", TOOLS, ids=[spec.name for spec in TOOLS])
    def test_every_body_has_a_description(self, spec: ToolSpec) -> None:
        """An agent chooses a tool by its description."""
        assert inspect.getdoc(spec.answer)

    def test_a_row_mirroring_nothing_must_say_what_it_does(self) -> None:
        """No command means no `--describe` row to take hints from."""
        with pytest.raises(ValueError, match="must declare"):
            ToolSpec(name="orphan", title="Orphan", answer=lambda workspace: {})

    def test_the_free_tools_are_all_read_only(self) -> None:
        """Nothing this stage serves writes into the project or runs it."""
        assert all(spec.effects() == ToolEffects() for spec in TOOLS)


@pytest.mark.unit
class TestAgainstDescribe:
    """The hints agree with the CLI's published safety annotations."""

    @pytest.mark.parametrize("spec", TOOLS, ids=[spec.name for spec in TOOLS])
    def test_each_mirrored_command_exists(
        self, spec: ToolSpec, described: dict[str, dict[str, Any]]
    ) -> None:
        """A row naming a command the CLI no longer has is stale."""
        assert set(spec.commands) <= set(described)

    @pytest.mark.parametrize(
        "spec",
        [spec for spec in TOOLS if spec.access is Access.AS_COMMAND],
        ids=lambda spec: spec.name,
    )
    def test_a_tool_as_its_command_has_the_command_s_hints(
        self, spec: ToolSpec, described: dict[str, dict[str, Any]]
    ) -> None:
        """Its command is safe whole, flags included, so the tool is too."""
        for command in spec.commands:
            assert not _risky(described[command]), (
                f"{command} writes or runs code through a flag; {spec.name} "
                "must serve only its reading form and declare Access.READS"
            )

    @pytest.mark.parametrize(
        "spec",
        [spec for spec in TOOLS if spec.access is Access.READS],
        ids=lambda spec: spec.name,
    )
    def test_reads_is_declared_only_where_the_command_could_write(
        self, spec: ToolSpec, described: dict[str, dict[str, Any]]
    ) -> None:
        """READS narrows a risky command; on a safe one it would hide a change."""
        assert any(_risky(described[command]) for command in spec.commands)
