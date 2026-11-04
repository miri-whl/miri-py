"""
Generate command implementation for miri-py CLI

Handles agent metadata generation from source code with Rich output.
"""

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..core.generator import MetadataGenerator, PlannedDocument

console = Console()


def generate_command(
    output_dir: Path | None = None,
    manifest_only: bool = False,
    patterns_only: bool = False,
    from_tests: bool = False,
    include_api_graph: bool = False,
    analyze_complexity: bool = False,
    project_path: Path = Path.cwd(),
    verbose: bool = False,
    quiet: bool = False,
) -> int:
    """Run agent metadata generation.

    Args:
        output_dir: Custom output directory for metadata
        manifest_only: Generate SDK manifest only
        patterns_only: Generate usage patterns only
        from_tests: Extract patterns from test files
        include_api_graph: Generate API relationship graph
        analyze_complexity: Include complexity analysis
        project_path: Path to project directory
        verbose: Enable verbose output
        quiet: Suppress non-error output

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    try:
        generator = MetadataGenerator(project_path=project_path, output_dir=output_dir)

        if not quiet:
            console.print(
                f"⚡ Generating MIRI metadata for: [bold]{project_path}[/bold]"
            )

            # Show generation options
            options_table = Table(show_header=False, box=None, padding=(0, 1))
            options_table.add_row(
                "Output directory:", f"[bold]{generator.output_dir}[/bold]"
            )
            options_table.add_row(
                "From tests:", f"[bold]{'Yes' if from_tests else 'No'}[/bold]"
            )
            options_table.add_row(
                "API graph:", f"[bold]{'Yes' if include_api_graph else 'No'}[/bold]"
            )
            options_table.add_row(
                "Complexity analysis:",
                f"[bold]{'Yes' if analyze_complexity else 'No'}[/bold]",
            )

            console.print(
                Panel(
                    options_table,
                    title="[bold]Generation Options[/bold]",
                    border_style="blue",
                )
            )

        # Determine what to generate
        if manifest_only:
            return _generate_manifest_only(generator, analyze_complexity, quiet)
        elif patterns_only:
            return _generate_patterns_only(
                generator, from_tests, analyze_complexity, quiet
            )
        else:
            return _generate_all_metadata(
                generator,
                from_tests,
                include_api_graph,
                analyze_complexity,
                quiet,
                verbose,
            )

    except Exception as e:
        console.print(f"[red]❌ Generation failed: {e}[/red]")
        if verbose:
            console.print_exception()
        return 1


def _generate_manifest_only(
    generator: MetadataGenerator, analyze_complexity: bool, quiet: bool
) -> int:
    """Generate SDK manifest only."""
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=quiet,
        ) as progress:
            task = progress.add_task("Generating SDK manifest...", total=None)
            generator.generate_sdk_manifest(include_complexity=analyze_complexity)
            progress.update(task, description="✅ SDK manifest generated")

        if not quiet:
            console.print("[green]✅ SDK manifest generated successfully![/green]")
            _show_next_steps()

        return 0

    except Exception as e:
        console.print(f"[red]❌ Failed to generate SDK manifest: {e}[/red]")
        return 1


def _generate_patterns_only(
    generator: MetadataGenerator,
    from_tests: bool,
    analyze_complexity: bool,
    quiet: bool,
) -> int:
    """Generate usage patterns only."""
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=quiet,
        ) as progress:
            task = progress.add_task("Generating usage patterns...", total=None)
            generator.generate_usage_patterns(
                from_tests=from_tests, include_complexity=analyze_complexity
            )
            progress.update(task, description="✅ Usage patterns generated")

        if not quiet:
            console.print("[green]✅ Usage patterns generated successfully![/green]")
            _show_next_steps()

        return 0

    except Exception as e:
        console.print(f"[red]❌ Failed to generate usage patterns: {e}[/red]")
        return 1


def _generate_all_metadata(
    generator: MetadataGenerator,
    from_tests: bool,
    include_api_graph: bool,
    analyze_complexity: bool,
    quiet: bool,
    verbose: bool,
) -> int:
    """Generate all metadata files.

    Drives `MetadataGenerator.generate_all_metadata`, which executes the
    plan `plan_metadata` produces — the same plan `--dry-run` reports.
    This function used to re-list the generation steps itself with its
    own progress bar, which is how it came to omit the agent README that
    the generator writes and a preview would have promised: two copies of
    a sequence diverge, and MIRI-CLI-039 fires on exactly that.

    Args:
        generator: The bound metadata generator.
        from_tests: Extract patterns from test files.
        include_api_graph: Generate the API relationship graph.
        analyze_complexity: Include complexity analysis.
        quiet: Suppress non-error output.
        verbose: Enable verbose output.

    Returns:
        Exit code (0 for success, 1 when any document failed).
    """
    try:
        plan = generator.plan_metadata(
            from_tests=from_tests,
            include_api_graph=include_api_graph,
            include_complexity=analyze_complexity,
        )
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            console=console,
            transient=quiet and not verbose,
            disable=quiet,
        ) as progress:
            task = progress.add_task("Generating metadata...", total=len(plan))
            results = generator.generate_all_metadata(
                from_tests=from_tests,
                include_api_graph=include_api_graph,
                include_complexity=analyze_complexity,
            )
            progress.update(task, completed=len(plan))

        succeeded = all(results.values())
        if not quiet:
            _show_results(plan, results)
            # Only on success. A failed run printed "❌ Failed",
            # "4/5 metadata files generated", and then "Commit the
            # generated files to version control" and "miri build" —
            # advice that would commit and ship an incomplete set
            # (miri-py #48 item 3). What a reader needs after a failure
            # is which document failed, which `_show_results` prints
            # directly above.
            if succeeded:
                _show_next_steps()
            else:
                console.print(
                    "\n[yellow]Fix the document(s) marked ❌ above and re-run "
                    "`miri generate`. Do not commit or build until they "
                    "generate: the wheel would ship without them.[/yellow]"
                )

        return 0 if succeeded else 1

    except Exception as e:
        console.print(f"[red]❌ Generation failed: {e}[/red]")
        return 1


def _show_results(plan: tuple[PlannedDocument, ...], results: dict[str, bool]) -> None:
    """Render what the run did, item by item.

    Args:
        plan: The planned documents this run executed.
        results: Per-document success, keyed by file name.
    """
    table = Table(title="Generation Results")
    table.add_column("File", style="bold")
    table.add_column("Status", justify="center")
    for entry in plan:
        succeeded = results.get(entry.name, False)
        table.add_row(
            entry.name,
            "[green]✅ Generated[/green]" if succeeded else "[red]❌ Failed[/red]",
        )
    console.print(table)

    written = sum(1 for value in results.values() if value)
    if written == len(plan):
        console.print(
            f"\n[green]🎉 All {len(plan)} metadata files generated "
            "successfully![/green]"
        )
    else:
        console.print(
            f"\n[yellow]⚠ {written}/{len(plan)} metadata files generated[/yellow]"
        )


def _show_next_steps() -> None:
    """Show next steps after generation."""
    steps_table = Table(show_header=False, box=None, padding=(0, 1))
    steps_table.add_row("1.", "Review generated metadata files")
    steps_table.add_row("2.", "[bold]miri validate[/bold] - Check compliance")
    steps_table.add_row("3.", "Commit the generated files to version control")
    steps_table.add_row("4.", "[bold]miri build[/bold] - Build with metadata")

    console.print(
        Panel(steps_table, title="[bold]Next Steps[/bold]", border_style="blue")
    )
