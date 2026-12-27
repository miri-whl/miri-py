"""Every producer tool returns its command's `--json` (phase 0.12.0, M3).

Each case calls a tool on a server serving the contract's fixture folder,
runs the command it mirrors on the same project and wheel, and holds the
two documents equal after the JSON contract's own masking. A tool that
answered differently from its command would be a second implementation,
which is what the service layer exists to prevent.

`doctor` and `check-update` report this machine and the network, so they
are held to the same shape, as their recordings are. `analyze_code` runs
the project's build, so it is gated; its plan is compared instead.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

import pytest
from pydantic import BaseModel, ConfigDict, Field

from tests.integration.test_json_contract import (
    CASES,
    COMMAND_TIMEOUT_SECONDS,
    PROJECT_TOKEN,
    WHEEL_TOKEN,
    Mode,
    normalized,
    shape,
    write_project,
)
from tests.support.wheels import build_sample_wheel

pytest.importorskip("mcp")

from miri_py.app.mcp import TOOLS  # noqa: E402
from miri_py.app.mcp.resources import URI_LAST_SCORE  # noqa: E402
from tests.support.mcp_client import document, with_client  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.slow]

WHEELS: Final[str] = "wheels"


class ToolCase(BaseModel):
    """One tool call beside the recorded command it must answer as.

    Attributes:
        tool: The tool's name.
        case: The JSON contract case it mirrors.
        arguments: The tool's arguments, with the contract's tokens for the
            fixture project and wheel.
        argv: The command to compare with, when it has no recording.
    """

    model_config = ConfigDict(frozen=True)

    tool: str
    case: str
    arguments: dict[str, str | bool] = Field(default_factory=dict)
    #: The invocation, when the command's answer has no recording.
    argv: tuple[str, ...] = ()


TOOL_CASES: Final[tuple[ToolCase, ...]] = (
    ToolCase(tool="check", case="check", arguments={"path": PROJECT_TOKEN}),
    ToolCase(tool="validate", case="validate", arguments={"path": PROJECT_TOKEN}),
    ToolCase(tool="score", case="score", arguments={"wheel": WHEEL_TOKEN}),
    ToolCase(tool="changelog", case="changelog"),
    ToolCase(tool="version", case="version"),
    ToolCase(tool="conformance", case="conformance"),
    ToolCase(tool="doctor", case="doctor"),
    ToolCase(tool="check_update", case="check-update"),
    # A plan tool answers as its command's dry run, plus its token.
    ToolCase(tool="plan_init", case="init--dry-run", arguments={"path": PROJECT_TOKEN}),
    ToolCase(
        tool="plan_generate",
        case="generate--dry-run",
        arguments={"path": PROJECT_TOKEN},
    ),
    ToolCase(
        tool="plan_build", case="build--dry-run", arguments={"path": PROJECT_TOKEN}
    ),
    ToolCase(
        tool="plan_score_execute",
        case="score--execute--dry-run",
        arguments={"wheel": WHEEL_TOKEN},
        argv=("score", WHEEL_TOKEN, "--execute", "--dry-run"),
    ),
    ToolCase(
        tool="plan_analyze_code",
        case="analyze-code--dry-run",
        arguments={"path": PROJECT_TOKEN},
    ),
)

#: What a plan tool adds to its command's dry run.
CONFIRM_FIELDS: Final[tuple[str, ...]] = ("confirm", "confirm_expires_utc", "reads")

#: Tools with no case here, and why.
NOT_COMPARED: Final[dict[str, str]] = {
    **{
        tool: "writes or runs code; held to its plan in test_mcp_gated.py"
        for tool in ("init", "generate", "build", "score_execute", "analyze_code")
    },
    **{
        tool: "mirrors no command: follows a gated run; held in test_mcp_gated.py"
        for tool in ("run_status", "cancel_run")
    },
    "miri_describe": (
        "mirrors no command: describes the server itself; held in "
        "tests/unit/server/test_the_server_describes_itself.py"
    ),
}


class Fixture(BaseModel):
    """The folder a server serves, holding the contract project and wheel.

    Attributes:
        root: The folder, which the server serves.
        project: The project, relative to the root.
        wheel: The wheel, relative to the root.
        roots: The root spelled every way it may appear, for masking.
    """

    model_config = ConfigDict(frozen=True)

    root: Path
    project: str
    wheel: str
    roots: tuple[str, ...]

    def tool_arguments(self, arguments: dict[str, str | bool]) -> dict[str, Any]:
        """A case's tool arguments with the fixture paths put in.

        Args:
            arguments: The case's arguments, holding tokens.

        Returns:
            The arguments, relative to the served folder.
        """
        return {
            key: value.replace(PROJECT_TOKEN, self.project).replace(
                WHEEL_TOKEN, self.wheel
            )
            if isinstance(value, str)
            else value
            for key, value in arguments.items()
        }

    def command_arguments(self, argv: tuple[str, ...]) -> list[str]:
        """A recorded command's arguments with the fixture paths put in.

        Args:
            argv: The recorded arguments, holding tokens.

        Returns:
            The arguments, as absolute paths.
        """
        return [
            part.replace(PROJECT_TOKEN, str(self.root / self.project)).replace(
                WHEEL_TOKEN, str(self.root / self.wheel)
            )
            for part in argv
        ]


@pytest.fixture(scope="module")
def fixture(tmp_path_factory: pytest.TempPathFactory) -> Fixture:
    """The contract's project and wheel under one served folder.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Returns:
        The fixture.
    """
    root = tmp_path_factory.mktemp("mcp-contract")
    project = write_project(root)
    wheels = root / WHEELS
    wheels.mkdir()
    wheel = build_sample_wheel(wheels)
    return Fixture(
        root=root,
        project=str(project.relative_to(root)),
        wheel=str(wheel.relative_to(root)),
        roots=tuple(sorted({str(root.resolve()), str(root)}, key=len, reverse=True)),
    )


def _command_answer(fixture: Fixture, argv: tuple[str, ...]) -> dict[str, Any]:
    """What a command prints with `--json` on the fixture.

    Args:
        fixture: The served folder.
        argv: The recorded arguments.

    Returns:
        The parsed document.
    """
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "miri_py.app.cli",
            "--json",
            *fixture.command_arguments(argv),
        ],
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
        cwd=fixture.root,
    )
    answer: dict[str, Any] = json.loads(completed.stdout)
    return answer


@pytest.mark.parametrize("tool_case", TOOL_CASES, ids=[c.tool for c in TOOL_CASES])
def test_the_tool_answers_as_its_command(
    tool_case: ToolCase, fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tool's document equals its command's, masked as the recordings are.

    Args:
        tool_case: The tool and the command it mirrors.
        fixture: The served folder.
        monkeypatch: Moves into the served folder, as `miri serve` does.
    """
    recorded = next((case for case in CASES if case.name == tool_case.case), None)
    argv = tool_case.argv or (recorded.argv if recorded else ())
    mode = recorded.mode if recorded else Mode.EXACT
    monkeypatch.chdir(fixture.root)

    answer = document(
        fixture.root, tool_case.tool, fixture.tool_arguments(tool_case.arguments)
    )
    tool = {key: value for key, value in answer.items() if key not in CONFIRM_FIELDS}
    command = _command_answer(fixture, argv)

    if mode is Mode.SHAPE:
        assert shape(tool) == shape(command)
        return
    assert normalized(tool, fixture.roots) == normalized(command, fixture.roots)


def test_every_tool_has_a_case() -> None:
    """A tool added to the table cannot slip past this contract."""
    covered = {case.tool for case in TOOL_CASES} | set(NOT_COMPARED)
    assert {spec.name for spec in TOOLS} == covered


def test_the_score_report_is_read_back_without_a_path(fixture: Fixture) -> None:
    """After score, the last-report resource serves the same document (M7).

    Args:
        fixture: The served folder.
    """

    async def act(client: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        returned = await client.call_tool("score", {"wheel": fixture.wheel})
        kept = await client.read_resource(URI_LAST_SCORE)
        return returned.structured_content, json.loads(kept.contents[0].text)

    returned, kept = with_client(fixture.root, act)
    assert returned["schema_version"] == kept["schema_version"]
    assert kept == returned
