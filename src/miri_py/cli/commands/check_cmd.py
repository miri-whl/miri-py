"""MIRI check command - Quick health check."""

from pathlib import Path

import click
from rich.panel import Panel


@click.command("check")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.pass_context
def check(ctx: click.Context, package_path: Path) -> bool:
    """🔍 Quick package health check.

    Performs a fast health check of the package structure and basic
    MIRI compliance without running full validation.

    Examples:
        miri check ./my-package
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"🔍 [bold cyan]Quick Health Check[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Check Started",
                border_style="cyan",
            )
        )

    # TODO: Implement quick health check logic
    console.print("⚠️ [yellow]Quick check functionality coming soon![/yellow]")

    return True
