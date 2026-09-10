"""MIRI doctor command - System health and configuration diagnostics.

The command was one 941-line module holding the click entry point, five
model classes, two catalogues, seven probes and the Rich rendering — a
third over this project's file-size cap. It splits along the seams it
already had:

- `catalog` — what is probed for.
- `models` — what a run finds and what it publishes.
- `probes` — the seven probes themselves, which never used `self`.
- `display` — the Rich rendering.

`SystemDiagnostics` stays: it is what the command calls and what the
tests patch, and it is now the orchestrator its `run_full_check` always
described.
"""

from __future__ import annotations

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from ...main import MIRIContext
from ...output import ErrorCode, emit_error, emit_success, json_output_option
from .catalog import (
    CORE_MODULES,
    DEPENDENCIES,
    EXTERNAL_TOOLS,
    Dependency,
    ExternalTool,
)
from .display import display_results
from .models import (
    CheckStatus,
    DiagnosticCheck,
    DiagnosticResult,
    DoctorPayload,
    Section,
)
from .probes import (
    check_configuration,
    check_dependencies,
    check_external_tools,
    check_file_system,
    check_miri_installation,
    check_performance,
    check_python_environment,
)

__all__ = [
    "CORE_MODULES",
    "DEPENDENCIES",
    "EXTERNAL_TOOLS",
    "CheckStatus",
    "Dependency",
    "DiagnosticCheck",
    "DiagnosticResult",
    "DoctorPayload",
    "ExternalTool",
    "Section",
    "SystemDiagnostics",
    "doctor",
]

# Every probe, in the order the report presents them.
PROBES = (
    check_python_environment,
    check_miri_installation,
    check_dependencies,
    check_external_tools,
    check_configuration,
    check_file_system,
    check_performance,
)


class SystemDiagnostics:
    """Runs every probe and renders what they found."""

    def __init__(
        self, console: Console, verbose: bool = False, fix: bool = False
    ) -> None:
        """Initialize system diagnostics.

        Args:
            console: The Rich console diagnostics report to.
            verbose: Whether to show detailed diagnostic information.
            fix: Whether to attempt automatic repairs.
        """
        self.console = console
        self.verbose = verbose
        self.fix = fix

    def run_full_check(self) -> DiagnosticResult:
        """Run every probe against this machine.

        Returns:
            What they found.
        """
        result = DiagnosticResult()
        for probe in PROBES:
            probe(result)
        return result

    def display_results(self, result: DiagnosticResult) -> None:
        """Print the diagnostic report.

        Args:
            result: What the run found.
        """
        display_results(self.console, result)


@click.command("doctor")
@click.option("--fix", is_flag=True, help="Attempt to fix common issues automatically")
@click.option(
    "--verbose", "-v", is_flag=True, help="Show detailed diagnostic information"
)
@json_output_option
@click.pass_context
def doctor(ctx: click.Context, fix: bool, verbose: bool) -> bool:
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
        miri doctor --fix              # Attempt to fix issues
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

    # Initialize diagnostics
    diagnostics = SystemDiagnostics(console, verbose or miri_ctx.verbose, fix)

    # Run comprehensive health check
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        disable=miri_ctx.quiet or miri_ctx.json_output,
    ) as progress:
        task = progress.add_task("Running diagnostics...", total=None)

        try:
            results = diagnostics.run_full_check()
            progress.update(task, description="✅ Diagnostics complete")
        except Exception as e:
            progress.update(task, description="❌ Diagnostics failed")
            if miri_ctx.verbose:
                console.print_exception()
            if miri_ctx.json_output:
                emit_error(ErrorCode.DIAGNOSTICS_FAILED, str(e))
            console.print(f"❌ [red]Diagnostic error: {e}[/red]")
            return False

    if miri_ctx.json_output:
        emit_success(
            DoctorPayload(
                is_healthy=results.is_healthy,
                checks=results.as_document(),
                issues=list(results.issues),
                fixes_applied=list(results.fixes_applied),
                recommendations=list(results.recommendations),
            )
        )
        return results.is_healthy

    # Display results
    diagnostics.display_results(results)

    # Show summary
    if results.is_healthy:
        console.print("✅ [green]MIRI system is healthy![/green]")
    else:
        console.print("❌ [red]Issues found. See details above.[/red]")
        if not fix:
            console.print(
                "💡 [yellow]Run with --fix to attempt automatic repairs[/yellow]"
            )

    return results.is_healthy
