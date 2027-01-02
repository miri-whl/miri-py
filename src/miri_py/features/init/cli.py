"""MIRI init command - Initialize MIRI in projects.

The work is `service.InitJob`: this module asks it to plan or run,
and renders what comes back.
"""

from pathlib import Path
from typing import Final

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import (
    emit_success,
    expected_version_option,
    json_output_option,
)

from ...core.service import ServiceError
from ...core.service_bridge import progress_sink, report_service_error
from .service import COMMAND_NAME, InitJob, InitPayload

# What to do once the project is set up. Both commands take a path and
# exit 2 without one, so the panel prints the argument.
NEXT_STEPS: Final[tuple[str, ...]] = (
    "Review generated files in your package directory",
    "[bold]miri validate .[/bold] - Check compliance",
    "[bold]miri generate .[/bold] - Create agent metadata",
    "Commit changes to version control",
)


@click.command(COMMAND_NAME)
@click.argument("package_path", type=click.Path(path_type=Path), default=".")
@click.option("--template", type=str, help="Project template to use")
@click.option("--force", is_flag=True, help="Overwrite existing files")
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would be created without creating anything.",
)
@expected_version_option
@json_output_option
@click.pass_context
def init(
    ctx: click.Context,
    package_path: Path,
    template: str,
    force: bool,
    dry_run: bool,
    expected_version: str,
) -> None:
    """🚀 Initialize MIRI in a Python project.

    Sets up MIRI configuration, metadata templates, and project
    structure for agent-friendly package development. `--dry-run` reports
    the same steps the run takes, after the same checks, so a preview
    cannot promise work the run would refuse.

    \b
    Examples:
        miri init                    # Initialize in current directory
        miri init ./new-project      # Initialize in specific directory
        miri init --dry-run          # Show what would be created
        miri init --template saas    # Use SAAS template
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                f"🚀 [bold cyan]MIRI Project Initialization[/bold cyan]\n"
                f"Path: [green]{package_path}[/green]\n"
                f"Template: [yellow]{template or 'default'}[/yellow]",
                title="Initialization Started",
                border_style="cyan",
            )
        )

    try:
        job = InitJob.prepare(
            package_path, template, force=force, expected_version=expected_version
        )
        if dry_run:
            payload = job.plan()
        else:
            with progress_sink(miri_ctx) as progress:
                payload = job.run(progress)
    except ServiceError as error:
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if miri_ctx.json_output:
        emit_success(payload)
        return
    if miri_ctx.quiet:
        return
    if dry_run:
        _show_plan(console, job, payload)
        return
    _show_done(console, payload)


def _show_plan(console: Console, job: InitJob, payload: InitPayload) -> None:
    """Print what a real run would do, having done nothing.

    Args:
        console: Where to print.
        job: The prepared job.
        payload: Its plan.
    """
    root = job.project_path
    console.print(f"\n[bold]Would set up[/bold] {job.package_name} in {root}")
    for entry in payload.planned:
        console.print(
            f"  [cyan]{entry.action.value:>10}[/cyan]  {entry.kind.value:<10} "
            f"{Path(entry.path).relative_to(root)}"
        )
    console.print(
        f"\n[dim]{len(payload.planned)} entry(s) planned. Nothing was created — "
        "re-run without --dry-run to apply.[/dim]"
    )


def _show_done(console: Console, payload: InitPayload) -> None:
    """Print the success panel, the next steps, and what was left alone.

    Args:
        console: Where to print.
        payload: What the run did.
    """
    console.print("\n[green]🎉 MIRI Standard initialized successfully![/green]")
    table = Table(show_header=False, box=None, padding=(0, 1))
    for number, step in enumerate(NEXT_STEPS, start=1):
        table.add_row(f"{number}.", step)
    console.print(Panel(table, title="[bold]Next Steps[/bold]", border_style="blue"))

    kept = payload.kept()
    if not kept:
        return
    console.print(
        f"\n[yellow]Left {len(kept)} existing file(s) untouched[/yellow] "
        "— use [bold]--force[/bold] to replace:"
    )
    for path in kept:
        console.print(f"  {path}")
