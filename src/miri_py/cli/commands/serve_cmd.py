"""MIRI serve command: serve one project to an agent over MCP.

The command only picks the project, starts the server and says how to
reach it; the tools live in `miri_py.server`. This is the one CLI module
allowed to import the server (`tests/unit/test_layers.py`). Over stdio
the client owns stdout, so from the moment the server starts every line
of narration goes to stderr.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import ErrorCode

from ...server import (
    TOOLS,
    ClientConfig,
    Workspace,
    available,
    install_hint,
    running_executable,
)
from ...service.core import ServiceError
from ..output import emit_success, json_output_option
from ..service_bridge import report_service_error

COMMAND_NAME: Final[str] = "serve"
TRANSPORT_STDIO: Final[str] = "stdio"
USAGE_EXIT: Final[int] = 2
MESSAGE_SERVING: Final[str] = "miri serve: serving {project} ({because}) over stdio"


class ServeDescriptor(BaseModel):
    """Machine payload for `miri serve --json`.

    Serving takes stdout for the protocol, so there is no result to report
    in JSON. `--json` answers what a caller can usefully ask before
    attaching: what the server speaks and which tools it carries. It
    describes and exits, and needs no SDK to do so.

    Attributes:
        command: The command that produced it.
        transport: The transport it serves over.
        protocol: The protocol it speaks.
        tools: The tools it serves, sorted.
        serving: Always False: describing is not serving.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    transport: str = Field(default=TRANSPORT_STDIO)
    protocol: str = Field(default="mcp")
    tools: list[str] = Field(default_factory=list)
    serving: bool = Field(default=False)


@click.command(COMMAND_NAME)
@click.option(
    "-C",
    "--project",
    "project",
    type=click.Path(path_type=Path, file_okay=False),
    default=None,
    help="The project folder to serve. Without it, the folder Claude Code "
    "names in CLAUDE_PROJECT_DIR, else the current folder.",
)
@click.option(
    "--print-config",
    is_flag=True,
    help="Print the `claude mcp add` line and the JSON block other clients "
    "take, and start nothing.",
)
@json_output_option
@click.pass_context
def serve(ctx: click.Context, project: Path | None, print_config: bool) -> None:
    """🛠️ Serve this project to an agent as MCP tools (stdio).

    An agent making a wheel agent-ready calls miri as typed tools instead
    of a shell: score, check, validate, analyze_code, doctor, conformance,
    version, changelog and check_update read and write nothing. init,
    generate, build and score_execute write into the project or run its
    code, and each needs the confirm token its plan tool (plan_init,
    plan_generate, plan_build, plan_score_execute) returns: the agent shows
    the person the plan first. Each tool returns the document its command
    prints with --json. Every path a tool takes is relative to the project,
    and one outside it is refused. Needs the mcp extra.

    This is the producer server. `miri mcp` is the other one: it serves
    the agent-metadata of installed packages to an agent using them.

    \b
    Set it up with the line --print-config prints:
        miri serve --print-config
        claude mcp add miri-producer -- /path/to/miri serve -C /path/to/project

    Args:
        ctx: The Click context.
        project: The `-C` folder, when one was given.
        print_config: Whether to print the client config instead of serving.
    """
    miri_ctx = MIRIContext.of(ctx)
    if miri_ctx.json_output and not print_config:
        emit_success(ServeDescriptor(tools=sorted(spec.name for spec in TOOLS)))
        return

    try:
        if not available():
            raise ServiceError(
                ErrorCode.USAGE_ERROR, install_hint(), exit_code=USAGE_EXIT
            )
        workspace = Workspace.choose(project, os.environ, Path.cwd())
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if print_config:
        _print_config(miri_ctx, ClientConfig.of(workspace.root, running_executable()))
        return

    from ...server.app import serve_stdio

    # The probes and the tools read the process's folder as the project.
    os.chdir(workspace.root)
    click.echo(
        MESSAGE_SERVING.format(
            project=workspace.root, because=workspace.source.because
        ),
        err=True,
    )
    serve_stdio(workspace)


def _print_config(miri_ctx: MIRIContext, config: ClientConfig) -> None:
    """Show both client forms of the config, for a person to copy.

    Args:
        miri_ctx: The shared CLI context.
        config: The config to show.
    """
    if miri_ctx.json_output:
        emit_success(config)
        return
    click.echo(f"Serves the project at {config.project}.\n")
    click.echo("Claude Code:")
    click.echo(f"  {config.claude_code}")
    click.echo("\nAnother client, in its MCP settings file:")
    entries = config.model_dump(mode="json", include={"mcp_servers"})
    click.echo(json.dumps(entries, indent=2))
