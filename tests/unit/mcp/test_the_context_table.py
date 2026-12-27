"""The context server's tools form a table like the producer's (C3, D11).

`miri mcp` used to advertise each tool with a name, a description and an
input schema, and nothing else: no hints, so a client had to ask before
every call, and no output schema, so an agent could not know an answer's
shape before it came. Each row now carries all four hints and the
envelopes its answer can be, and `tools/list` publishes both. Where a
command answers the same question (`miri consume --list` for
`miri_list_packages`), the tool and the command agree on the answer and
on what the call does.
"""

from __future__ import annotations

import json
from typing import Final

import pytest
from click.testing import CliRunner
from jsonschema.validators import validator_for
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.describe import DescribeCommand, DescribeDocument
from miri_framework.json_types import JsonObject, JsonValue
from miri_framework.mcp.server import InvocationLog, MiriContextServer
from miri_framework.mcp.tools import READS_INSTALLED, TOOLS, ToolDefinition
from miri_py.app.cli import miri
from miri_py.features.consume.engine.provider import MetadataProvider

pytestmark = pytest.mark.unit

#: The four hints MCP defines, by their wire names. MIRI-MCP check 1
#: counts an omitted hint as undeclared, so each must be there.
HINTS: Final[tuple[str, ...]] = (
    "readOnlyHint",
    "destructiveHint",
    "idempotentHint",
    "openWorldHint",
)


class Twin(BaseModel):
    """A tool and the command that answers the same question.

    Attributes:
        tool: The tool's name.
        arguments: What it is called with.
        argv: The command, after `miri`, without `--json`.
    """

    model_config = ConfigDict(frozen=True)

    tool: str
    arguments: JsonObject = Field(default_factory=dict)
    argv: tuple[str, ...]


#: Each tool a command answers for, called both ways. The rest have no
#: command: `miri consume` runs a whole task, not one operation.
TWINS: Final[tuple[Twin, ...]] = (
    Twin(tool="miri_list_packages", argv=("consume", "--list")),
    Twin(
        tool="miri_list_packages",
        arguments={"query": "greet"},
        argv=("consume", "--list", "--query", "greet"),
    ),
)


class ListedTool(BaseModel):
    """The slice of a `tools/list` entry this test reads.

    Attributes:
        name: The tool's name.
        annotations: Its hints, by wire name.
        outputSchema: Its output schema.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    annotations: dict[str, JsonValue] = Field(default_factory=dict)
    outputSchema: JsonObject | None = None  # noqa: N815 — MCP wire spelling


@pytest.fixture(scope="module")
def server() -> MiriContextServer:
    """A context server over this environment's installed packages.

    Returns:
        The request handler.
    """
    return MiriContextServer(MetadataProvider(), InvocationLog(None))


def _rpc(server: MiriContextServer, method: str, params: JsonObject) -> JsonObject:
    """One JSON-RPC round trip, returning its result.

    Args:
        server: The handler.
        method: The method.
        params: Its params.

    Returns:
        The response's result.
    """
    response = server.handle(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    )
    assert response is not None
    result = response["result"]
    assert isinstance(result, dict), response
    return result


@pytest.fixture(scope="module")
def listed(server: MiriContextServer) -> dict[str, ListedTool]:
    """What `tools/list` advertises, by tool name.

    Args:
        server: The handler.

    Returns:
        Each tool's entry.
    """
    tools = _rpc(server, "tools/list", {})["tools"]
    assert isinstance(tools, list)
    entries = [ListedTool.model_validate(tool) for tool in tools]
    return {entry.name: entry for entry in entries}


def _call(server: MiriContextServer, tool: str, arguments: JsonObject) -> JsonObject:
    """Call a tool and return its structured content, checked against its text.

    Args:
        server: The handler.
        tool: The tool.
        arguments: Its arguments.

    Returns:
        The envelope, as structured content.
    """
    result = _rpc(server, "tools/call", {"name": tool, "arguments": arguments})
    structured = result["structuredContent"]
    content = result["content"]
    assert isinstance(structured, dict) and isinstance(content, list)
    first = content[0]
    assert isinstance(first, dict)
    assert json.loads(str(first["text"])) == structured
    return structured


class TestTheListing:
    """`tools/list` shows every row's hints and output schema."""

    def test_every_row_is_listed(self, listed: dict[str, ListedTool]) -> None:
        """The table and the listing name the same tools.

        Args:
            listed: The listing.
        """
        assert set(listed) == {tool.name for tool in TOOLS}

    @pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool.name)
    def test_all_four_hints_are_set(
        self, tool: ToolDefinition, listed: dict[str, ListedTool]
    ) -> None:
        """An omitted hint is not declared, so all four are there, as booleans.

        Args:
            tool: The row.
            listed: The listing.
        """
        annotations = listed[tool.name].annotations
        assert set(annotations) == set(HINTS)
        assert all(isinstance(annotations[hint], bool) for hint in HINTS)

    @pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool.name)
    def test_every_tool_only_reads_the_installed_packages(
        self, tool: ToolDefinition, listed: dict[str, ListedTool]
    ) -> None:
        """No operation writes, runs code or leaves the machine.

        Args:
            tool: The row.
            listed: The listing.
        """
        assert tool.annotations == READS_INSTALLED
        assert listed[tool.name].annotations == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }

    @pytest.mark.parametrize("tool", TOOLS, ids=lambda tool: tool.name)
    def test_every_tool_has_an_object_output_schema(
        self, tool: ToolDefinition, listed: dict[str, ListedTool]
    ) -> None:
        """The protocol asks for an object at the root, and a valid schema.

        Args:
            tool: The row.
            listed: The listing.
        """
        schema = listed[tool.name].outputSchema
        assert schema is not None
        assert schema["type"] == "object"
        validator_for(schema).check_schema(schema)


