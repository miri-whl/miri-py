"""MIRI init command - Initialize MIRI in projects."""

from pathlib import Path

import click
from rich.panel import Panel


@click.command("init")
@click.argument("package_path", type=click.Path(path_type=Path), default=".")
@click.option("--template", type=str, help="Project template to use")
@click.option("--force", is_flag=True, help="Overwrite existing files")
@click.pass_context
def init(ctx: click.Context, package_path: Path, template: str, force: bool) -> None:
    """🚀 Initialize MIRI in a Python project.

    Sets up MIRI configuration, metadata templates, and project
    structure for agent-friendly package development.

    Examples:
        miri init                    # Initialize in current directory
        miri init ./new-project      # Initialize in specific directory
        miri init --template saas    # Use SAAS template
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"🚀 [bold cyan]MIRI Project Initialization[/bold cyan]\n"
                f"Path: [green]{package_path}[/green]\n"
                f"Template: [yellow]{template or 'default'}[/yellow]",
                title="Initialization Started",
                border_style="cyan",
            )
        )

    from ..init import init_command

    exit_code = init_command(
        template=template or "basic",
        force=force,
        verbose=miri_ctx.verbose,
        project_path=package_path.resolve(),
    )
    if exit_code != 0:
        ctx.exit(1)
