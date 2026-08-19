"""
Generate command implementation for miri-py CLI

Handles agent metadata generation from source code with Rich output.
"""

from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..core.generator import MetadataGenerator

console = Console()


def generate_command(
    force: bool = False,
    output_dir: Optional[Path] = None,
    manifest_only: bool = False,
    patterns_only: bool = False,
    examples_index: bool = False,
    from_tests: bool = False,
    include_api_graph: bool = False,
    analyze_complexity: bool = False,
    project_path: Path = Path.cwd(),
    verbose: bool = False,
    quiet: bool = False,
) -> int:
    """Run agent metadata generation.

    Args:
        force: Overwrite existing metadata files
        output_dir: Custom output directory for metadata
        manifest_only: Generate SDK manifest only
        patterns_only: Generate usage patterns only
        examples_index: Generate examples index only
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
        generator = MetadataGenerator(
            project_path=project_path, output_dir=output_dir, force=force
        )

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
                "Force overwrite:", f"[bold]{'Yes' if force else 'No'}[/bold]"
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
        elif examples_index:
            return _generate_examples_index_only(generator, quiet)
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


def _generate_examples_index_only(generator: MetadataGenerator, quiet: bool) -> int:
    """Generate examples index only."""
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=quiet,
        ) as progress:
            task = progress.add_task("Generating examples index...", total=None)
            generator.generate_examples_index()
            progress.update(task, description="✅ Examples index generated")

        if not quiet:
            console.print("[green]✅ Examples index generated successfully![/green]")
            _show_next_steps()

        return 0

    except Exception as e:
        console.print(f"[red]❌ Failed to generate examples index: {e}[/red]")
        return 1


def _generate_all_metadata(
    generator: MetadataGenerator,
    from_tests: bool,
    include_api_graph: bool,
    analyze_complexity: bool,
    quiet: bool,
    verbose: bool,
) -> int:
    """Generate all metadata files."""
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            console=console,
            transient=quiet and not verbose,
        ) as progress:
            # Calculate total tasks
            total_tasks = 3  # manifest, patterns, examples index
            if include_api_graph:
                total_tasks += 1

            main_task = progress.add_task("Generating metadata...", total=total_tasks)

            # Generate SDK manifest
            task = progress.add_task("SDK manifest...", total=None)
            try:
                generator.generate_sdk_manifest(include_complexity=analyze_complexity)
                progress.update(task, description="✅ SDK manifest")
                progress.advance(main_task)
            except Exception as e:
                progress.update(task, description="❌ SDK manifest failed")
                if verbose:
                    console.print(f"[red]SDK manifest error: {e}[/red]")

            # Generate usage patterns
            task = progress.add_task("Usage patterns...", total=None)
            try:
                generator.generate_usage_patterns(
                    from_tests=from_tests, include_complexity=analyze_complexity
                )
                progress.update(task, description="✅ Usage patterns")
                progress.advance(main_task)
            except Exception as e:
                progress.update(task, description="❌ Usage patterns failed")
                if verbose:
                    console.print(f"[red]Usage patterns error: {e}[/red]")

            # Generate examples index
            task = progress.add_task("Examples index...", total=None)
            try:
                generator.generate_examples_index()
                progress.update(task, description="✅ Examples index")
                progress.advance(main_task)
            except Exception as e:
                progress.update(task, description="❌ Examples index failed")
                if verbose:
                    console.print(f"[red]Examples index error: {e}[/red]")

            # Generate lifecycle metadata (required by the MIRI Standard)
            task = progress.add_task("Lifecycle metadata...", total=None)
            try:
                generator.generate_lifecycle()
                progress.update(task, description="✅ Lifecycle metadata")
                progress.advance(main_task)
            except Exception as e:
                progress.update(task, description="❌ Lifecycle metadata failed")
                if verbose:
                    console.print(f"[red]Lifecycle metadata error: {e}[/red]")

            # Generate package-level discovery APIs
            task = progress.add_task("Discovery APIs...", total=None)
            try:
                generator.generate_discovery_module()
                progress.update(task, description="✅ Discovery APIs")
                progress.advance(main_task)
            except Exception as e:
                progress.update(task, description="❌ Discovery APIs failed")
                if verbose:
                    console.print(f"[red]Discovery APIs error: {e}[/red]")

            # Generate API graph if requested
            if include_api_graph:
                task = progress.add_task("API graph...", total=None)
                try:
                    generator.generate_api_graph()
                    progress.update(task, description="✅ API graph")
                    progress.advance(main_task)
                except Exception as e:
                    progress.update(task, description="❌ API graph failed")
                    if verbose:
                        console.print(f"[red]API graph error: {e}[/red]")

        # Show results
        if not quiet:
            results_table = Table(title="Generation Results")
            results_table.add_column("File", style="bold")
            results_table.add_column("Status", justify="center")

            # Check which files were generated
            output_dir = generator.output_dir

            files_to_check = [
                ("sdk-manifest.json", "SDK Manifest"),
                ("usage-patterns.json", "Usage Patterns"),
                ("examples-index.json", "Examples Index"),
                ("lifecycle.json", "Lifecycle Metadata"),
                ("../_miri.py", "Discovery APIs"),
                ("README.md", "Agent README"),
            ]

            if include_api_graph:
                files_to_check.append(("api-graph.json", "API Graph"))

            success_count = 0
            for filename, display_name in files_to_check:
                file_path = output_dir / filename
                if file_path.exists():
                    results_table.add_row(display_name, "[green]✅ Generated[/green]")
                    success_count += 1
                else:
                    results_table.add_row(display_name, "[red]❌ Failed[/red]")

            console.print(results_table)

            if success_count == len(files_to_check):
                console.print(
                    f"\n[green]🎉 All {len(files_to_check)} metadata files "
                    f"generated successfully![/green]"
                )
            else:
                console.print(
                    f"\n[yellow]⚠ {success_count}/{len(files_to_check)} metadata "
                    f"files generated[/yellow]"
                )

            _show_next_steps()

        return 0

    except Exception as e:
        console.print(f"[red]❌ Generation failed: {e}[/red]")
        return 1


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