#: A call per tool on the fixture wheels `make fixtures` installs, and the
#: two answers every tool can give besides its own: an error and absence.
CALLS: Final[tuple[tuple[str, JsonObject], ...]] = (
    ("miri_list_packages", {}),
    ("miri_list_packages", {"cursor": "anything"}),
    ("miri_document", {"package": "greet_miri", "name": "lifecycle.json"}),
    ("miri_document", {"package": "no_such_package_here", "name": "lifecycle.json"}),
    ("miri_lifecycle", {"package": "greet_miri"}),
    ("miri_migration_guide", {"package": "greet_miri"}),
    ("miri_resolve", {"package": "greet_miri", "symbol": "Greeter"}),
    ("miri_api_index", {"package": "greet_miri"}),
    ("miri_patterns", {"package": "greet_miri"}),
    ("miri_patterns", {"package": "greet_bare"}),
    ("miri_graph", {"package": "greet_miri", "symbol": "Greeter"}),
)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    CALLS,
    ids=[f"{tool}-{i}" for i, (tool, _) in enumerate(CALLS)],
)
def test_each_answer_meets_its_output_schema(
    server: MiriContextServer,
    listed: dict[str, ListedTool],
    tool: str,
    arguments: JsonObject,
) -> None:
    """A served answer, an absence and an error all fit the tool's schema.

    Args:
        server: The handler.
        listed: The listing.
        tool: The tool.
        arguments: Its arguments.
    """
    schema = listed[tool].outputSchema
    assert schema is not None
    answer = _call(server, tool, arguments)
    errors = [
        error.message for error in validator_for(schema)(schema).iter_errors(answer)
    ]
    assert errors == []


def test_every_tool_is_called(listed: dict[str, ListedTool]) -> None:
    """A tool added to the table cannot slip past the schema check.

    Args:
        listed: The listing.
    """
    assert {tool for tool, _ in CALLS} == set(listed)


def _describe_row(name: str) -> DescribeCommand:
    """A command's row in `miri --describe`.

    Args:
        name: The command.

    Returns:
        Its row.
    """
    result = CliRunner().invoke(miri, ["--describe"])
    assert result.exit_code == 0, result.output
    rows = DescribeDocument.model_validate_json(result.stdout).commands
    return next(row for row in rows if row.name == name)


class TestATwinAgrees:
    """Where a command answers the same question, the two agree."""

    @pytest.mark.parametrize("twin", TWINS, ids=lambda twin: " ".join(twin.argv))
    def test_the_tool_answers_as_the_command(
        self, server: MiriContextServer, twin: Twin
    ) -> None:
        """The same envelope, field for field.

        Args:
            server: The handler.
            twin: The tool and its command.
        """
        printed = CliRunner().invoke(miri, [*twin.argv, "--json"])
        assert printed.exit_code == 0, printed.output

        assert _call(server, twin.tool, twin.arguments) == json.loads(printed.stdout)

    @pytest.mark.parametrize("twin", TWINS[:1], ids=lambda twin: twin.argv[0])
    def test_the_hints_match_the_command_s_marks(
        self, twin: Twin, listed: dict[str, ListedTool]
    ) -> None:
        """A read-only tool's command neither writes, destroys nor reaches out.

        Args:
            twin: The tool and its command.
            listed: The listing.
        """
        row = _describe_row(twin.argv[0])
        hints = listed[twin.tool].annotations
        flag = next(flag for flag in row.flags if flag.name == twin.argv[1])

        assert hints["readOnlyHint"] is not (row.mutating or flag.mutating)
        assert hints["destructiveHint"] is (row.destructive or flag.destructive)
        assert hints["openWorldHint"] is (row.open_world or flag.open_world)
