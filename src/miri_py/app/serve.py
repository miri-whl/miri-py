"""MIRI serve command: serve one project to an agent over MCP.

The command only picks the project, starts the server and says how to
reach it; the server lives in `miri_py.app.mcp`. This is the one CLI module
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
from miri_framework.cli.output import ErrorCode, emit_success, json_output_option

from ..core.service import ServiceError
from ..core.service_bridge import report_service_error
from .mcp import (
    TOOLS,
    ClientConfig,
    Workspace,
    available,
    install_hint,
    running_executable,
)
from .mcp.http import HttpSettings
from .mcp.sandbox import ServerInstall
from .mcp.sandbox_runtimes import SandboxConfig, SandboxRuntime

COMMAND_NAME: Final[str] = "serve"
TRANSPORT_STDIO: Final[str] = "stdio"
TRANSPORT_HTTP: Final[str] = "streamable-http"
USAGE_EXIT: Final[int] = 2
MESSAGE_SERVING: Final[str] = "miri serve: serving {project} ({because}) over stdio"
MESSAGE_SERVING_HTTP: Final[str] = (
    "miri serve: serving {project} ({because}) over HTTP at {url}; {access}"
)
ACCESS_TOKEN: Final[str] = "every request must carry Authorization: Bearer $MCP_TOKEN"
ACCESS_LOOPBACK: Final[str] = (
    "MCP_TOKEN is not set, so only this machine can reach it, without a token"
)
ERROR_NEEDS_HTTP: Final[str] = "{options} only apply with --http"
ERROR_SANDBOX_NEEDS_PRINT_CONFIG: Final[str] = (
    "--sandbox only applies with --print-config: it prints the profile, and "
    "the client starts the server inside it"
)
ERROR_SANDBOX_OVER_HTTP: Final[str] = (
    "--sandbox prints a config that starts the server over stdio; it does "
    "not apply with --http"
)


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
        url: Where it would listen, over HTTP; None over stdio.
        tools: The tools it serves, sorted.
        serving: Always False: describing is not serving.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default=COMMAND_NAME)
    transport: str = Field(default=TRANSPORT_STDIO)
    protocol: str = Field(default="mcp")
    url: str | None = Field(default=None)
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
@click.option(
    "--http",
    "http",
    is_flag=True,
    help="Listen over streamable HTTP instead of stdio, for a client that "
    "cannot start a process, such as an agent in a sandbox.",
)
@click.option(
    "--host",
    default=None,
    help="The address to listen on with --http (default 127.0.0.1). Beyond "
    "loopback it needs MCP_TOKEN.",
)
@click.option(
    "--port",
    type=int,
    default=None,
    help="The port to listen on with --http (default 8765).",
)
@click.option(
    "--allow-host",
    "allow_hosts",
    multiple=True,
    help="Another name clients reach the server by with --http, such as "
    "host.docker.internal; its Host header is refused otherwise. Repeatable; "
    "with --host 0.0.0.0 the first is the one --print-config gives.",
)
@click.option(
    "--sandbox",
    "sandbox",
    type=click.Choice([runtime.value for runtime in SandboxRuntime]),
    default=None,
    help="With --print-config, print the sandbox profile the server runs "
    "under, in this runtime's form, and the config that starts it there: "
    "it reads the project, writes only inside it, and can't change miri's "
    "rules or install.",
)
@json_output_option
@click.pass_context
def serve(
    ctx: click.Context,
    project: Path | None,
    print_config: bool,
    http: bool,
    host: str | None,
    port: int | None,
    allow_hosts: tuple[str, ...],
    sandbox: str | None,
) -> None:
    """🛠️ Serve this project to an agent as MCP tools (stdio or HTTP).

    An agent making a wheel agent-ready calls miri as typed tools instead
    of a shell: score, check, validate, analyze_code, doctor, conformance,
    version, changelog and check_update read and write nothing. init,
    generate, build and score_execute write into the project or run its
    code, and each needs the confirm token its plan tool (plan_init,
    plan_generate, plan_build, plan_score_execute) returns: the agent shows
    the person the plan first. Each tool returns the document its command
    prints with --json. Every path a tool takes is relative to the project,
    and one outside it is refused. Needs the mcp extra.

    With --http it listens on 127.0.0.1:8765 at /mcp. It checks each
    request's Host and Origin, and, when MCP_TOKEN is set, its bearer
    token; it refuses to listen beyond loopback without one.

    This is the producer server. `miri mcp` is the other one: it serves
    the agent-metadata of installed packages to an agent using them.

    \b
    Set it up with the line --print-config prints:
        miri serve --print-config
        claude mcp add miri-producer -- /path/to/miri serve -C /path/to/project
        MCP_TOKEN=... miri serve --http --print-config
        miri serve --print-config --sandbox srt

    \f
    Args:
        ctx: The Click context.
        project: The `-C` folder, when one was given.
        print_config: Whether to print the client config instead of serving.
        http: Whether to listen over HTTP.
        host: The address to listen on, with --http.
        port: The port to listen on, with --http.
        allow_hosts: Further names clients use, with --http.
        sandbox: The runtime to print the sandbox profile for.
    """
    miri_ctx = MIRIContext.of(ctx)
    try:
        settings = _http_settings(http, host, port, allow_hosts)
        _check_sandbox(sandbox, print_config, http)
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)
    if miri_ctx.json_output and not print_config:
        emit_success(
            ServeDescriptor(
                transport=TRANSPORT_HTTP if settings else TRANSPORT_STDIO,
                url=settings.url if settings else None,
                tools=sorted(spec.name for spec in TOOLS),
            )
        )
        return

    try:
        if not available():
            raise ServiceError(
                ErrorCode.USAGE_ERROR, install_hint(), exit_code=USAGE_EXIT
            )
        workspace = Workspace.choose(project, os.environ, Path.cwd())
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if sandbox:
        _print_sandbox(
            miri_ctx,
            SandboxConfig.of(
                SandboxRuntime(sandbox),
                workspace.root,
                ServerInstall.current(running_executable()),
            ),
        )
        return
    if print_config:
        config = (
            ClientConfig.over_http(
                workspace.root, settings.url, settings.token is not None
            )
            if settings
            else ClientConfig.of(workspace.root, running_executable())
        )
        _print_config(miri_ctx, config)
        return

    # The probes and the tools read the process's folder as the project.
    os.chdir(workspace.root)
    if settings:
        _serve_http(workspace, settings)
        return

    from .mcp.server import serve_stdio

    click.echo(
        MESSAGE_SERVING.format(
            project=workspace.root, because=workspace.source.because
        ),
        err=True,
    )
    serve_stdio(workspace)


def _http_settings(
    http: bool, host: str | None, port: int | None, allow_hosts: tuple[str, ...]
) -> HttpSettings | None:
    """The HTTP settings when --http is given, refusing its options without it.

    Args:
        http: Whether --http was given.
        host: `--host`, if given.
        port: `--port`, if given.
        allow_hosts: Each `--allow-host`.

    Returns:
        The settings, or None to serve over stdio.

    Raises:
        ServiceError: USAGE_ERROR for an HTTP option without --http, or a
            bind `HttpSettings.choose` refuses.
    """
    if not http:
        given = [
            name
            for name, value in (
                ("--host", host),
                ("--port", port),
                ("--allow-host", allow_hosts),
            )
            if value
        ]
        if given:
            raise ServiceError(
                ErrorCode.USAGE_ERROR,
                ERROR_NEEDS_HTTP.format(options=", ".join(given)),
                exit_code=USAGE_EXIT,
            )
        return None
    return HttpSettings.choose(host, port, allow_hosts, os.environ)


def _check_sandbox(sandbox: str | None, print_config: bool, http: bool) -> None:
    """Refuse --sandbox where it would be ignored.

    Args:
        sandbox: `--sandbox`, if given.
        print_config: Whether --print-config was given.
        http: Whether --http was given.

    Raises:
        ServiceError: USAGE_ERROR for --sandbox without --print-config, or
            with --http.
    """
    if not sandbox:
        return
    if not print_config:
        raise ServiceError(
            ErrorCode.USAGE_ERROR,
            ERROR_SANDBOX_NEEDS_PRINT_CONFIG,
            exit_code=USAGE_EXIT,
        )
    if http:
        raise ServiceError(
            ErrorCode.USAGE_ERROR, ERROR_SANDBOX_OVER_HTTP, exit_code=USAGE_EXIT
        )


def _serve_http(workspace: Workspace, settings: HttpSettings) -> None:
    """Say where the server listens, then serve until interrupted.

    Args:
        workspace: The project it serves.
        settings: Where it listens; its token is never printed.
    """
    from .mcp.server import serve_http

    click.echo(
        MESSAGE_SERVING_HTTP.format(
            project=workspace.root,
            because=workspace.source.because,
            url=settings.url,
            access=ACCESS_TOKEN if settings.token else ACCESS_LOOPBACK,
        ),
        err=True,
    )
    serve_http(workspace, settings)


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


def _print_sandbox(miri_ctx: MIRIContext, config: SandboxConfig) -> None:
    """Show the sandbox profile, its runtime form and the client config.

    Args:
        miri_ctx: The shared CLI context.
        config: The profile, rendered.
    """
    if miri_ctx.json_output:
        emit_success(config)
        return
    click.echo(f"Serves the project at {config.client.project} in {config.runtime}.\n")
    click.echo("The profile:")
    click.echo(config.profile.model_dump_json(indent=2))
    if config.settings is not None:
        click.echo(f"\nSave srt's settings to {config.settings_path}:")
        click.echo(config.settings.model_dump_json(indent=2))
    click.echo("\nClaude Code:")
    click.echo(f"  {config.client.claude_code}")
    click.echo("\nAnother client, in its MCP settings file:")
    entries = config.client.model_dump(mode="json", include={"mcp_servers"})
    click.echo(json.dumps(entries, indent=2))
    if config.limits:
        click.echo("\nWhat the runtime can't hold to:")
    for limit in config.limits:
        click.echo(f"  - {limit}")
