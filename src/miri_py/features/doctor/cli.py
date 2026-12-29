"""MIRI doctor command - System health and configuration diagnostics.

The probes and their catalogue live in `engine/`, and the run in
`service.py`; this command draws their progress, renders the report for a
person, and publishes the payload under `--json`.
"""

from __future__ import annotations

from typing import Final

import click
from rich.console import Console
from rich.panel import Panel

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.doctor import DoctorPayload, display_results
from miri_framework.cli.output import emit_success, json_output_option

from ...core.service import ServiceError
from ...core.service_bridge import progress_sink, report_service_error
from .service import run_diagnostics

COMMAND_NAME: Final[str] = "doctor"


@click.command(COMMAND_NAME)
@click.option(
    "--verbose", "-v", is_flag=True, help="Show detailed diagnostic information"
)
@json_output_option
@click.pass_context
def doctor(ctx: click.Context, verbose: bool) -> bool:
    """🏥 Check MIRI system health and configuration.

    Performs comprehensive system diagnostics including:

    \b
    System Checks:
        • Python version and environment
        • MIRI installation and dependencies
        • External tool availability
        • Configuration file validity
        • File system permissions

    \b
    Tool Availability:
        • pylint, mypy, ruff, bandit, radon
        • check-wheel-contents, twine, pyroma
        • pydistcheck and other integrations

    \b
    Configuration Validation:
        • MIRI configuration files
        • Environment variables
        • Path configurations
        • Version compatibility

    \b
    Examples:
        miri doctor                    # Run basic health check
        miri doctor --verbose          # Detailed diagnostics
    """
    miri_ctx = MIRIContext.of(ctx)
    # In JSON mode stdout is the payload channel, so any incidental Rich
    # output from the diagnostics goes to stderr instead.
    console = Console(stderr=True) if miri_ctx.json_output else miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                "🏥 [bold cyan]MIRI System Diagnostics[/bold cyan]\n"
                "Checking system health and configuration...",
                title="Doctor Started",
                border_style="cyan",
            )
        )

    show_traceback = verbose or miri_ctx.verbose

    try:
        with progress_sink(miri_ctx, transient=False) as progress:
            results = run_diagnostics(progress)
    except ServiceError as error:
        if show_traceback:
            console.print_exception()
        if miri_ctx.json_output:
            report_service_error(miri_ctx, error, COMMAND_NAME)
        console.print(f"❌ [red]Diagnostic error: {error.message}[/red]")
        return False

    if miri_ctx.json_output:
        emit_success(DoctorPayload.of(results))
        return results.is_healthy

    display_results(console, results)

    if results.is_healthy:
        console.print("✅ [green]MIRI system is healthy![/green]")
    else:
        console.print("❌ [red]Issues found. See details above.[/red]")

    return results.is_healthy
