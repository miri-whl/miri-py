"""MIRI lint command implementation.

This module provides the 'miri lint' command for comprehensive validation
of Python packages and wheels against both standard WHL compliance and
MIRI Standard compliance.
"""

import json
import sys
from pathlib import Path
from typing import List, Optional

import rich_click as click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..constants.cli import CLI_COMMAND_LINT
from ..linter import MIRILinter
from ..linter.models.results import ComplianceLevel, LinterReport


@click.command(CLI_COMMAND_LINT)
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--detailed", is_flag=True, help="Show detailed validation results for each layer"
)
@click.option(
    "--focus",
    multiple=True,
    type=click.Choice(["standard", "miri", "quality", "practices"]),
    help="Focus on specific validation layers (can be used multiple times)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["console", "json"]),
    default="console",
    help="Output format for results",
)
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    help="Output file for reports (default: stdout)",
)
@click.option(
    "--ci", is_flag=True, help="CI/CD mode with exit codes and minimal output"
)
@click.option(
    "--fail-under",
    type=click.IntRange(0, 100),
    help="Minimum score required to pass (exit code 0)",
)
@click.option(
    "--no-external-tools",
    is_flag=True,
    help="Skip external tool integrations (faster but less comprehensive)",
)
@click.pass_context
def lint(
    ctx: click.Context,
    package_path: Path,
    detailed: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    fail_under: Optional[int],
    no_external_tools: bool,
) -> None:
    """Validate package compliance with MIRI Standard and best practices.

    Performs comprehensive validation of Python packages and wheels using
    a 4-layer validation system:

    \b
    1. Standard WHL Validation - Industry standard compliance
    2. MIRI Compliance Validation - MIRI Standard compliance
    3. SDK Quality Assessment - Comprehensive quality metrics
    4. Best Practices Validation - Industry best practices

    Examples:

    \b
    # Basic validation
    miri lint package.whl

    \b
    # Detailed validation with focus on MIRI compliance
    miri lint package.whl --detailed --focus=miri

    \b
    # CI/CD mode with minimum score requirement
    miri lint package.whl --ci --fail-under=80

    \b
    # Generate JSON report
    miri lint package.whl --format=json --output=report.json
    """
    console: Console = ctx.obj["CONSOLE"]

    try:
        # Initialize linter
        linter = MIRILinter()

        # Show progress in console mode
        if output_format == "console" and not ci:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                transient=True,
            ) as progress:
                task = progress.add_task("Validating package...", total=None)
                result = linter.validate(package_path)
        else:
            result = linter.validate(package_path)

        # Generate output
        if output_format == "console":
            _render_console_report(console, result, detailed, focus, ci)
        elif output_format == "json":
            _render_json_report(console, result, output)

        # Handle CI/CD mode exit codes
        if ci or fail_under is not None:
            exit_code = _determine_exit_code(result, fail_under)
            if exit_code != 0:
                sys.exit(exit_code)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        if ci:
            sys.exit(1)
        else:
            console.print("\n[yellow]Use --help for usage information[/yellow]")
            sys.exit(1)


