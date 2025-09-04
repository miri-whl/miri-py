#!/usr/bin/env python3
"""
Main CLI entry point for miri-py

Provides the main command-line interface for MIRI Standard operations.
"""

import subprocess
import sys
from pathlib import Path
from typing import Optional

import click
import rich_click as rich_click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_py.constants.cli import (
    CLI_COMPLIANCE_FULL,
    CLI_COMPLIANCE_MINIMAL,
    CLI_COMPLIANCE_PARTIAL,
    CLI_CONTEXT_CONSOLE,
    CLI_CONTEXT_QUIET,
    CLI_CONTEXT_VERBOSE,
    CLI_HELP_OPTION_NAMES,
    CLI_OPTION_QUIET,
    CLI_OPTION_VERBOSE,
    CLI_OUTPUT_JSON,
    CLI_OUTPUT_TEXT,
    CLI_PROG_NAME,
    CLI_PROG_NAME_FULL,
    CLI_SHORT_QUIET,
    CLI_SHORT_VERBOSE,
    CLI_TEMPLATE_ADVANCED,
    CLI_TEMPLATE_BASIC,
    CLI_TEMPLATE_SDK,
    CLI_VERSION,
    DEFAULT_COMPLIANCE_LEVEL,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_PORT,
    DEFAULT_TEMPLATE,
)

from ..core.generator import MetadataGenerator
from ..core.validator import MiriValidator
from .build import build_command
from .generate import generate_command
from .init import init_command
from .lint import lint
from .validate import validate_command

# Configure rich-click
rich_click.USE_RICH_MARKUP = True
rich_click.USE_MARKDOWN = True
rich_click.SHOW_ARGUMENTS = True
rich_click.GROUP_ARGUMENTS_OPTIONS = True
rich_click.SHOW_METAVARS_COLUMN = False
rich_click.APPEND_METAVARS_HELP = True

console = Console()


@click.group(
    name=CLI_PROG_NAME,
    help="🤖 **MIRI Standard CLI** - Tools for creating agent-friendly Python packages",
    epilog="""
**Examples:**

  `miri init`                    Initialize MIRI in existing project
  `miri validate`                Validate MIRI compliance
  `miri lint package.whl`        Comprehensive package validation
  `miri generate`                Generate agent metadata
  `miri check`                   Quick compliance check
  `miri build`                   Build with MIRI metadata

**Learn more:** https://miri-standard.org
    """,
    context_settings={"help_option_names": CLI_HELP_OPTION_NAMES},
)
@click.version_option(version=CLI_VERSION, prog_name=CLI_PROG_NAME_FULL)
@click.option(
    CLI_OPTION_VERBOSE, CLI_SHORT_VERBOSE, is_flag=True, help="Enable verbose output"
)
@click.option(
    CLI_OPTION_QUIET, CLI_SHORT_QUIET, is_flag=True, help="Suppress non-error output"
)
@click.pass_context
def cli(ctx: click.Context, verbose: bool, quiet: bool) -> None:
    """MIRI Standard CLI for Python packages."""
    # Ensure context object exists
    ctx.ensure_object(dict)

    # Store global options
    ctx.obj[CLI_CONTEXT_VERBOSE] = verbose
    ctx.obj[CLI_CONTEXT_QUIET] = quiet

    # Configure logging based on verbosity
    if quiet:
        import logging

        logging.getLogger().setLevel(logging.ERROR)
    elif verbose:
        import logging

        logging.getLogger().setLevel(logging.DEBUG)

    # Store console instance for commands
    ctx.obj[CLI_CONTEXT_CONSOLE] = console


# Add the lint command to the CLI group
cli.add_command(lint)

# Add the build command to the CLI group
cli.add_command(build_command)

# Add the validate-rules command to the CLI group
from .validate_rules import validate_rules

cli.add_command(validate_rules)


@cli.command()
@click.option(
    "--template",
    type=click.Choice([CLI_TEMPLATE_BASIC, CLI_TEMPLATE_ADVANCED, CLI_TEMPLATE_SDK]),
    default=DEFAULT_TEMPLATE,
    help="Project template to use",
    show_default=True,
)
@click.option("--force", is_flag=True, help="Overwrite existing MIRI configuration")
@click.option("--package-name", help="Package name (auto-detected if not provided)")
@click.option(
    "--compliance-level",
    type=click.Choice(
        [CLI_COMPLIANCE_MINIMAL, CLI_COMPLIANCE_PARTIAL, CLI_COMPLIANCE_FULL]
    ),
    default=DEFAULT_COMPLIANCE_LEVEL,
    help="Target compliance level",
    show_default=True,
)
@click.pass_context
def init(
    ctx: click.Context,
    template: str,
    force: bool,
    package_name: Optional[str],
    compliance_level: str,
) -> None:
    """🚀 Initialize MIRI Standard in existing project.

    This command sets up your Python project for MIRI compliance by:

    • Adding MIRI configuration to pyproject.toml
    • Creating required directory structure
    • Generating initial example files
    • Setting up discovery APIs
    """
    try:
        result = init_command(
            template=template,
            force=force,
            package_name=package_name,
            compliance_level=compliance_level,
            verbose=ctx.obj.get(CLI_CONTEXT_VERBOSE, False),
        )
        sys.exit(result)
    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option("--strict", is_flag=True, help="Use strict validation rules")
