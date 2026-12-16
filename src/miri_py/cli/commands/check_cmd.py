"""MIRI check command - Quick health check.

The check lives in `miri_py.service.check`; this command renders it.
"""

from pathlib import Path

import click
from rich.panel import Panel

from ...service.check import quick_check
from ..main import MIRIContext
from ..output import emit_success, json_output_option


@click.command("check")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@json_output_option
@click.pass_context
def check(ctx: click.Context, package_path: Path) -> bool:
    """🔍 Quick package health check.

    Performs a fast health check of the package structure and basic
    MIRI compliance without running full validation.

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
        # A quick check deliberately shows errors and warnings only;
        # suggestions would be noise here.
        for error in payload.errors:
            console.print(f"  [red]✗[/red] {error}")
        for warning in payload.warnings:
            console.print(f"  [yellow]⚠[/yellow] {warning}")

    ctx.exit(0 if payload.is_compliant else 1)