def _render_console_report(
    console: Console,
    result: LinterReport,
    detailed: bool,
    focus: List[str],
    ci_mode: bool,
) -> None:
    """Render validation results to console.

    Args:
        console: Rich console instance
        result: Linter validation results
        detailed: Whether to show detailed results
        focus: Specific layers to focus on
        ci_mode: Whether in CI/CD mode
    """
    if ci_mode:
        # Minimal output for CI/CD
        console.print(
            f"MIRI Validation: {result.overall_score:.1f}/100 ({result.compliance_level})"
        )
        if result.total_errors > 0:
            console.print(f"Errors: {result.total_errors}")
        if result.total_warnings > 0:
            console.print(f"Warnings: {result.total_warnings}")
        return

    # Header
    console.print()
    console.print(
        Panel.fit(
            f"[bold]MIRI Package Validation Report[/bold]\n"
            f"📦 Package: {result.package_info.name} v{result.package_info.version}\n"
            f"🕒 Validated: {result.validation_timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            border_style="blue",
        )
    )

    # Overall score with visual indicator
    stars = "⭐" * (int(result.overall_score) // 20)
    compliance_color = _get_compliance_color(result.compliance_level)

    console.print()
    console.print(
        Panel.fit(
            f"[bold]OVERALL SCORE: {result.overall_score:.1f}/100 {stars}[/bold]\n"
            f"[{compliance_color}]Compliance Level: {result.compliance_level.upper()}[/{compliance_color}]",
            border_style=compliance_color,
        )
    )

    # Layer results
    if not focus or "standard" in focus:
        _render_layer_panel(
            console, "Standard WHL Compliance", result.standard_whl_result, detailed
        )

    if not focus or "miri" in focus:
        _render_layer_panel(
            console, "MIRI Standard Compliance", result.miri_compliance_result, detailed
        )

    if not focus or "quality" in focus:
        _render_layer_panel(
            console,
            "SDK Quality Assessment",
            result.quality_assessment_result,
            detailed,
        )

    if not focus or "practices" in focus:
        _render_layer_panel(
            console, "Best Practices", result.best_practices_result, detailed
        )

    # Improvement suggestions
    if result.improvement_suggestions:
        console.print()
        console.print(
            Panel(
                "\n".join(
                    f"• {suggestion}"
                    for suggestion in result.improvement_suggestions[:5]
                ),
                title="[bold]💡 Top Improvement Suggestions[/bold]",
                border_style="yellow",
            )
        )

    # Summary
    console.print()
    if result.is_valid:
        console.print("[green]✅ Package validation completed successfully![/green]")
    else:
        console.print(
            f"[red]❌ Package validation failed with {result.total_errors} errors[/red]"
        )


def _render_layer_panel(
    console: Console, title: str, layer_result, detailed: bool
) -> None:
    """Render a validation layer panel.

    Args:
        console: Rich console instance
        title: Layer title
        layer_result: Layer validation result
        detailed: Whether to show detailed information
    """
    # Status indicator
    status_icon = "✅" if layer_result.is_valid else "❌"
    score_color = (
        "green"
        if layer_result.score >= 75
        else "yellow" if layer_result.score >= 50 else "red"
    )

    content = f"{status_icon} [{score_color}]Score: {layer_result.score:.1f}/100[/{score_color}]"

    if detailed:
        if layer_result.errors:
            content += f"\n\n[red]Errors:[/red]"
            for error in layer_result.errors[:3]:  # Show top 3 errors
                content += f"\n  • {error}"

        if layer_result.warnings:
            content += f"\n\n[yellow]Warnings:[/yellow]"
            for warning in layer_result.warnings[:3]:  # Show top 3 warnings
                content += f"\n  • {warning}"

    console.print()
    console.print(
        Panel(content, title=f"[bold]{title}[/bold]", border_style=score_color)
    )


def _render_json_report(
    console: Console, result: LinterReport, output_path: Optional[Path]
) -> None:
    """Render validation results as JSON.

    Args:
        console: Rich console instance
        result: Linter validation results
        output_path: Optional output file path
    """
    # Convert result to JSON-serializable format
    report_data = result.dict()

    # Convert Path objects to strings for JSON serialization
    report_data["package_info"]["path"] = str(report_data["package_info"]["path"])

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2, default=str)
        console.print(f"[green]Report saved to {output_path}[/green]")
    else:
        console.print_json(data=report_data)


def _get_compliance_color(level: ComplianceLevel) -> str:
    """Get color for compliance level.

    Args:
        level: Compliance level

    Returns:
        Color name for Rich formatting
    """
    color_map = {
        ComplianceLevel.EXEMPLARY: "green",
        ComplianceLevel.ENHANCED: "bright_green",
        ComplianceLevel.STANDARD: "yellow",
        ComplianceLevel.BASIC: "orange3",
        ComplianceLevel.NONE: "red",
    }
    return color_map.get(level, "white")


def _determine_exit_code(result: LinterReport, fail_under: Optional[int]) -> int:
    """Determine appropriate exit code for CI/CD mode.

    Args:
        result: Linter validation results
        fail_under: Minimum score threshold

    Returns:
        Exit code (0 for success, non-zero for failure)
    """
    # Check fail-under threshold
    if fail_under is not None and result.overall_score < fail_under:
        return 1

    # Check for validation failures
    if not result.is_valid:
        return 1

    # Check for critical errors
    if result.total_errors > 0:
        return 1

    return 0