@click.option(
    "--output",
    type=click.Choice([CLI_OUTPUT_TEXT, CLI_OUTPUT_JSON]),
    default=DEFAULT_OUTPUT_FORMAT,
    help="Output format",
    show_default=True,
)
@click.option(
    "--fix-auto", is_flag=True, help="Automatically fix issues where possible"
)
@click.option("--metadata-only", is_flag=True, help="Validate metadata files only")
@click.option("--schemas-only", is_flag=True, help="Validate JSON schemas only")
@click.option("--examples-only", is_flag=True, help="Validate examples only")
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.pass_context
def validate(
    ctx: click.Context,
    strict: bool,
    output: str,
    fix_auto: bool,
    metadata_only: bool,
    schemas_only: bool,
    examples_only: bool,
    project_path: Path,
) -> None:
    """✅ Validate MIRI Standard compliance.

    Performs comprehensive validation of your project including:

    • Directory structure validation
    • Metadata file validation
    • Schema compliance checking
    • Example code validation
    • Configuration validation
    """
    try:
        result = validate_command(
            strict=strict,
            output=output,
            fix_auto=fix_auto,
            metadata_only=metadata_only,
            schemas_only=schemas_only,
            examples_only=examples_only,
            project_path=project_path,
            verbose=ctx.obj.get(CLI_CONTEXT_VERBOSE, False),
            quiet=ctx.obj.get(CLI_CONTEXT_QUIET, False),
        )
        sys.exit(result)
    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option("--force", is_flag=True, help="Overwrite existing metadata files")
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    help="Custom output directory for metadata",
)
@click.option("--manifest-only", is_flag=True, help="Generate SDK manifest only")
@click.option("--patterns-only", is_flag=True, help="Generate usage patterns only")
@click.option("--examples-index", is_flag=True, help="Generate examples index only")
@click.option("--from-tests", is_flag=True, help="Extract patterns from test files")
@click.option(
    "--include-api-graph", is_flag=True, help="Generate API relationship graph"
)
@click.option("--analyze-complexity", is_flag=True, help="Include complexity analysis")
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.pass_context
def generate(
    ctx: click.Context,
    force: bool,
    output_dir: Optional[Path],
    manifest_only: bool,
    patterns_only: bool,
    examples_index: bool,
    from_tests: bool,
    include_api_graph: bool,
    analyze_complexity: bool,
    project_path: Path,
) -> None:
    """⚡ Generate agent metadata from source code.

    Automatically generates MIRI-compliant metadata including:

    • SDK manifest with API signatures
    • Usage patterns from examples
    • Examples index for discovery
    • API relationship graphs (optional)
    """
    try:
        result = generate_command(
            force=force,
            output_dir=output_dir,
            manifest_only=manifest_only,
            patterns_only=patterns_only,
            examples_index=examples_index,
            from_tests=from_tests,
            include_api_graph=include_api_graph,
            analyze_complexity=analyze_complexity,
            project_path=project_path,
            verbose=ctx.obj.get(CLI_CONTEXT_VERBOSE, False),
            quiet=ctx.obj.get(CLI_CONTEXT_QUIET, False),
        )
        sys.exit(result)
    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option("--summary", is_flag=True, help="Show summary only")
