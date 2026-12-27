"""The server describes itself from `miri_describe`, and each tool names its twin (MCP Conformance §3.2).

`miri_describe` serves a describe-v2 document (Discovery Contract §6.4)
whose `command_line` names miri's command line, and every tool carries
`miri.command`: its command, or null. A linter judging MIRI-MCP-002
reads the first to learn whether the check applies at all and the second
to pair each tool with its command. Before standard 0.11.0's rule the
server had no `miri_describe` and no tool named a command, so the tests
that read either fail on that code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import jsonschema
import pytest
from click.testing import CliRunner
from pydantic import BaseModel, ConfigDict

import miri_py
from miri_framework.cli.describe import CommandLine, DescribeDocument
from miri_framework.cli.output import ErrorCode
from miri_framework.json_types import JsonObject
from miri_py.app.cli import miri
from miri_py.app.mcp import TOOLS, ToolSpec
from miri_py.constants.errors import GATED_TOOL_ERROR_CODES
from miri_py.core.mcp.confirm import GatedTool
from tests.unit.cli.test_command_error_codes import (
    CORE,
    core_function_codes,
    imported,
    members_named,
    parsed,
)

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402
from mcp.types import Tool  # noqa: E402

from tests.support.mcp_client import document, with_client  # noqa: E402

pytestmark = pytest.mark.unit

SCHEMA: Final[Path] = Path(miri_py.__file__).parent / "schemas" / "describe-v2.json"
DESCRIBE_TOOL: Final[str] = "miri_describe"
FIELD_COMMAND_LINE: Final[str] = "command_line"
#: The program a tool's `miri.command` starts with.
PROGRAM: Final[str] = "miri"
#: A purl for the three-states tests, which build documents by hand.
SAMPLE_PURL: Final[str] = "pkg:pypi/x@1"


class MiriMeta(BaseModel):
    """What a tool's `_meta["miri"]` holds.

    Attributes:
        command: The command-line invocation the tool is, or None. It has
            no default: a tool that leaves the key out fails validation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    command: str | None


class ToolMeta(BaseModel):
    """The slice of a listed tool's `_meta` these tests read.

    Attributes:
        miri: miri's own keys.
    """

    model_config = ConfigDict(frozen=True)

    miri: MiriMeta


@pytest.fixture(scope="module")
def described(tmp_path_factory: pytest.TempPathFactory) -> JsonObject:
    """What `miri_describe` returns, as JSON.

    Args:
        tmp_path_factory: For a folder to serve.

    Returns:
        The describe document.
    """
    found: JsonObject = document(tmp_path_factory.mktemp("served"), DESCRIBE_TOOL)
    return found


@pytest.fixture(scope="module")
def served(described: JsonObject) -> DescribeDocument:
    """What `miri_describe` returns, read as the describe-v2 model.

    Args:
        described: The document as JSON.

    Returns:
        The document.
    """
    return DescribeDocument.model_validate(described)


@pytest.fixture(scope="module")
def listed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Tool]:
    """The tools the server lists, by name.

    Args:
        tmp_path_factory: For a folder to serve.

    Returns:
        The listed tools.
    """

    async def act(client: Client) -> dict[str, Tool]:
        """List the tools.

        Args:
            client: The connected client.

        Returns:
            The listed tools, by name.
        """
        found = await client.list_tools()
        return {tool.name: tool for tool in found.tools}

    return with_client(tmp_path_factory.mktemp("listed"), act)


@pytest.fixture(scope="module")
def printed() -> JsonObject:
    """What `miri --describe` prints: the twin's own document, as JSON.

    Returns:
        The document.
    """
    result = CliRunner().invoke(miri, ["--describe"])
    assert result.exit_code == 0, result.output
    found: JsonObject = json.loads(result.stdout)
    return found


@pytest.fixture(scope="module")
def twin(printed: JsonObject) -> DescribeDocument:
    """What `miri --describe` prints, read as the describe-v2 model.

    Args:
        printed: The document as JSON.

    Returns:
        The document.
    """
    return DescribeDocument.model_validate(printed)


def _meta(tool: Tool) -> ToolMeta:
    """A listed tool's `_meta`, read through the slice the tests check.

    Args:
        tool: The listed tool.

    Returns:
        Its miri keys.
    """
    assert tool.meta is not None, tool.name
    return ToolMeta.model_validate(tool.meta)


