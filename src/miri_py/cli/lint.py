"""MIRI lint command implementation.

This module provides the 'miri lint' command for comprehensive validation
of Python packages and wheels against both standard WHL compliance and
MIRI Standard compliance.
"""

import json
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

import rich_click as click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..constants.cli import CLI_COMMAND_LINT
from ..linter import MIRILinter
from ..linter.models.results import ComplianceLevel, LinterReport
from ..linter.reporting import EnhancedConsoleReporter


@click.command(CLI_COMMAND_LINT)
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--detailed", is_flag=True, help="Show detailed validation results for each layer"
)
@click.option(
    "--enhanced",
    is_flag=True,
    help="Use enhanced reporting with comprehensive violation breakdown",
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
    "--scoring-method",
    type=click.Choice(
        [
            "package_quality_strict",
            "package_quality_balanced",
            "package_quality_lenient",
            "weighted_linear",
            "exponential_decay",
            "tiered_penalty",
            "risk_weighted",
            "nist_compliance",
            "iso27001_audit",
            "devops_monitoring",
            "sre_dashboard",
            "financial_risk",
            "safety_critical",
        ]
    ),
    default="package_quality_balanced",
    help="Scoring method to use for calculating overall scores",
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
@click.option(
    "--wheel-mode",
    type=click.Choice(["auto", "skip", "download", "required"]),
    default="auto",
    help="Wheel discovery mode for installed packages",
)
@click.option(
    "--installed-only",
    is_flag=True,
    help="Skip wheel analysis entirely, focus on installed package",
)
@click.option(
    "--download-wheel",
    is_flag=True,
    help="Download wheel from PyPI if not found locally",
)
@click.option(
    "--wheel-cache-dir",
    type=click.Path(path_type=Path),
    help="Custom wheel cache directory (default: ~/.cache/miri-wheels)",
)
@click.option(
    "--batch",
    is_flag=True,
    help="Batch mode: validate multiple packages in directory",
)
@click.option(
    "--pattern",
    default="*",
    help="Pattern for package selection in batch mode (default: '*')",
)
@click.option(
    "--summary-only",
    is_flag=True,
    help="Show only summary statistics in batch mode",
)
@click.option(
    "--top",
    type=click.IntRange(1, 50),
    default=10,
    help="Number of top/bottom packages to show in batch summary (default: 10)",
)
@click.option(
    "--profile",
    type=click.Choice(
        [
            "basic-compliance",
            "wheel-standard-compliance",
            "miri-full-compliance",
            "agent-readiness",
        ]
    ),
    help="Use a predefined validation profile",
)
@click.option(
    "--categories",
    help="Comma-separated list of rule categories to include (e.g., 'wheel,files')",
)
@click.option(
    "--rules",
    help="Comma-separated list of specific rule codes to run (e.g., 'WHL-001')",
)
@click.option(
    "--severity",
    help="Comma-separated list of severity levels to include (e.g., 'critical,error')",
)
@click.option(
    "--tags",
    help="Comma-separated list of rule tags to include (e.g., 'pep427,miri,structure')",
)
@click.pass_context
def lint(
    ctx: click.Context,
    package_path: Path,
    detailed: bool,
    enhanced: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    scoring_method: str,
    fail_under: Optional[int],
    no_external_tools: bool,
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Optional[Path],
    batch: bool,
    pattern: str,
    summary_only: bool,
    top: int,
    profile: Optional[str],
    categories: Optional[str],
    rules: Optional[str],
    severity: Optional[str],
    tags: Optional[str],
) -> None:
    """Validate package compliance with MIRI Standard and best practices.

    Performs comprehensive validation of Python packages and wheels using
    a configurable rule-based validation system with 4 validation layers:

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

    \b
    # Batch validation of all packages in site-packages
    miri lint .venv/lib/python3.13/site-packages --batch

    \b
    # Batch validation with pattern matching and summary
    miri lint .venv/lib/python3.13/site-packages --batch --pattern="click*" --summary-only

    \b
    # Batch validation showing top 5 performers
    miri lint packages/ --batch --top=5

    \b
    # NEW: Rule-based validation with profiles
    miri lint package.whl --profile=wheel-standard-compliance
    miri lint package.whl --profile=miri-full-compliance

    \b
    # NEW: Filter by rule categories
    miri lint package.whl --categories=wheel,files,miri_metadata

    \b
    # NEW: Run specific rules only
    miri lint package.whl --rules=WHL-001,MIRI-001,FILE-001

    \b
    # NEW: Filter by severity levels
    miri lint package.whl --severity=critical,error

    \b
    # NEW: Filter by tags
    miri lint package.whl --tags=pep427,miri,structure

    \b
    # NEW: Combine multiple filters
    miri lint package.whl --categories=wheel --severity=error --tags=pep427
    """
    # Suppress SyntaxWarnings from third-party packages during analysis
    warnings.filterwarnings("ignore", category=SyntaxWarning)

    console: Console = ctx.obj["CONSOLE"]

    try:
        # Initialize linter
        linter = MIRILinter()

        # Handle batch mode
        if batch:
            if not package_path.is_dir():
                console.print("[red]✗ Batch mode requires a directory path[/red]")
                sys.exit(1)

            _handle_batch_validation(
                console,
                linter,
                package_path,
                pattern,
                summary_only,
                top,
                detailed,
                focus,
                output_format,
                output,
                ci,
                scoring_method,
                fail_under,
                profile,
                categories,
                rules,
                severity,
                tags,
            )
        else:
            # Single package validation
            _handle_single_validation(
                console,
                linter,
                package_path,
                detailed,
                enhanced,
                focus,
                output_format,
                output,
                ci,
                scoring_method,
                fail_under,
                wheel_mode,
                installed_only,
                download_wheel,
                wheel_cache_dir,
                profile,
                categories,
                rules,
                severity,
                tags,
            )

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

    # Build header content with wheel discovery info
    header_content = (
        f"[bold]MIRI Package Validation Report[/bold]\n"
        f"📦 Package: {result.package_info.name} v{result.package_info.version}\n"
        f"🕒 Validated: {result.validation_timestamp.strftime('%Y-%m-%d %H:%M:%S')}"
    )

    # Add wheel discovery information if available
    wheel_discovery = result.standard_whl_result.wheel_discovery_result
    wheel_source = result.standard_whl_result.wheel_source

    if wheel_discovery and wheel_discovery.get("wheel_path"):
        wheel_path = wheel_discovery.get("wheel_path")
        if wheel_source:
            header_content += (
                f"\n📁 Wheel: [dim]{wheel_path}[/dim] ([cyan]{wheel_source}[/cyan])"
            )
        else:
            header_content += f"\n📁 Wheel: [dim]{wheel_path}[/dim]"

    # Check for dist-info status (RED FLAG detection)
    if wheel_discovery and wheel_discovery.get("dist_info_missing"):
        header_content += (
            "\n🚨 [red bold]RED FLAG: Missing .dist-info directory[/red bold]"
        )
    elif wheel_discovery and wheel_discovery.get("dist_info_path"):
        dist_info_path = wheel_discovery.get("dist_info_path")
        header_content += f"\n🗂️  Dist-Info: [dim]{dist_info_path}[/dim]"

    console.print(
        Panel.fit(
            header_content,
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
        else "yellow"
        if layer_result.score >= 50
        else "red"
    )

    content = f"{status_icon} [{score_color}]Score: {layer_result.score:.1f}/100[/{score_color}]"

    if detailed:
        if layer_result.errors:
            content += "\n\n[red]Errors:[/red]"
            for error in layer_result.errors[:3]:  # Show top 3 errors
                content += f"\n  • {error}"

        if layer_result.warnings:
            content += "\n\n[yellow]Warnings:[/yellow]"
            for warning in layer_result.warnings[:3]:  # Show top 3 warnings
                content += f"\n  • {warning}"

        # Show integration results for Standard WHL layer
        if title == "Standard WHL Compliance" and hasattr(
            layer_result, "check_wheel_contents_result"
        ):
            integration_content = _render_integration_results(layer_result)
            if integration_content:
                content += f"\n\n{integration_content}"

    console.print()
    console.print(
        Panel(content, title=f"[bold]{title}[/bold]", border_style=score_color)
    )


def _render_integration_results(layer_result) -> str:
    """Render integration tool results for Standard WHL layer.

    Args:
        layer_result: StandardWHLResult with integration tool results

    Returns:
        Formatted string with integration results
    """
    content_parts = []

    # Integration tools to check
    integrations = [
        ("check-wheel-contents", layer_result.check_wheel_contents_result, "🔍"),
        ("twine check", layer_result.twine_check_result, "📦"),
        ("pydistcheck", layer_result.pydistcheck_result, "🔎"),
        ("pyroma", layer_result.pyroma_result, "⭐"),
    ]

    content_parts.append("[bold]🔧 External Tool Results:[/bold]")
    content_parts.append("")

    # Show each tool's results in separate sections
    available_tools_count = 0
    passed_tools_count = 0

    for tool_name, result, icon in integrations:
        if result is not None:
            available_tools_count += 1

            # Check if tool is available or not
            available = result.get("available", True)
            passed = result.get("passed", False)

            if available is False:
                # Tool not available (e.g., for installed packages)
                status_icon = "⚠️"
                status_color = "yellow"
                content_parts.append(
                    f"[bold]{icon} {tool_name}:[/bold] [{status_color}]{status_icon} Not Available[/{status_color}]"
                )

                # Show reason and suggestion
                reason = result.get("reason", "Tool not available")
                suggestion = result.get("suggestion", "")
                content_parts.append(f"  • {reason}")
                if suggestion:
                    content_parts.append(f"  • 💡 {suggestion}")

            elif passed is None:
                # Tool available but not run (shouldn't happen normally)
                status_icon = "❓"
                status_color = "dim"
                content_parts.append(
                    f"[bold]{icon} {tool_name}:[/bold] [{status_color}]{status_icon} Not Run[/{status_color}]"
                )

            else:
                # Normal tool result
                status_icon = "✅" if passed else "❌"
                status_color = "green" if passed else "red"
                status_text = "PASSED" if passed else "FAILED"

                content_parts.append(
                    f"[bold]{icon} {tool_name}:[/bold] [{status_color}]{status_icon} {status_text}[/{status_color}]"
                )

                if passed:
                    passed_tools_count += 1

                # Add issues if any
                issues = result.get("issues", [])
                if issues and available is not False:
                    # Show first 3 issues for each tool
                    for issue in issues[:3]:
                        content_parts.append(f"  • {issue}")
                    if len(issues) > 3:
                        content_parts.append(
                            f"  • ... and {len(issues) - 3} more issues"
                        )
                elif passed and not issues:
                    # Show success message for passed tools
                    content_parts.append("  • No issues found")

            content_parts.append("")  # Add spacing between tools

    # Show missing tools
    missing_tools = []
    tool_installs = {
        "check-wheel-contents": "pip install check-wheel-contents",
        "twine check": "pip install twine",
        "pydistcheck": "pip install pydistcheck",
        "pyroma": "pip install pyroma",
    }

    for tool_name, result, icon in integrations:
        if result is None:
            install_cmd = tool_installs.get(tool_name, f"pip install {tool_name}")
            missing_tools.append(f"  {icon} {tool_name}: [dim]{install_cmd}[/dim]")

    if missing_tools:
        content_parts.append("[bold]📥 Missing Tools (install for more checks):[/bold]")
        content_parts.extend(missing_tools)
        content_parts.append("")

    # Summary
    if available_tools_count > 0:
        summary_color = (
            "green"
            if passed_tools_count == available_tools_count
            else "yellow"
            if passed_tools_count > 0
            else "red"
        )
        content_parts.append(
            f"[bold]Summary:[/bold] [{summary_color}]{passed_tools_count}/{available_tools_count} tools passed[/{summary_color}]"
        )
    else:
        # No tools available at all
        content_parts.append(
            "[yellow]⚠️  No external validation tools available[/yellow]"
        )
        content_parts.append("[dim]Install tools for enhanced validation:[/dim]")
        content_parts.append(
            "  pip install twine pyroma pydistcheck check-wheel-contents"
        )

    return "\n".join(content_parts)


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
    report_data = result.model_dump()

    # Convert Path objects to strings for JSON serialization
    report_data["package_info"]["path"] = str(report_data["package_info"]["path"])

    # Convert datetime to string for JSON serialization
    if "timestamp" in report_data:
        report_data["timestamp"] = str(report_data["timestamp"])

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2, default=str)
        console.print(f"[green]Report saved to {output_path}[/green]")
    else:
        # For console output, convert to JSON string first to handle datetime serialization
        json_str = json.dumps(report_data, indent=2, default=str)
        print(json_str)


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


def _handle_single_validation(
    console: Console,
    linter: MIRILinter,
    package_path: Path,
    detailed: bool,
    enhanced: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    scoring_method: str,
    fail_under: Optional[int],
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Optional[Path],
) -> None:
    """Handle single package validation."""
    # Show progress in console mode
    if output_format == "console" and not ci:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Validating package...", total=None)
            result = linter.validate(
                package_path,
                scoring_method=scoring_method,
                wheel_mode=wheel_mode if not installed_only else "skip",
                download_wheel=download_wheel,
                wheel_cache_dir=wheel_cache_dir,
            )
    else:
        result = linter.validate(
            package_path,
            scoring_method=scoring_method,
            wheel_mode=wheel_mode if not installed_only else "skip",
            download_wheel=download_wheel,
            wheel_cache_dir=wheel_cache_dir,
        )

    # Generate output
    if output_format == "console":
        if enhanced:
            # Use enhanced reporting
            enhanced_reporter = EnhancedConsoleReporter(console)
            enhanced_reporter.render_detailed_report(
                result,
                show_all_violations=True,
                show_category_breakdown=True,
                show_pep_breakdown=True,
            )
        else:
            # Use standard reporting
            _render_console_report(console, result, detailed, focus, ci)
    elif output_format == "json":
        _render_json_report(console, result, output)

    # Handle CI/CD mode exit codes
    if ci or fail_under is not None:
        exit_code = _determine_exit_code(result, fail_under)
        if exit_code != 0:
            sys.exit(exit_code)


def _handle_batch_validation(
    console: Console,
    linter: MIRILinter,
    directory_path: Path,
    pattern: str,
    summary_only: bool,
    top: int,
    detailed: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    scoring_method: str,
    fail_under: Optional[int],
) -> None:
    """Handle batch validation of multiple packages."""
    try:
        # Run batch validation with progress
        if output_format == "console" and not ci:
            console.print(f"[blue]🔍 Discovering packages in {directory_path}[/blue]")

        reports = linter.validate_batch(directory_path, pattern, scoring_method)

        if not reports:
            console.print("[yellow]⚠️ No packages found to validate[/yellow]")
            return

        # Generate output based on format
        if output_format == "console":
            _render_batch_console_report(
                console, reports, summary_only, top, detailed, focus, ci
            )
        elif output_format == "json":
            _render_batch_json_report(console, reports, output)

        # Handle CI/CD mode exit codes for batch
        if ci or fail_under is not None:
            exit_code = _determine_batch_exit_code(reports, fail_under)
            if exit_code != 0:
                sys.exit(exit_code)

    except ValueError as e:
        console.print(f"[red]✗ {e}[/red]")
        sys.exit(1)


def _render_batch_console_report(
    console: Console,
    reports: List[LinterReport],
    summary_only: bool,
    top: int,
    detailed: bool,
    focus: List[str],
    ci: bool,
) -> None:
    """Render batch validation results to console."""
    # Calculate summary statistics
    stats = _calculate_batch_stats(reports)

    if not ci:
        # Title
        console.print(
            Panel.fit(
                f"[bold blue]📦 Batch Validation Results ({len(reports)} packages)[/bold blue]",
                border_style="blue",
            )
        )

    # Summary Statistics
    if not ci:
        console.print("\n[bold green]📊 Summary Statistics[/bold green]")

    summary_table = Table(show_header=True, header_style="bold magenta")
    summary_table.add_column("Metric", style="cyan")
    summary_table.add_column("Value", style="green")

    summary_table.add_row("Total Packages", str(stats["total_packages"]))
    summary_table.add_row("Average Score", f"{stats['average_score']:.1f}/100")
    summary_table.add_row(
        "Score Range", f"{stats['min_score']:.1f} - {stats['max_score']:.1f}"
    )

    console.print(summary_table)

    # Compliance Levels
    if not ci and not summary_only:
        console.print("\n[bold green]🎯 Compliance Levels[/bold green]")

        compliance_table = Table(show_header=True, header_style="bold magenta")
        compliance_table.add_column("Level", style="cyan")
        compliance_table.add_column("Count", style="green")
        compliance_table.add_column("Percentage", style="yellow")

        total = stats["total_packages"]
        for level, count in stats["compliance_levels"].items():
            percentage = (count / total * 100) if total > 0 else 0
            compliance_table.add_row(level.title(), str(count), f"{percentage:.1f}%")

        console.print(compliance_table)

    # Top Performers
    if not summary_only:
        console.print(
            f"\n[bold green]🏆 Top {min(top, len(reports))} Performers[/bold green]"
        )

        top_table = Table(
            show_header=True, header_style="bold magenta", show_lines=True
        )
        top_table.add_column("Package", style="cyan")
        top_table.add_column("Score", style="green")
        top_table.add_column("Compliance", style="yellow")

        top_reports = sorted(reports, key=lambda r: r.overall_score, reverse=True)[:top]
        for report in top_reports:
            top_table.add_row(
                report.package_info.name,
                f"{report.overall_score:.1f}/100",
                report.compliance_level.value.title(),
            )

        console.print(top_table)

        # Bottom Performers
        console.print(
            f"\n[bold yellow]⚠️ Bottom {min(top, len(reports))} Performers[/bold yellow]"
        )

        bottom_table = Table(
            show_header=True, header_style="bold magenta", show_lines=True
        )
        bottom_table.add_column("Package", style="cyan")
        bottom_table.add_column("Score", style="red")
        bottom_table.add_column("Issues", style="yellow")

        bottom_reports = sorted(reports, key=lambda r: r.overall_score)[:top]
        for report in bottom_reports:
            # Count total violations by severity
            total_errors = (
                len(report.standard_whl_result.errors)
                + len(report.miri_compliance_result.errors)
                + len(report.quality_assessment_result.errors)
                + len(report.best_practices_result.errors)
            )
            total_warnings = (
                len(report.standard_whl_result.warnings)
                + len(report.miri_compliance_result.warnings)
                + len(report.quality_assessment_result.warnings)
                + len(report.best_practices_result.warnings)
            )

            # Create violation count summary
            violation_summary = []
            if total_errors > 0:
                violation_summary.append(f"{total_errors} ERRORS")
            if total_warnings > 0:
                violation_summary.append(f"{total_warnings} WARNINGS")

            summary_line = (
                ", ".join(violation_summary) if violation_summary else "No violations"
            )

            # Get the most significant issues across all layers (up to 4)
            all_issues = []

            # Collect errors first (highest priority)
            if report.standard_whl_result.errors and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"STD: {err}"
                        for err in report.standard_whl_result.errors[:remaining]
                    ]
                )
            if report.miri_compliance_result.errors and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"MIRI: {err}"
                        for err in report.miri_compliance_result.errors[:remaining]
                    ]
                )
            if report.quality_assessment_result.errors and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"QUAL: {err}"
                        for err in report.quality_assessment_result.errors[:remaining]
                    ]
                )
            if report.best_practices_result.errors and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"PRAC: {err}"
                        for err in report.best_practices_result.errors[:remaining]
                    ]
                )

            # Then warnings if space remaining
            if report.standard_whl_result.warnings and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"STD: {warn}"
                        for warn in report.standard_whl_result.warnings[:remaining]
                    ]
                )
            if report.miri_compliance_result.warnings and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"MIRI: {warn}"
                        for warn in report.miri_compliance_result.warnings[:remaining]
                    ]
                )
            if report.quality_assessment_result.warnings and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"QUAL: {warn}"
                        for warn in report.quality_assessment_result.warnings[
                            :remaining
                        ]
                    ]
                )
            if report.best_practices_result.warnings and len(all_issues) < 4:
                remaining = 4 - len(all_issues)
                all_issues.extend(
                    [
                        f"PRAC: {warn}"
                        for warn in report.best_practices_result.warnings[:remaining]
                    ]
                )

            # Format output with summary line first, then issues
            output_lines = [f"[bold]{summary_line}[/bold]"]

            if all_issues:
                bullet_issues = [f"• {issue}" for issue in all_issues[:4]]
                output_lines.extend(bullet_issues)
                if total_errors + total_warnings > 4:
                    remaining_count = (total_errors + total_warnings) - 4
                    output_lines.append(f"• (+{remaining_count} more issues)")

            issues_text = "\n".join(output_lines)

            bottom_table.add_row(
                report.package_info.name,
                f"{report.overall_score:.1f}/100",
                issues_text,
            )

        console.print(bottom_table)


