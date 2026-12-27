"""The describe document the server serves from `miri_describe` (Discovery Contract §6.4).

A server states its identity, its support and its advisory sources the
way a command line does, in a describe-v2 document. miri's server and
its command line ship in one distribution, so the identity is the one
`miri --describe` states (`features.meta.DESCRIBE_CONFIG`). The commands
are the server's tools, each with the marks its annotations carry and the
error codes it can raise, read off the tool table, so the document and
the listing cannot disagree.

`command_line` names miri's command line as the twin (MCP Conformance
§3.2): it is what decides whether a linter compares each tool with its
command. Saying nothing would forfeit that check, and saying `null` would
exclude it, though the twin exists.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from miri_framework.cli.describe import CommandLine, describe_artifact

from ...core.json_types import JsonObject
from ...features.meta import DESCRIBE_CONFIG

if TYPE_CHECKING:
    from .tools import ToolSpec


def server_document(tools: Sequence[ToolSpec]) -> JsonObject:
    """The server's describe document, from its tool table.

    Args:
        tools: Every tool the server serves.

    Returns:
        The describe-v2 document, `command_line` naming miri's command
        line by the same purl its identity carries.
    """
    document = describe_artifact(DESCRIBE_CONFIG, [spec.describe() for spec in tools])
    twin = CommandLine(purl=document.identity.purl)
    return document.model_copy(update={"command_line": twin}).as_document()
