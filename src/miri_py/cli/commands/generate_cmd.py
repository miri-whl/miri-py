"""MIRI generate command - Enhanced metadata generation."""

from pathlib import Path

import click
from rich.panel import Panel

from ...cli.generate import generate_command as original_generate


@click.command("generate")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option("--template", type=str, help="Template to use for generation")
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    help="Output directory (default: the package's agent-metadata/)",
)
@click.pass_context
def generate(
    ctx: click.Context, package_path: Path, template: str, output_dir: Path
) -> bool:
    """🛠️ Generate MIRI metadata for packages.

    Generates comprehensive MIRI metadata including manifests,
    usage patterns, and migration guides.

    Examples:
        miri generate ./my-package
        miri generate ./pkg --template saas
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"🛠️ [bold cyan]MIRI Metadata Generation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Generation Started",
                border_style="cyan",
            )
        )

    # Use existing generate functionality
    try:
        exit_code = original_generate(
            project_path=package_path,
            output_dir=output_dir,
            verbose=miri_ctx.verbose,
            quiet=miri_ctx.quiet,
        )
        success = exit_code == 0

        if not miri_ctx.quiet:
            if success:
                console.print("✅ [green]Generation completed![/green]")
            else:
                console.print("❌ [red]Generation failed[/red]")

        if not success:
            ctx.exit(1)

    except Exception as e:
        console.print(f"❌ [red]Generation error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        ctx.exit(1)
