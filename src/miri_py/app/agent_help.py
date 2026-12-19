"""The "For an agent" section of `miri --help` (phase 0.12.0, K3).

An agent that meets miri reads `--help` first. The rest of the help is
written for a person at a terminal. This section is the short list of
entry points an agent can act on: the machine-readable forms, and the two
MCP servers.

Each line is one invocation a reader can copy, with an upper-case
placeholder where they put their own value, and a short description.
The lines are data, so the same list renders in `miri --help` (as the
group's epilog) and in the bare `miri` menu, and a test runs each one
through the CLI's own parser: a renamed command or option, a missing
argument, or a value of the wrong type fails there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

TITLE: Final[str] = "For an agent"
#: Where the description starts, so the comments line up: past the
#: longest command, with every line inside 80 columns.
COMMAND_WIDTH: Final[int] = 39
MAX_LINE: Final[int] = 80
#: Click rewraps an epilog unless a paragraph starts with this marker.
NO_REWRAP: Final[str] = "\b"
INDENT: Final[str] = "    "


@dataclass(frozen=True)
class AgentLine:
    """One entry point: what to type, and what it gives.

    Attributes:
        command: The invocation, starting with `miri`; an upper-case word
            is a placeholder for the reader's own value.
        says: What it gives an agent.
    """

    command: str
    says: str


AGENT_LINES: Final[tuple[AgentLine, ...]] = (
    AgentLine("miri --describe", "every command and option, as JSON"),
    AgentLine("miri --json score WHEEL", "any command, as one JSON document"),
    AgentLine("miri changelog --since VERSION --json", "what changed since a release"),
    AgentLine("miri consume PACKAGE --json", "what an installed package offers"),
    AgentLine("miri mcp", "metadata of installed packages"),
    AgentLine("miri serve --print-config", "attach this project's tools (MCP)"),
    AgentLine("miri serve --http", "the same tools over HTTP"),
)


def _line(entry: AgentLine) -> str:
    """One entry as a help line: the command, then its description.

    Args:
        entry: The entry.

    Returns:
        The line, with the description as a shell comment.
    """
    return f"{INDENT}{entry.command:<{COMMAND_WIDTH}}# {entry.says}"


def agent_epilog() -> str:
    """The section as plain text, for the group's `--help` epilog.

    Returns:
        The title and every line, kept from Click's rewrapping.
    """
    lines = [NO_REWRAP, f"{TITLE}:", *(_line(entry) for entry in AGENT_LINES)]
    return "\n".join(lines)
