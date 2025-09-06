"""MIRI lint command - Enhanced package validation and compliance checking."""

from pathlib import Path
from typing import Optional

import click
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ...linter.main import MIRILinter
from ...linter.models.results import ValidationResult


@click.command("lint")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--profile",
    "-p",
    type=click.Choice(["basic", "standard", "strict", "miri-full"]),
    default="standard",
    help="Validation profile to use",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output file for results (JSON format)",
)
@click.option(
    "--format",
    type=click.Choice(["rich", "json", "csv"]),
    default="rich",
    help="Output format",
)
@click.option(
    "--fail-on",
    type=click.Choice(["error", "warning", "info"]),
    default="error",
    help="Minimum severity level to fail on",
)
@click.option(
    "--show-suggestions",
    is_flag=True,
    default=True,
    help="Show improvement suggestions",
)
@click.option(
    "--external-tools",
    is_flag=True,
    help="Include external tool analysis (pylint, mypy, etc.)",
)
@click.pass_context
def lint(
    ctx: click.Context,
    package_path: Path,
    profile: str,
    output: Optional[Path],
    format: str,
    fail_on: str,
    show_suggestions: bool,
    external_tools: bool,
) -> bool:
    """🔍 Validate package MIRI compliance and code quality.

    Performs comprehensive validation of Python packages against MIRI standards,
    including metadata validation, code quality checks, and compliance assessment.

    \b
    Validation Layers:
        • MIRI Compliance - Standard compliance and metadata validation
        • Code Quality - Best practices and maintainability
        • External Tools - Integration with pylint, mypy, ruff, etc.
        • Wheel Structure - Package distribution validation
        • Documentation - API documentation and examples
        • Security - Basic security and vulnerability checks

    \b
    Examples:
        miri lint ./my-package                    # Standard validation
        miri lint ./pkg --profile strict         # Strict validation
        miri lint ./pkg --external-tools         # Include external tools
        miri lint ./pkg --output results.json    # Save results to file

    \b
    Profiles:
        basic      - Essential MIRI compliance only
        standard   - Recommended validation (default)
        strict     - Comprehensive validation with strict rules
        miri-full  - Complete MIRI validation with all layers
    """
    miri_ctx = ctx.obj
    console = miri_ctx.console

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"🔍 [bold cyan]MIRI Package Validation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]\n"
                f"Profile: [yellow]{profile}[/yellow]",
                title="Validation Started",
                border_style="cyan",
            )
        )

    # Initialize linter
    linter = MIRILinter()

    # Run validation with progress indicator
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        disable=miri_ctx.quiet,
    ) as progress:
        task = progress.add_task("Running validation...", total=None)

        try:
            # Configure linter options
            linter_options = {
                "profile": profile,
                "include_external_tools": external_tools,
                "fail_on_severity": fail_on,
            }

            # Run validation
            result = linter.lint_package(package_path, **linter_options)

            progress.update(task, description="✅ Validation complete")

        except Exception as e:
            progress.update(task, description="❌ Validation failed")
            console.print(f"❌ [red]Validation error: {e}[/red]")
            if miri_ctx.verbose:
                console.print_exception()
            return False

    # Display results based on format
    if format == "rich":
        display_rich_results(console, result, show_suggestions, miri_ctx.verbose)
    elif format == "json" or output:
        save_json_results(result, output or Path("miri-lint-results.json"))
        if not miri_ctx.quiet:
            console.print(f"✅ Results saved to: {output or 'miri-lint-results.json'}")
    elif format == "csv":
        save_csv_results(result, output or Path("miri-lint-results.csv"))
        if not miri_ctx.quiet:
            console.print(f"✅ Results saved to: {output or 'miri-lint-results.csv'}")

    # Determine exit status
    success = determine_success(result, fail_on)

    if not miri_ctx.quiet:
        if success:
            console.print("✅ [green]Validation passed![/green]")
        else:
            console.print("❌ [red]Validation failed - see issues above[/red]")

    return success


def display_rich_results(
    console, result: ValidationResult, show_suggestions: bool, verbose: bool
) -> None:
    """Display validation results using Rich formatting."""

    # Summary panel
    summary_text = (
        f"Overall Score: [bold green]{result.score:.1f}/100[/bold green]\n"
        f"Validation Status: {'✅ PASSED' if result.is_valid else '❌ FAILED'}\n"
        f"Issues Found: {len(result.errors)} errors, {len(result.warnings)} warnings"
    )

    console.print(
        Panel(
            summary_text,
            title="🎯 Validation Summary",
            border_style="green" if result.is_valid else "red",
        )
    )

    # Basic validation info (layer results not available in base ValidationResult)
    if hasattr(result, "layer_results") and result.layer_results:
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Layer", style="cyan", no_wrap=True)
        table.add_column("Score", style="white", justify="right")
        table.add_column("Status", style="white")
        table.add_column("Issues", style="dim")

        for layer_result in result.layer_results:
            status = "✅ PASS" if layer_result.is_valid else "❌ FAIL"
            issues = f"{len(layer_result.errors)}E, {len(layer_result.warnings)}W"

            table.add_row(
                getattr(layer_result, "validation_layer", "Unknown"),
                f"{layer_result.score:.1f}",
                status,
                issues,
            )

        console.print("\n")
        console.print(table)

    # Show errors and warnings
    if result.errors:
        console.print("\n[bold red]❌ Errors:[/bold red]")
        for error in result.errors:
            console.print(f"  • {error}")

    if result.warnings:
        console.print("\n[bold yellow]⚠️  Warnings:[/bold yellow]")
        for warning in result.warnings:
            console.print(f"  • {warning}")

    # Show suggestions if requested
    if show_suggestions and result.suggestions:
        console.print("\n[bold cyan]💡 Suggestions:[/bold cyan]")
        for suggestion in result.suggestions:
            console.print(f"  • {suggestion}")

    # Verbose output
    if verbose and hasattr(result, "detailed_results"):
        console.print("\n[bold]📋 Detailed Results:[/bold]")
        # Add detailed results display here
        pass


def save_json_results(result: ValidationResult, output_path: Path) -> None:
    """Save validation results to JSON file."""
    import json

    # Convert result to JSON-serializable format
    result_data = {
        "score": result.score,
        "is_valid": result.is_valid,
        "errors": result.errors,
        "warnings": result.warnings,
        "suggestions": result.suggestions,
        "metadata": result.metadata,
    }

    with output_path.open("w") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)


def save_csv_results(result: ValidationResult, output_path: Path) -> None:
    """Save validation results to CSV file."""
    import csv

    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Score", "Status", "Errors", "Warnings", "Suggestions"])

        # Main result
        writer.writerow(
            [
                f"{result.score:.1f}",
                "PASS" if result.is_valid else "FAIL",
                len(result.errors),
                len(result.warnings),
                len(result.suggestions),
            ]
        )


def determine_success(result: ValidationResult, fail_on: str) -> bool:
    """Determine if validation should be considered successful."""
    if fail_on == "error":
        return len(result.errors) == 0
    elif fail_on == "warning":
        return len(result.errors) == 0 and len(result.warnings) == 0
    elif fail_on == "info":
        return result.is_valid
    else:
        return result.is_valid
