"""MIRI generate command - Generate MIRI metadata.

The work is `service.GenerateJob`: this module asks it to plan
or run, and renders what comes back.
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
from .service import (
    COMMAND_NAME,
    DocumentsOnDisk,
    GenerateJob,
    GeneratePayload,
)

NEXT_STEPS: Final[tuple[str, ...]] = (
    "Review generated metadata files",
    "[bold]miri validate[/bold] - Check compliance",
    "Commit the generated files to version control",
    "[bold]miri build[/bold] - Build with metadata",
)


@click.command(COMMAND_NAME)
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option("--template", type=str, help="Template to use for generation")
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    help="Output directory (default: the package's agent-metadata/)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would be written without writing anything.",
)
@expected_version_option
@json_output_option
@click.pass_context
def generate(
    ctx: click.Context,
    package_path: Path,
    template: str,
    output_dir: Path,
    dry_run: bool,
    expected_version: str,
) -> bool:
    """🛠️ Generate MIRI metadata for packages.

    Generates comprehensive MIRI metadata including manifests,
    usage patterns, and migration guides.

    With `--dry-run` it reports the plan the real run executes: the same
    plan object, so the preview cannot describe work the run does not do.

    Examples:
        miri generate ./my-package
        miri generate ./pkg --dry-run
        miri generate ./pkg --expected-version 0.2.0
        miri generate ./pkg --template saas
    """
    del template  # Accepted and unused; no template changes what is written.
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    human = not miri_ctx.quiet and not miri_ctx.json_output

    if human:
        console.print(
            Panel(
                f"🛠️ [bold cyan]MIRI Metadata Generation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]"
                + (
                    "\n[yellow]dry run — nothing will be written[/yellow]"
                    if dry_run
                    else ""
                ),
                title="Generation Started",
                border_style="cyan",
            )
        )

    try:
        job = GenerateJob.prepare(
            package_path, output_dir, expected_version=expected_version
        )
        if dry_run:
            payload = job.plan()
        else:
            with progress_sink(miri_ctx) as progress:
                payload = job.run(progress)
    except ServiceError as error:
        if human and error.details:
            _show_failure(console, DocumentsOnDisk.model_validate(error.details))
        report_service_error(miri_ctx, error, COMMAND_NAME)

    if miri_ctx.json_output:
        emit_success(payload)
        return True
    if not human:
        return True
    if dry_run:
        _show_plan(console, payload)
        return True
    _show_written(console, payload)
    _offer_discoverability(console, job.import_name())
    return True


def _show_plan(console: Console, payload: GeneratePayload) -> None:
    """Print the plan a real run would execute, having written nothing.

    Args:
        console: Where to print.
        payload: The plan.
    """
    console.print(f"\n[bold]Would write into[/bold] {payload.output_dir}")
    for entry in payload.planned:
        verb = "overwrite" if entry.is_overwrite() else entry.action.value
        console.print(
            f"  [cyan]{verb:>14}[/cyan]  {entry.name}  [dim]({entry.reason})[/dim]"
        )
    console.print(
        f"\n[dim]{len(payload.planned)} document(s) planned. Nothing was written "
        "— re-run without --dry-run to apply.[/dim]"
    )


def _results_table(written: list[str], failed: list[str]) -> Table:
    """One row per document the run touched.

    Args:
        written: The documents written.
        failed: The documents that failed.

    Returns:
        The table.
    """
    table = Table(title="Generation Results")
    table.add_column("File", style="bold")
    table.add_column("Status", justify="center")
    for name in written:
        table.add_row(name, "[green]✅ Generated[/green]")
    for name in failed:
        table.add_row(name, "[red]❌ Failed[/red]")
    return table


def _show_written(console: Console, payload: GeneratePayload) -> None:
    """Print the results and the next steps after a run that succeeded.

    Args:
        console: Where to print.
        payload: What the run wrote.
    """
    console.print(_results_table(payload.written, []))
    console.print(
        f"\n[green]🎉 All {len(payload.written)} metadata files generated "
        "successfully![/green]"
    )
    steps = Table(show_header=False, box=None, padding=(0, 1))
    for number, step in enumerate(NEXT_STEPS, start=1):
        steps.add_row(f"{number}.", step)
    console.print(Panel(steps, title="[bold]Next Steps[/bold]", border_style="blue"))
    console.print("✅ [green]Generation completed![/green]")


def _show_failure(console: Console, documents: DocumentsOnDisk) -> None:
    """Print which documents failed, and why the set must not ship.

    Args:
        console: Where to print.
        documents: What the run wrote and what it did not.
    """
    console.print(_results_table(documents.written, documents.failed))
    total = len(documents.written) + len(documents.failed)
    console.print(
        f"\n[yellow]⚠ {len(documents.written)}/{total} metadata files "
        "generated[/yellow]"
    )
    # Not the next steps: "commit" and "build" after a failure would ship
    # an incomplete set (miri-py #48 item 3).
    console.print(
        "\n[yellow]Fix the document(s) marked ❌ above and re-run "
        "`miri generate`. Do not commit or build until they "
        "generate: the wheel would ship without them.[/yellow]"
    )


def _offer_discoverability(console: Console, import_name: str) -> None:
    """Offer the one line that makes a wheel say it ships metadata.

    An agent reading a package looks at the package docstring first,
    then the wheel's metadata, then the README. None of them mentioned
    MIRI, so a reader who had not been told miri existed never ran
    `miri consume` at all and read the source as usual (reported as C5
    by a consuming agent).

    Offered rather than applied. The package docstring and the
    distribution's description are the publisher's own words, and
    editing them without being asked is not this command's business.

    Args:
        console: Where to write.
        import_name: The package's import name.
    """
    line = f"This package ships agent metadata: run `miri consume {import_name}`"
    console.print("\n[bold]Make it discoverable[/bold] [dim](optional, one line)[/dim]")
    console.print(
        "  An agent reads the package docstring and the distribution "
        "description before it finds\n  `agent-metadata/`. Neither mentions "
        "miri unless you say so. Add:",
        highlight=False,
    )
    console.print(f"\n    [cyan]{line}[/cyan]\n")
    console.print(
        f"  to [bold]{import_name}/__init__.py[/bold]'s module docstring, and "
        "to your long description\n  (the README your packaging metadata "
        "points at). Both travel in the wheel.",
        highlight=False,
    )
