"""MIRI mcp command — run the MCP context-provider over stdio."""

from __future__ import annotations

from pathlib import Path

import click


@click.command("mcp")
@click.option(
    "--log",
    "log_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Append tool invocations to this JSONL file (discovery "
    "measurement for the kill-or-validate experiment).",
)
@click.pass_context
def mcp(ctx: click.Context, log_path: Path | None) -> None:
    """🔌 Serve MIRI metadata to agents over MCP (stdio).

    The first binding of the Discovery Contract: five read-only
    operations (list, document, lifecycle, migration-guide, api-index)
    over every installed package that ships agent-metadata/, each
    response wrapped in the surface-owned envelope with structured
    absence-vs-error signals. Read-only, import-free, executes nothing.

    Register with an MCP client, e.g. Claude Code:
        claude mcp add miri-context -- miri mcp
    """
    from ...mcp.server import serve

    serve(log_path)