def _render_batch_json_report(
    console: Console, reports: List[LinterReport], output: Optional[Path]
) -> None:
    """Render batch validation results as JSON."""
    batch_data = {
        "summary": _calculate_batch_stats(reports),
        "reports": [_report_to_dict(report) for report in reports],
    }

    json_output = json.dumps(batch_data, indent=2, default=str)

    if output:
        output.write_text(json_output)
        console.print(f"[green]✓ Batch report saved to {output}[/green]")
    else:
        console.print(json_output)


def _calculate_batch_stats(reports: List[LinterReport]) -> Dict[str, Any]:
    """Calculate summary statistics for batch validation."""
    if not reports:
        return {}

    scores = [r.overall_score for r in reports]
    compliance_levels = [r.compliance_level for r in reports]

    # Count by compliance level
    level_counts = {}
    for level in ComplianceLevel:
        level_counts[level.value] = sum(1 for cl in compliance_levels if cl == level)

    return {
        "total_packages": len(reports),
        "average_score": sum(scores) / len(scores),
        "min_score": min(scores),
        "max_score": max(scores),
        "compliance_levels": level_counts,
    }


def _determine_batch_exit_code(
    reports: List[LinterReport], fail_under: Optional[int]
) -> int:
    """Determine exit code for batch validation."""
    if not reports:
        return 1

    # Check fail-under threshold (average score)
    if fail_under is not None:
        avg_score = sum(r.overall_score for r in reports) / len(reports)
        if avg_score < fail_under:
            return 1

    # Check if any package has critical failures
    for report in reports:
        if not report.is_valid or report.total_errors > 0:
            return 1

    return 0


