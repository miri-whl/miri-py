"""Every producer tool publishes an output schema, and its answers meet it (C2, D12).

`tools/list` used to carry no `outputSchema`: the server dropped it on
purpose, so an agent learned an answer's shape only by calling. Each tool
now publishes the schema of its success document, made from the payload
model its answer returns (`app/mcp/outputs.py`). This walks every tool to
a successful answer on one served folder, the gated ones through their
plan and token, and checks each structured result against the schema the
listing published, with jsonschema rather than the model it came from.

The SDK's client checks the same thing on every call, and raises when a
result misses its schema, so every other MCP test checks it too; this
test says so where it can be read, and covers each tool by name.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Final

import pytest
from jsonschema.validators import validator_for
from pydantic import BaseModel, ConfigDict

from miri_framework.json_types import JsonObject, JsonValue
from miri_py.core.mcp import background
from miri_py.core.mcp.background import RunBoard
from miri_py.features.build import service as build_service
from tests.integration.test_json_contract import write_project
from tests.support.wheels import build_sample_wheel

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from miri_py.app.mcp import TOOLS  # noqa: E402
from tests.support.mcp_client import with_client  # noqa: E402

pytestmark = [pytest.mark.integration, pytest.mark.slow]

PROJECT: Final[str] = "proj"
WHEELS: Final[str] = "wheels"
#: How long a background run may take before the test calls it stuck.
RUN_SECONDS: Final[float] = 60.0
#: Generation needs an example to draw usage patterns from.
EXAMPLE: Final[str] = '''"""Say hi once."""

from mypkg import hi

print(hi())
'''
#: Where the build command names its output folder.
OUTDIR_FLAG: Final[str] = "--outdir"
#: The fields a run's answer and a plan's answer are read through.
FIELD_RUN: Final[str] = "run"
FIELD_CONFIRM: Final[str] = "confirm"


class Answer(BaseModel):
    """One tool's answer, as the client received it.

    Attributes:
        structured: The structured content.
        is_error: Whether the result is an error.
    """

    model_config = ConfigDict(frozen=True)

    structured: JsonObject | None
    is_error: bool


class Walk(BaseModel):
    """What the walk through every tool saw.

    Attributes:
        schemas: Each tool's published output schema, by name.
        answers: Each tool's answer, by name: the last one where a tool
            is called twice.
    """

    model_config = ConfigDict(frozen=True)

    schemas: dict[str, JsonObject | None]
    answers: dict[str, Answer]


def read_only_calls(wheel: str) -> dict[str, JsonObject]:
    """The arguments each tool that only reads is called with on the served folder.

    Args:
        wheel: The wheel, relative to the served folder.

    Returns:
        Each read-only tool's arguments, by name.
    """
    return {
        "score": {"wheel": wheel},
        "check": {"path": PROJECT},
        "validate": {"path": PROJECT},
        "miri_describe": {},
        "doctor": {},
        "conformance": {},
        "version": {},
        "changelog": {},
        "check_update": {},
        "plan_init": {"path": PROJECT},
        "plan_generate": {"path": PROJECT},
        "plan_build": {"path": PROJECT},
        "plan_score_execute": {"wheel": wheel},
        "plan_analyze_code": {"path": PROJECT},
        "run_status": {},
    }


def served_folder(root: Path) -> str:
    """Write the contract project, an example and a wheel under one folder.

    Args:
        root: An empty folder, which the server serves.

    Returns:
        The wheel, relative to the folder.
    """
    project = write_project(root)
    examples = project / "src" / "mypkg" / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(EXAMPLE)
    wheels = root / WHEELS
    wheels.mkdir()
    return str(build_sample_wheel(wheels).relative_to(root))


def _build_backend(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
    """Stand in for `python -m build`: write a wheel where the command says.

    The real backend needs an isolated environment and the network; what
    is under test here is the answer around it.

    Args:
        command: The build command, holding `--outdir DIR`.

    Returns:
        A successful process.
    """
    build_sample_wheel(Path(command[command.index(OUTDIR_FLAG) + 1]))
    return subprocess.CompletedProcess(command, 0, "", "")


async def _answer(client: Client, tool: str, arguments: JsonObject) -> Answer:
    """Call one tool.

    Args:
        client: The connected client.
        tool: The tool.
        arguments: Its arguments.

    Returns:
        Its answer.
    """
    result = await client.call_tool(tool, arguments)
    return Answer(structured=result.structured_content, is_error=result.is_error)


def _field(answer: Answer, name: str) -> str:
    """One string field of a successful answer.

    Args:
        answer: The answer.
        name: The field.

    Returns:
        Its value.
    """
    assert answer.structured is not None and not answer.is_error, answer
    value = answer.structured[name]
    assert isinstance(value, str), answer
    return value


async def _gated(
    client: Client, plan: str, tool: str, arguments: JsonObject
) -> tuple[Answer, Answer]:
    """Plan a gated run, then make it with the plan's token.

    Args:
        client: The connected client.
        plan: The plan tool.
        tool: The gated tool.
        arguments: The arguments both take.

    Returns:
        The plan's answer and the run's.
    """
    planned = await _answer(client, plan, arguments)
    token: JsonValue = _field(planned, FIELD_CONFIRM)
    ran = await _answer(client, tool, {**arguments, FIELD_CONFIRM: token})
    return planned, ran


async def _walk(client: Client, wheel: str) -> Walk:
    """Call every tool to a successful answer, in an order the runs allow.

    Args:
        client: The connected client.
        wheel: The wheel, relative to the served folder.

    Returns:
        The schemas listed and the answers given.
    """
    listing = await client.list_tools()
    schemas = {tool.name: tool.output_schema for tool in listing.tools}
    answers = {
        tool: await _answer(client, tool, arguments)
        for tool, arguments in read_only_calls(wheel).items()
    }
    _, answers["init"] = await _gated(client, "plan_init", "init", {"path": PROJECT})
    _, answers["generate"] = await _gated(
        client, "plan_generate", "generate", {"path": PROJECT}
    )
    _, answers["build"] = await _gated(client, "plan_build", "build", {"path": PROJECT})
    build_run: JsonValue = _field(answers["build"], FIELD_RUN)
    await _answer(client, "run_status", {"run": build_run, "wait_seconds": RUN_SECONDS})
    _, answers["score_execute"] = await _gated(
        client, "plan_score_execute", "score_execute", {"wheel": wheel}
    )
    score_run: JsonValue = _field(answers["score_execute"], FIELD_RUN)
    answers["run_status"] = await _answer(
        client, "run_status", {"run": score_run, "wait_seconds": RUN_SECONDS}
    )
    ruff_only: JsonObject = {"path": PROJECT, "tools": ["ruff"], "include_miri": False}
    _, answers["analyze_code"] = await _gated(
        client, "plan_analyze_code", "analyze_code", ruff_only
    )
    answers["cancel_run"] = await _answer(client, "cancel_run", {"run": build_run})
    return Walk(schemas=schemas, answers=answers)


@pytest.fixture(scope="module")
def walk(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Walk]:
    """Every tool, called once to a successful answer, on one served folder.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Yields:
        What the walk saw.
    """
    root = tmp_path_factory.mktemp("every-tool")
    wheel = served_folder(root)
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        patch.setattr(background, "BOARD", RunBoard())
        patch.setattr(build_service, "subprocess", SimpleNamespace(run=_build_backend))
        yield with_client(root, lambda client: _walk(client, wheel))


def test_every_tool_is_answered(walk: Walk) -> None:
    """A tool added to the table cannot slip past this check.

    Args:
        walk: What the walk saw.
    """
    assert set(walk.answers) == {spec.name for spec in TOOLS}
    assert set(walk.schemas) == {spec.name for spec in TOOLS}


@pytest.mark.parametrize("tool", [spec.name for spec in TOOLS])
def test_the_answer_meets_the_published_schema(walk: Walk, tool: str) -> None:
    """The structured result validates against the tool's `outputSchema`.

    Args:
        walk: What the walk saw.
        tool: The tool.
    """
    schema = walk.schemas[tool]
    answer = walk.answers[tool]
    assert schema is not None, f"{tool} publishes no outputSchema"
    validator_for(schema).check_schema(schema)
    assert not answer.is_error, answer.structured
    assert answer.structured is not None
    errors = [
        error.message
        for error in validator_for(schema)(schema).iter_errors(answer.structured)
    ]
    assert errors == []