@click.option("--ci", is_flag=True, help="CI-friendly output format")
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.pass_context
def check(ctx: click.Context, summary: bool, ci: bool, project_path: Path) -> None:
    """🔍 Quick compliance check.

    Performs a fast compliance check suitable for CI/CD pipelines.
    Returns appropriate exit codes for automation.
    """
    try:
        validator = MiriValidator()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Checking MIRI compliance...", total=None)
            result = validator.quick_check(project_path)

        if ci:
            # CI-friendly output
            if result.is_compliant:
                console.print("PASS")
                sys.exit(0)
            else:
                console.print("FAIL")
                for error in result.errors:
                    console.print(f"ERROR: {error}")
                sys.exit(1)
        elif summary:
            # Summary output
            table = Table(show_header=False, box=None)
            table.add_row(
                "Compliance Level:", f"[bold]{result.compliance_level}[/bold]"
            )
            table.add_row(
                "Errors:",
                (
                    f"[red]{len(result.errors)}[/red]"
                    if result.errors
                    else "[green]0[/green]"
                ),
            )
            table.add_row(
                "Warnings:",
                (
                    f"[yellow]{len(result.warnings)}[/yellow]"
                    if result.warnings
                    else "[green]0[/green]"
                ),
            )
            console.print(table)
            sys.exit(0 if result.is_compliant else 1)
        else:
            # Full output with Rich formatting
            status_color = "green" if result.is_compliant else "red"
            status_icon = "✅" if result.is_compliant else "❌"
            status_text = "COMPLIANT" if result.is_compliant else "NON-COMPLIANT"

            console.print(
                Panel(
                    f"{status_icon} [bold {status_color}]{status_text}[/bold {status_color}]\n"
                    f"Compliance Level: [bold]{result.compliance_level}[/bold]",
                    title="[bold]MIRI Compliance Check[/bold]",
                    border_style=status_color,
                )
            )

            if result.errors:
                console.print(f"\n[bold red]Errors ({len(result.errors)}):[/bold red]")
                for i, error in enumerate(result.errors, 1):
                    console.print(f"  {i}. [red]✗[/red] {error}")

            if result.warnings:
                console.print(
                    f"\n[bold yellow]Warnings ({len(result.warnings)}):[/bold yellow]"
                )
                for i, warning in enumerate(result.warnings, 1):
                    console.print(f"  {i}. [yellow]⚠[/yellow] {warning}")

            if result.suggestions:
                console.print(
                    f"\n[bold blue]Suggestions ({len(result.suggestions)}):[/bold blue]"
                )
                for i, suggestion in enumerate(result.suggestions, 1):
                    console.print(f"  {i}. [blue]💡[/blue] {suggestion}")

            sys.exit(0 if result.is_compliant else 1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option("--wheel-only", is_flag=True, help="Build wheel only")
@click.option("--validate-first", is_flag=True, help="Validate before building")
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.pass_context
def build(
    ctx: click.Context, wheel_only: bool, validate_first: bool, project_path: Path
) -> None:
    """🔨 Build package with MIRI metadata.

    Builds your package with automatically generated MIRI metadata.
    Optionally validates compliance before building.
    """

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            # Validate first if requested
            if validate_first:
                task = progress.add_task("Validating MIRI compliance...", total=None)
                validator = MiriValidator()
                result = validator.validate_project(project_path)

                if not result.is_compliant:
                    progress.stop()
                    console.print("[red]✗ Validation failed. Build aborted.[/red]")
                    for error in result.errors:
                        console.print(f"  [red]Error:[/red] {error}")
                    sys.exit(1)
                progress.update(task, description="✅ Validation passed")

            # Generate metadata
            task = progress.add_task("Generating MIRI metadata...", total=None)
            generator = MetadataGenerator(project_path)
            generator.generate_all_metadata()
            progress.update(task, description="✅ Metadata generated")

            # Build package
            task = progress.add_task("Building package...", total=None)
            if wheel_only:
                cmd = [sys.executable, "-m", "build", "--wheel"]
            else:
                cmd = [sys.executable, "-m", "build"]

            build_result = subprocess.run(
                cmd, cwd=project_path, capture_output=True, text=True
            )

            if build_result.returncode == 0:
                progress.update(task, description="✅ Build completed")
                progress.stop()
                console.print("[green]🎉 Build completed successfully![/green]")
                if build_result.stdout and not ctx.obj.get("quiet"):
                    console.print(build_result.stdout)
                sys.exit(0)
            else:
                progress.stop()
                console.print("[red]✗ Build failed[/red]")
                console.print(build_result.stderr)
                sys.exit(1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


@cli.command()
@click.option(
    "--port", type=int, default=DEFAULT_PORT, help="Port to serve on", show_default=True
)
@click.option("--watch", is_flag=True, help="Auto-reload on changes")
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.pass_context
def serve(ctx: click.Context, port: int, watch: bool, project_path: Path) -> None:
    """🌐 Serve metadata for development.

    Starts a development server to serve MIRI metadata for testing and debugging.
    Useful for developing agent integrations.
    """
    try:
        console.print(
            Panel(
                f"Starting MIRI metadata server on port [bold]{port}[/bold]\n"
                f"Project: [bold]{project_path}[/bold]\n"
                f"Auto-reload: [bold]{'enabled' if watch else 'disabled'}[/bold]",
                title="[bold]Development Server[/bold]",
                border_style="blue",
            )
        )

        # This would import and start the development server
        # For now, just show a placeholder
        console.print("[yellow]Development server not yet implemented[/yellow]")
        console.print("Install with: [bold]pip install miri-py[server][/bold]")
        sys.exit(1)

    except KeyboardInterrupt:
        console.print("\n[yellow]Server stopped by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        if ctx.obj.get(CLI_CONTEXT_VERBOSE):
            console.print_exception()
        else:
            console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)


def main() -> None:
    """Main entry point for the CLI."""
    try:
        cli()
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