class TestTheDocument:
    """A describe-v2 document about the server, naming its twin."""

    def test_it_is_valid_describe_v2(self, described: JsonObject) -> None:
        """The schema the standard publishes, vendored with miri.

        Args:
            described: What `miri_describe` returns.
        """
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.validate(described, schema)

    def test_it_names_miri_s_command_line_as_its_twin(
        self, served: DescribeDocument, twin: DescribeDocument
    ) -> None:
        """An object, never null or absent: the twin ships, and this is its purl.

        Args:
            served: What `miri_describe` returns.
            twin: What `miri --describe` prints.
        """
        assert FIELD_COMMAND_LINE in served.model_fields_set
        assert served.command_line == CommandLine(purl=twin.identity.purl)

    def test_its_identity_is_the_command_line_s(
        self, served: DescribeDocument, twin: DescribeDocument
    ) -> None:
        """One distribution, one identity, one support state, one set of sources.

        Args:
            served: What `miri_describe` returns.
            twin: What `miri --describe` prints.
        """
        assert served.identity == twin.identity
        assert served.support == twin.support
        assert served.advisory_sources == twin.advisory_sources
        assert served.update_check == twin.update_check

    def test_the_command_line_s_own_document_says_nothing_of_a_twin(
        self, printed: JsonObject
    ) -> None:
        """`command_line` belongs to the document a server serves.

        Args:
            printed: What `miri --describe` prints.
        """
        assert FIELD_COMMAND_LINE not in printed

    def test_each_tool_is_one_entry(self, served: DescribeDocument) -> None:
        """The table, in its order.

        Args:
            served: What `miri_describe` returns.
        """
        assert [entry.name for entry in served.commands] == [
            spec.name for spec in TOOLS
        ]

    def test_each_entry_s_marks_are_its_annotations(
        self, served: DescribeDocument, listed: dict[str, Tool]
    ) -> None:
        """The document and the listing say the same thing of each tool.

        Args:
            served: What `miri_describe` returns.
            listed: The tools the server lists.
        """
        for entry in served.commands:
            hints = listed[entry.name].annotations
            assert hints is not None
            read_only = not (entry.mutating or entry.destructive)
            assert hints.read_only_hint is read_only, entry.name
            assert hints.destructive_hint is entry.destructive, entry.name
            assert hints.open_world_hint is entry.open_world, entry.name
            assert entry.uses_model is False


class TestThreeStates:
    """`command_line` set, set to null, and absent are three claims."""

    def test_a_twin_is_an_object(self) -> None:
        """The purl is the join key."""
        document_ = DescribeDocument().model_copy(
            update={FIELD_COMMAND_LINE: CommandLine(purl=SAMPLE_PURL)}
        )
        assert document_.as_document()[FIELD_COMMAND_LINE] == {"purl": SAMPLE_PURL}

    def test_no_twin_is_null(self) -> None:
        """Null excludes MIRI-MCP-002, so it is written, not left out."""
        document_ = DescribeDocument(command_line=None)
        assert document_.as_document()[FIELD_COMMAND_LINE] is None

    def test_saying_nothing_leaves_it_out(self) -> None:
        """An absent field forfeits the check; a command line's own document omits it."""
        assert FIELD_COMMAND_LINE not in DescribeDocument().as_document()


class TestEachToolNamesItsCommand:
    """`miri.command` is on every tool, null included."""

    def test_every_tool_carries_the_key(self, listed: dict[str, Tool]) -> None:
        """A tool with no key cannot be told from one nobody considered.

        Args:
            listed: The tools the server lists.
        """
        for tool in listed.values():
            assert tool.meta is not None, tool.name
            MiriMeta.model_validate(tool.meta[PROGRAM])

    def test_the_listing_is_the_table(self, listed: dict[str, Tool]) -> None:
        """What the server lists is what the table says.

        Args:
            listed: The tools the server lists.
        """
        for spec in TOOLS:
            command = _meta(listed[spec.name]).miri.command
            assert command == spec.miri_command(), spec.name

    def test_a_named_command_is_one_the_twin_lists(
        self, listed: dict[str, Tool], twin: DescribeDocument
    ) -> None:
        """MIRI-MCP-002 fails a tool naming a command the twin does not have.

        Args:
            listed: The tools the server lists.
            twin: What `miri --describe` prints.
        """
        commands = {entry.name for entry in twin.commands}
        for tool in listed.values():
            named = _meta(tool).miri.command
            if named is None:
                continue
            program, command = named.split(" ", 1)
            assert program == PROGRAM
            assert command in commands, named


def _scanned(spec: ToolSpec) -> set[str]:
    """The codes a tool body's module names, and the core functions it imports.

    Args:
        spec: The tool's row.

    Returns:
        Each code's published name.
    """
    source = parsed(spec.answer.__module__)
    assert source is not None
    members = members_named(source.tree)
    for base, taken in imported(source):
        if base.startswith(CORE):
            members |= core_function_codes(base, taken)
    return {ErrorCode(member).standard_name().value for member in members}


@pytest.mark.parametrize("spec", TOOLS, ids=[spec.name for spec in TOOLS])
def test_each_tool_declares_the_codes_its_module_raises(spec: ToolSpec) -> None:
    """MIRI-MCP-007 reads a server's own codes from this document.

    The list may hold a code the tool no longer raises; it may never miss
    one the scan finds.

    Args:
        spec: The tool's row.
    """
    missing = _scanned(spec) - set(spec.error_codes())
    assert not missing, f"{spec.name} raises {sorted(missing)}"


def test_the_gated_tools_declare_the_gate_s_codes() -> None:
    """A refusal without a token, and one while another run is under way."""
    gate = {
        ErrorCode.CONFIRMATION_REQUIRED.standard_name().value,
        ErrorCode.BUSY.standard_name().value,
    }
    assert gate == GATED_TOOL_ERROR_CODES
    gated = {tool.value for tool in GatedTool}
    for spec in TOOLS:
        if spec.name in gated:
            assert gate <= set(spec.error_codes()), spec.name
