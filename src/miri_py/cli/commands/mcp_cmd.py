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

    Exposes lifecycle, migration-guide, and api-index tools for every
    installed package that ships agent-metadata/ — the harness-side
    consumer that surfaces the standard's highest-value slice at agent
    decision time instead of hoping agents find it inside wheels.

    Register with an MCP client, e.g. Claude Code:
        claude mcp add miri-context -- miri mcp
    """
    from ...mcp.server import serve

    serve(log_path)