def _report_to_dict(report: LinterReport) -> Dict[str, Any]:
    """Convert LinterReport to dictionary for JSON serialization."""
    return {
        "package_info": {
            "name": report.package_info.name,
            "version": report.package_info.version,
            "path": str(report.package_info.path),
            "package_type": report.package_info.package_type,
            "size_bytes": report.package_info.size_bytes,
        },
        "overall_score": report.overall_score,
        "compliance_level": report.compliance_level.value,
        "is_valid": report.is_valid,
        "layers": {
            "standard_whl": {
                "score": report.standard_whl_result.score,
                "is_valid": report.standard_whl_result.is_valid,
                "errors": report.standard_whl_result.errors,
                "warnings": report.standard_whl_result.warnings,
            },
            "miri_compliance": {
                "score": report.miri_compliance_result.score,
                "is_valid": report.miri_compliance_result.is_valid,
                "errors": report.miri_compliance_result.errors,
                "warnings": report.miri_compliance_result.warnings,
            },
            "quality_assessment": {
                "score": report.quality_assessment_result.score,
                "is_valid": report.quality_assessment_result.is_valid,
                "errors": report.quality_assessment_result.errors,
                "warnings": report.quality_assessment_result.warnings,
            },
            "best_practices": {
                "score": report.best_practices_result.score,
                "is_valid": report.best_practices_result.is_valid,
                "errors": report.best_practices_result.errors,
                "warnings": report.best_practices_result.warnings,
            },
        },
    }


