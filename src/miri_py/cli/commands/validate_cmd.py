"""MIRI validate command - Package validation (enhanced from existing)."""

from pathlib import Path
from typing import Optional

import click
from rich.panel import Panel

from ...cli.validate import validate_command as original_validate


@click.command("validate")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option("--strict", is_flag=True, help="Use strict validation mode")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Output file")
@click.pass_context
def validate(
    ctx: click.Context, package_path: Path, strict: bool, output: Optional[Path]
) -> bool:
    """✅ Validate package structure and metadata.

    Performs validation of package structure, metadata, and basic compliance
    checks. This is a lighter version of the full lint command.

    Examples:
        miri validate ./my-package
        miri validate ./pkg --strict
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"✅ [bold cyan]Package Validation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Validation Started",
                border_style="cyan",
            )
        )

    # Use existing validate functionality
    try:
        # Call original validate function with appropriate parameters
        exit_code = original_validate(
            strict=strict,
            output="text",
            project_path=package_path,
            verbose=miri_ctx.verbose,
            quiet=miri_ctx.quiet,
        )
        success = exit_code == 0

        if not miri_ctx.quiet:
            if success:
                console.print("✅ [green]Validation passed![/green]")
            else:
                console.print("❌ [red]Validation failed[/red]")

        ctx.exit(0 if success else 1)

    except Exception as e:
        console.print(f"❌ [red]Validation error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        ctx.exit(1)
