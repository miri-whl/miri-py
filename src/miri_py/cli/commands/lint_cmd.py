"""MIRI lint command - Enhanced package validation and compliance checking."""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import click
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ...linter.main import MIRILinter
from ...linter.models.results import LinterReport


def _is_valid_package_path(package_path: Path) -> bool:
    """Check if the path is a valid package for linting.

    Args:
        package_path: Path to validate

    Returns:
        True if path is valid for linting
    """
    if package_path.is_file():
        # Must be a wheel file
        return package_path.suffix == ".whl"

    if package_path.is_dir():
        # Must contain pyproject.toml or setup.py
        return (package_path / "pyproject.toml").exists() or (
            package_path / "setup.py"
        ).exists()

    return False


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

    # Validate input path
    if not _is_valid_package_path(package_path):
        console.print("❌ [red]Invalid package path[/red]")
        console.print(f"Path: {package_path}")
        console.print("\n[yellow]Expected:[/yellow]")
        console.print("  • A .whl file")
        console.print("  • A directory containing pyproject.toml")
        console.print("  • A directory containing setup.py")
        console.print("\n[cyan]Examples:[/cyan]")
        console.print("  miri lint ./my-package.whl")
        console.print("  miri lint ./my-package-dir")
        return False

    # Get absolute path for clearer display
    abs_path = package_path.resolve()
    display_path = str(abs_path)

    # Truncate very long paths for display
    if len(display_path) > 60:
        display_path = "..." + display_path[-57:]

    if not miri_ctx.quiet:
        console.print(
            Panel(
                f"🔍 [bold cyan]MIRI Package Validation[/bold cyan]\n"
                f"Package: [green]{display_path}[/green]\n"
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

    ctx.exit(0 if success else 1)


def display_rich_results(
    console, result: LinterReport, show_suggestions: bool, verbose: bool
) -> None:
    """Display validation results using Rich formatting with detailed tables."""

    # Summary panel
    summary_text = (
        f"Overall Score: [bold green]{result.overall_score:.1f}/100[/bold green]\n"
        f"Validation Status: {'✅ PASSED' if result.is_valid else '❌ FAILED'}\n"
        f"Issues Found: {result.total_errors} errors, {result.total_warnings} warnings"
    )

    console.print(
        Panel(
            summary_text,
            title="🎯 Validation Summary",
            border_style="green" if result.is_valid else "red",
        )
    )

    # Collect all issues with metadata for detailed tables
    all_errors = []
    all_warnings = []

    # Helper function to extract issues with metadata
    def extract_issues(layer_result, layer_name: str) -> Tuple[List[Dict], List[Dict]]:
        """Collect a layer's errors and warnings as display rows.

        Args:
            layer_result: The layer's validation result object.
            layer_name: Display name for the layer column.

        Returns:
            (errors, warnings) row dicts for the Rich tables.
        """
        errors = []
        warnings = []

        for error in getattr(layer_result, "errors", []):
            errors.append(
                {
                    "message": error,
                    "tool_type": _get_tool_type(error, layer_name),
                    "source": _get_source(error, layer_name),
                    "reference": _get_reference(error, layer_name),
                }
            )

        for warning in getattr(layer_result, "warnings", []):
            warnings.append(
                {
                    "message": warning,
                    "tool_type": _get_tool_type(warning, layer_name),
                    "source": _get_source(warning, layer_name),
                    "reference": _get_reference(warning, layer_name),
                }
            )

        return errors, warnings

    # Extract issues from all layers
    if hasattr(result, "standard_whl_result"):
        errors, warnings = extract_issues(result.standard_whl_result, "Standard WHL")
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    if hasattr(result, "external_tools_result"):
        errors, warnings = extract_issues(
            result.external_tools_result, "External Tools"
        )
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    if hasattr(result, "miri_compliance_result"):
        errors, warnings = extract_issues(
            result.miri_compliance_result, "MIRI Compliance"
        )
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    if hasattr(result, "quality_assessment_result"):
        errors, warnings = extract_issues(
            result.quality_assessment_result, "Quality Assessment"
        )
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    if hasattr(result, "best_practices_result"):
        errors, warnings = extract_issues(
            result.best_practices_result, "Best Practices"
        )
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    if hasattr(result, "changelog_result"):
        errors, warnings = extract_issues(result.changelog_result, "Changelog")
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    # Display errors table
    if all_errors:
        console.print(f"\n❌ [bold red]{len(all_errors)} errors found[/bold red]")
        console.print("\n[bold red]🔥 ERRORS FOUND[/bold red]", justify="center")

        error_table = Table(
            show_header=True, header_style="bold red", expand=True, width=140
        )
        error_table.add_column("#", style="dim", width=2, justify="right")
        error_table.add_column("Tool", style="cyan", width=8)
        error_table.add_column("Source", style="yellow", width=12)
        error_table.add_column("Reference", style="blue", width=18)
        error_table.add_column(
            "Error Description", style="white", min_width=80, no_wrap=False
        )

        for i, error in enumerate(all_errors, 1):
            error_table.add_row(
                str(i),
                error["tool_type"],
                error["source"],
                error["reference"],
                error["message"],
            )

        console.print(error_table)

    # Display warnings table
    if all_warnings:
        console.print(
            f"\n⚠️  [bold yellow]{len(all_warnings)} warnings found[/bold yellow]"
        )
        console.print(
            "\n[bold yellow]⚠️  WARNINGS FOUND[/bold yellow]", justify="center"
        )

        warning_table = Table(
            show_header=True, header_style="bold yellow", expand=True, width=140
        )
        warning_table.add_column("#", style="dim", width=2, justify="right")
        warning_table.add_column("Tool", style="cyan", width=8)
        warning_table.add_column("Source", style="yellow", width=12)
        warning_table.add_column("Reference", style="blue", width=18)
        warning_table.add_column(
            "Warning Description", style="white", min_width=80, no_wrap=False
        )

        for i, warning in enumerate(all_warnings, 1):
            warning_table.add_row(
                str(i),
                warning["tool_type"],
                warning["source"],
                warning["reference"],
                warning["message"],
            )

        console.print(warning_table)

    # Display suggestions table
    if show_suggestions and result.suggestions:
        console.print(
            f"\n💡 [bold cyan]{len(result.suggestions)} suggestions available[/bold cyan]"
        )
        console.print(
            "\n[bold cyan]💡 IMPROVEMENT SUGGESTIONS[/bold cyan]", justify="center"
        )

        suggestion_table = Table(show_header=True, header_style="bold cyan")
        suggestion_table.add_column("#", style="dim", width=6, justify="right")
        suggestion_table.add_column("Priority", style="magenta", width=14)
        suggestion_table.add_column("Suggestion", style="white")

        for i, suggestion in enumerate(result.suggestions, 1):
            priority = _get_suggestion_priority(suggestion)
            suggestion_table.add_row(str(i), priority, suggestion)

        console.print(suggestion_table)


def _get_tool_type(message: str, layer_name: str) -> str:
    """Determine tool type from message and layer."""
    if "[MIRI-" in message or "[FILE-" in message or "[STRUCT-" in message:
        return "MIRI"
    elif "[PEP" in message:
        return "Standard"
    elif any(
        tool in message.lower()
        for tool in [
            "bandit",
            "safety",
            "mypy",
            "flake8",
            "black",
            "isort",
            "twine",
            "check-wheel",
            "pyroma",
        ]
    ):
        return "Third-party"
    elif layer_name == "Standard WHL":
        return "Standard"
    elif layer_name == "MIRI Compliance":
        return "MIRI"
    else:
        return "Third-party"


def _get_source(message: str, layer_name: str) -> str:
    """Extract source tool/rule from message."""
    if "[MIRI-" in message:
        # Extract MIRI rule ID
        import re

        match = re.search(r"\[MIRI-[A-Z]+-\d+\]", message)
        if match:
            return match.group(0).replace("[", "").replace("]", "")
    elif "[FILE-" in message or "[STRUCT-" in message:
        # Extract MIRI rule ID
        import re

        match = re.search(r"\[([A-Z]+-\d+)\]", message)
        if match:
            return f"MIRI {match.group(1)}"
    elif "[PEP" in message:
        # Extract PEP reference
        import re

        match = re.search(r"\[PEP(\d+)", message)
        if match:
            return f"PEP {match.group(1)}"
    elif "bandit" in message.lower():
        return "bandit"
    elif "safety" in message.lower():
        return "safety"
    elif "mypy" in message.lower():
        return "mypy"
    elif "check-wheel" in message.lower():
        return "check-wheel-contents"
    elif "twine" in message.lower():
        return "twine check"
    elif "pyroma" in message.lower():
        return "pyroma"
    elif layer_name == "Standard WHL":
        return "WHL Standard"
    elif layer_name == "Changelog":
        return "MIRI Changelog"
    else:
        return layer_name


def _get_reference(message: str, layer_name: str) -> str:
    """Get reference URL for the issue."""
    if "[MIRI-" in message or "[FILE-" in message or "[STRUCT-" in message:
        return "miri-standard.org/rules"
    elif "[PEP" in message:
        import re

        match = re.search(r"\[PEP(\d+)", message)
        if match:
            return f"peps.python.org/pep-{match.group(1).zfill(4)}"
        return "peps.python.org"
    elif "bandit" in message.lower():
        return "bandit.readthedocs.io"
    elif "safety" in message.lower():
        return "pyup.io/safety"
    elif "mypy" in message.lower():
        return "mypy.readthedocs.io"
    elif "check-wheel" in message.lower():
        return "peps.python.org/pep-0427"
    elif "twine" in message.lower():
        return "twine.readthedocs.io"
    elif "pyroma" in message.lower():
        return "github.com/regebro/pyroma"
    elif layer_name == "Standard WHL":
        return "peps.python.org/pep-0427"
    elif layer_name == "Changelog":
        return "miri-standard.org/changelog"
    else:
        return "miri-standard.org"


def _get_suggestion_priority(suggestion: str) -> str:
    """Determine priority level for suggestion."""
    if any(
        word in suggestion.lower()
        for word in ["critical", "missing", "required", "error"]
    ):
        return "CRITICAL"
    elif any(
        word in suggestion.lower() for word in ["important", "recommended", "should"]
    ):
        return "HIGH"
    elif any(word in suggestion.lower() for word in ["consider", "improve", "enhance"]):
        return "MEDIUM"
    else:
        return "LOW"


def save_json_results(result: LinterReport, output_path: Path) -> None:
    """Save validation results to JSON file."""
    import json

    # Convert result to JSON-serializable format
    result_data = {
        "score": result.overall_score,
        "is_valid": result.is_valid,
        "total_errors": result.total_errors,
        "total_warnings": result.total_warnings,
        "compliance_level": result.compliance_level.value,
        "timestamp": result.timestamp.isoformat(),
        "package_info": {
            "name": result.package_info.name,
            "version": result.package_info.version,
            "path": str(result.package_info.path),
            "package_type": result.package_info.package_type.value,
            "size_bytes": result.package_info.size_bytes,
        },
    }

    with output_path.open("w") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)


def save_csv_results(result: LinterReport, output_path: Path) -> None:
    """Save validation results to CSV file."""
    import csv

    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Score", "Status", "Errors", "Warnings", "Suggestions"])

        # Main result
        writer.writerow(
            [
                f"{result.overall_score:.1f}",
                "PASS" if result.is_valid else "FAIL",
                result.total_errors,
                result.total_warnings,
                0,  # TODO: Add total suggestions property to LinterReport
            ]
        )


def determine_success(result: LinterReport, fail_on: str) -> bool:
    """Determine if validation should be considered successful."""
    if fail_on == "error":
        return len(result.errors) == 0
    elif fail_on == "warning":
        return len(result.errors) == 0 and len(result.warnings) == 0
    elif fail_on == "info":
        return result.is_valid
    else:
        return result.is_valid
