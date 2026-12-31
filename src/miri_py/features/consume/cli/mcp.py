"""MIRI mcp command — run the MCP context-provider over stdio."""

from __future__ import annotations

from pathlib import Path

import click
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option


class McpDescriptor(BaseModel):
    """Machine payload for `miri mcp --json`.

    The command's normal job is to *become* a server on stdio, so there
    is no result to report in JSON — the stream belongs to JSON-RPC the
    moment it starts. `--json` therefore answers the question a caller
    can usefully ask before attaching: what this surface speaks, at what
    version, and which operations it binds. It describes and exits; it
    does not serve.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="mcp")
    transport: str = Field(default="stdio")
    protocol: str = Field(default="mcp")
    surface_version: str = Field(default="")
    envelope_schema_version: str = Field(default="")
    operations: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    serving: bool = Field(default=False)


@click.command("mcp")
@click.option(
    "--log",
    "log_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Append tool invocations to this JSONL file (discovery "
    "measurement for the kill-or-validate experiment).",
)
@json_output_option
@click.pass_context
def mcp(ctx: click.Context, log_path: Path | None) -> None:
    """🔌 Serve MIRI metadata to agents over MCP (stdio).

    The first binding of the Discovery Contract: eight read-only
    operations (list, document, lifecycle, migration-guide, api-index,
    resolve, patterns, graph) over every installed package that ships
    agent-metadata/, each response wrapped in the surface-owned envelope
    with structured absence-vs-error signals. Read-only, import-free,
    executes nothing.

    Run `miri consume --list` to see which installed packages ship
    metadata to serve, and `miri mcp --json` for the operation list this
    build actually carries, which is the one that cannot go stale.

    With `--json` it describes the surface and exits without serving —
    stdio carries JSON-RPC once serving starts, so there is no other
    moment at which a caller can ask what this speaks.

    \b
    Register with an MCP client, e.g. Claude Code:
        claude mcp add miri-context -- miri mcp
    """
    from ..engine import serve
    from ..engine.envelope import ENVELOPE_SCHEMA_VERSION, SURFACE_VERSION
    from ..engine.server import TOOLS

    if MIRIContext.of(ctx).json_output:
        emit_success(
            McpDescriptor(
                surface_version=SURFACE_VERSION,
                envelope_schema_version=ENVELOPE_SCHEMA_VERSION,
                operations=sorted({tool.operation.value for tool in TOOLS}),
                tools=sorted(tool.name for tool in TOOLS),
            )
        )
        return

    serve(log_path)
