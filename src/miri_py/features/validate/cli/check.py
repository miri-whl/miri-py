"""MIRI check command - Quick health check.

The check lives in the feature's `service/check.py`; this command renders it.
"""

from pathlib import Path
from typing import Final

import click
from rich.panel import Panel

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option

from ..service.check import CheckSeverity, quick_check

# How each severity is marked for a person. Display choices, so they
# stay with the CLI rather than on the service's enum.
FINDING_MARKERS: Final[dict[CheckSeverity, str]] = {
    CheckSeverity.ERROR: "[red]✗[/red]",
    CheckSeverity.WARNING: "[yellow]⚠[/yellow]",
}


@click.command("check")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@json_output_option
@click.pass_context
def check(ctx: click.Context, package_path: Path) -> bool:
    """🔍 Quick package health check.

    Performs a fast health check of the package structure and basic
    MIRI compliance without running full validation.

    \b
    Examples:
        miri check ./my-package
        miri check ./my-package --json
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                f"🔍 [bold cyan]Quick Health Check[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Check Started",
                border_style="cyan",
            )
        )

    payload = quick_check(package_path)

    if miri_ctx.json_output:
        emit_success(payload)
    elif not miri_ctx.quiet:
        status = (
            "✅ [green]COMPLIANT[/green]"
            if payload.is_compliant
            else "❌ [red]NON-COMPLIANT[/red]"
        )
        console.print(
            f"{status}  Compliance level: [bold]{payload.compliance_level}[/bold]"
        )
        for severity, message in payload.findings():
            console.print(f"  {FINDING_MARKERS[severity]} {message}")

    ctx.exit(0 if payload.is_compliant else 1)