def _handle_single_validation(
    console: Console,
    linter: MIRILinter,
    package_path: Path,
    detailed: bool,
    enhanced: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    scoring_method: str,
    fail_under: Optional[int],
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Optional[Path],
    profile: Optional[str],
    categories: Optional[str],
    rules: Optional[str],
    severity: Optional[str],
    tags: Optional[str],
) -> None:
    """Handle single package validation with rule filtering."""

    # Process rule filtering options
    rule_filters = {}
    if profile:
        rule_filters["profile"] = profile
    if categories:
        rule_filters["categories"] = [cat.strip() for cat in categories.split(",")]
    if rules:
        rule_filters["rules"] = [rule.strip() for rule in rules.split(",")]
    if severity:
        rule_filters["severity"] = [sev.strip() for sev in severity.split(",")]
    if tags:
        rule_filters["tags"] = [tag.strip() for tag in tags.split(",")]

    # Show filtering info if any filters applied
    if rule_filters:
        console.print(f"[blue]🎯 Applying rule filters: {rule_filters}[/blue]")

    # For now, run normal validation (filters will be implemented in linter)
    # TODO: Pass rule_filters to linter when implemented

    # Run validation
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        disable=ci,
    ) as progress:
        task = progress.add_task("Validating package...", total=None)

        try:
            # Run linter validation
            report = linter.validate(
                package_path,
                scoring_method=scoring_method,
                wheel_mode=wheel_mode if not installed_only else "skip",
                download_wheel=download_wheel,
                wheel_cache_dir=wheel_cache_dir,
            )

            progress.update(task, description="Generating report...")

            # Output results
            if output_format == "json":
                _render_json_report(console, report, output)
            else:
                # Console output
                if enhanced:
                    reporter = EnhancedConsoleReporter(console)
                    reporter.render_detailed_report(
                        report,
                        show_all_violations=True,
                        show_category_breakdown=True,
                        show_pep_breakdown=True,
                    )
                else:
                    _print_standard_report(console, report, detailed, focus)

            # Handle exit code
            if not ci:
                return

            exit_code = 0
            if (
                fail_under is not None
                and report.overall_score < fail_under
                or not report.is_valid
                or report.total_errors > 0
            ):
                exit_code = 1

            if exit_code != 0:
                sys.exit(exit_code)

        except Exception as e:
            progress.update(task, description=f"Error: {e}")
            console.print(f"[red]✗ Validation failed: {e}[/red]")
            if ci:
                sys.exit(1)


