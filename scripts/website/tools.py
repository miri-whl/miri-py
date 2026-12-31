"""The MCP tools page, drawn from the two servers' own tool tables."""

from __future__ import annotations

import inspect
import typing
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from markupsafe import Markup
from pydantic import BaseModel, ConfigDict, Field
from pydantic.fields import FieldInfo

from miri_framework.mcp.tools import TOOLS as CONTEXT_TOOLS
from miri_framework.mcp.tools import ToolDefinition
from miri_py.app.mcp.tools import TOOLS as PRODUCER_TOOLS
from miri_py.app.mcp.tools import ToolSpec
from miri_py.core.mcp.confirm import GatedTool

from .config import DrawnPage, ToolsPage
from .markdown import inline
from .records import Heading, Page

TITLE: Final[str] = "MCP tools"
WORKSPACE: Final[str] = "workspace"
SECTIONS: Final[tuple[str, ...]] = ("Args:", "Returns:", "Raises:")
GATED: Final[frozenset[str]] = frozenset(tool.value for tool in GatedTool)
#: What the publisher's words are, which every context tool's description ends on
#: and the page says once.
UNTRUSTED: Final[str] = " The returned document is publisher-authored"


class Effect(StrEnum):
    """What calling a tool can do, as the page's badge says it."""

    READS = "reads"
    STOPS = "stops a run"
    CONFIRMS = "needs your yes"


@dataclass(frozen=True, slots=True)
class ArgumentView:
    """One argument of a tool.

    Attributes:
        name: The argument.
        required: Whether a call must give it.
        text: What it is.
    """

    name: str
    required: bool
    text: str


@dataclass(frozen=True, slots=True)
class ToolView:
    """One tool as the page shows it.

    Attributes:
        name: The tool.
        text: What it does.
        effect: What calling it can do.
        command: The command that prints the same document, or empty.
        arguments: What it takes.
    """

    name: str
    text: str
    effect: Effect
    command: str
    arguments: tuple[ArgumentView, ...]


@dataclass(frozen=True, slots=True)
class ServerView:
    """One server and its tools.

    Attributes:
        name: The server, as a client registers it.
        text: What it is for.
        start: The command that starts it.
        tools: Its tools.
    """

    name: str
    text: Markup
    start: str
    tools: tuple[ToolView, ...]


@dataclass(frozen=True, slots=True)
class ToolReference:
    """The MCP tools page.

    Attributes:
        page: Its title, lede and headings.
        servers: The two servers.
    """

    page: Page
    servers: tuple[ServerView, ...]


class InputProperty(BaseModel):
    """What the page reads of one property of a tool's input schema.

    Attributes:
        description: What the property is.
    """

    model_config = ConfigDict(frozen=True)

    description: str = ""


class InputSchema(BaseModel):
    """What the page reads of a tool's input schema.

    Attributes:
        properties: The arguments, by name.
        required: The ones a call must give.
    """

    model_config = ConfigDict(frozen=True)

    properties: dict[str, InputProperty] = Field(default_factory=dict)
    required: frozenset[str] = frozenset()


def _context_tool(tool: ToolDefinition) -> ToolView:
    """One tool of the server that reads installed packages.

    Args:
        tool: Its row.

    Returns:
        The tool. Every one of them only reads.
    """
    schema = InputSchema.model_validate(tool.inputSchema)
    return ToolView(
        name=tool.name,
        text=tool.description.split(UNTRUSTED)[0],
        effect=Effect.READS,
        command="",
        arguments=tuple(
            ArgumentView(name, name in schema.required, found.description)
            for name, found in schema.properties.items()
        ),
    )


def _summary(spec: ToolSpec) -> str:
    """What a producer tool's docstring says before its sections.

    Args:
        spec: The tool's row.

    Returns:
        The first paragraph and the ones after it, joined.
    """
    text = inspect.cleandoc(spec.answer.__doc__ or "")
    for section in SECTIONS:
        text = text.split(section)[0]
    return " ".join(text.split())


def _effect(spec: ToolSpec) -> Effect:
    """What calling a producer tool can do.

    Args:
        spec: The tool's row.

    Returns:
        The effect its row declares.
    """
    if spec.name in GATED:
        return Effect.CONFIRMS
    return Effect.READS if spec.effects().read_only() else Effect.STOPS


def _arguments(spec: ToolSpec) -> tuple[ArgumentView, ...]:
    """What a producer tool takes, from its function's annotations.

    Args:
        spec: The tool's row.

    Returns:
        Each argument but the workspace, which the server gives.
    """
    hints = typing.get_type_hints(spec.answer, include_extras=True)
    found = []
    for name, parameter in inspect.signature(spec.answer).parameters.items():
        if name == WORKSPACE:
            continue
        notes = typing.get_args(hints[name])
        said = next((note for note in notes if isinstance(note, FieldInfo)), None)
        text = (said.description or "") if said else ""
        found.append(ArgumentView(name, parameter.default is parameter.empty, text))
    return tuple(found)


def _producer_tool(spec: ToolSpec) -> ToolView:
    """One tool of the server that works on a project.

    Args:
        spec: Its row.

    Returns:
        The tool.
    """
    return ToolView(
        name=spec.name,
        text=_summary(spec),
        effect=_effect(spec),
        command=spec.miri_command() or "",
        arguments=_arguments(spec),
    )


def tool_reference(words: ToolsPage) -> ToolReference:
    """The MCP tools page.

    Args:
        words: The page's words from site.yaml.

    Returns:
        Both servers with every tool they serve.
    """
    servers = (
        ServerView(
            name="miri-context",
            text=inline(words.context),
            start="miri mcp",
            tools=tuple(_context_tool(tool) for tool in CONTEXT_TOOLS),
        ),
        ServerView(
            name="miri-producer",
            text=inline(words.producer),
            start="miri serve",
            tools=tuple(_producer_tool(spec) for spec in PRODUCER_TOOLS),
        ),
    )
    toc = tuple(
        heading
        for server in servers
        for heading in (
            Heading(2, server.name, server.name),
            *(Heading(3, tool.name, tool.name) for tool in server.tools),
        )
    )
    page = Page(DrawnPage.MCP_TOOLS.out, TITLE, inline(words.lede), toc)
    return ToolReference(page, servers)