def _handle_batch_validation(
    console: Console,
    linter: MIRILinter,
    package_path: Path,
    pattern: str,
    summary_only: bool,
    top: int,
    detailed: bool,
    focus: List[str],
    output_format: str,
    output: Optional[Path],
    ci: bool,
    scoring_method: str,
    fail_under: Optional[int],
    profile: Optional[str],
    categories: Optional[str],
    rules: Optional[str],
    severity: Optional[str],
    tags: Optional[str],
) -> None:
    """Handle batch validation with rule filtering."""

    # Process rule filtering options
    rule_filters = {}
    if profile:
        rule_filters["profile"] = profile
    if categories:
        rule_filters["categories"] = [cat.strip() for cat in categories.split(",")]
    if rules:
        rule_filters["rules"] = [rule.strip() for rule in rules.split(",")]
    if severity:
        rule_filters["severity"] = [sev.strip() for sev in severity.split(",")]
    if tags:
        rule_filters["tags"] = [tag.strip() for tag in tags.split(",")]

    # Show filtering info if any filters applied
    if rule_filters:
        console.print(
            f"[blue]🎯 Applying rule filters to batch validation: {rule_filters}[/blue]"
        )

    # Find packages to validate
    packages = []
    if package_path.is_file():
        packages = [package_path]
    else:
        # Directory - find wheel files or installed packages
        import glob

        wheel_pattern = str(package_path / f"{pattern}*.whl")
        packages = [Path(p) for p in glob.glob(wheel_pattern)]

        if not packages:
            # Look for directories (installed packages)
            dir_pattern = str(package_path / pattern)
            packages = [Path(p) for p in glob.glob(dir_pattern) if Path(p).is_dir()]

    if not packages:
        console.print(
            f"[yellow]⚠ No packages found matching pattern '{pattern}'[/yellow]"
        )
        return

    console.print(f"[blue]📦 Found {len(packages)} packages to validate[/blue]")

    # TODO: Implement batch validation with rule filtering
    # For now, just show what would be processed
    for pkg in packages[:5]:  # Show first 5
        console.print(f"  • {pkg.name}")
    if len(packages) > 5:
        console.print(f"  ... and {len(packages) - 5} more")

    console.print(
        "[yellow]⚠ Batch validation with rule filtering not yet implemented[/yellow]"
    )


def _print_standard_report(
    console: Console, report: LinterReport, detailed: bool, focus: List[str]
) -> None:
    """Print standard console report."""
    # Basic report output
    console.print(
        f"\n[bold]📦 Package: {report.package_info.name} v{report.package_info.version}[/bold]"
    )
    console.print(f"Overall Score: {report.overall_score:.1f}/100")
    console.print(f"Compliance: {report.compliance_level}")

    if detailed:
        console.print(f"\nStandard WHL: {report.standard_whl_result.score:.1f}/100")
        console.print(f"External Tools: {report.external_tools_result.score:.1f}/100")
        console.print(f"MIRI Compliance: {report.miri_compliance_result.score:.1f}/100")
        console.print(
            f"Quality Assessment: {report.quality_assessment_result.score:.1f}/100"
        )
        console.print(f"Best Practices: {report.best_practices_result.score:.1f}/100")

    if report.total_errors > 0:
        console.print(f"\n[red]❌ {report.total_errors} errors found[/red]")
    if report.total_warnings > 0:
        console.print(f"[yellow]⚠ {report.total_warnings} warnings found[/yellow]")
