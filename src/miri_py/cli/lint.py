"""MIRI lint command implementation.

This module provides the 'miri lint' command for comprehensive validation
of Python packages and wheels against both standard WHL compliance and
MIRI Standard compliance.
"""

import json
import sys
import warnings
from pathlib import Path
from typing import Any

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
    "--export-csv",
    type=click.Path(),
    help="Export results to CSV files in specified directory",
)
@click.option(
    "--focus",
    multiple=True,
    type=click.Choice(["standard", "miri", "quality", "practices", "changelog"]),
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
    export_csv: Path | None,
    focus: list[str],
    output_format: str,
    output: Path | None,
    ci: bool,
    scoring_method: str,
    fail_under: int | None,
    no_external_tools: bool,
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Path | None,
    batch: bool,
    pattern: str,
    summary_only: bool,
    top: int,
    profile: str | None,
    categories: str | None,
    rules: str | None,
    severity: str | None,
    tags: str | None,
) -> None:
    """Validate package compliance with MIRI Standard and best practices.

    Performs comprehensive validation of Python packages and wheels using
    a configurable rule-based validation system with 6 validation layers:

    \b
    1. Standard WHL Validation - Industry standard compliance
    2. External Tools Validation - Third-party tool integration
    3. MIRI Compliance Validation - MIRI Standard compliance
    4. Quality Assessment - Comprehensive quality metrics
    5. Best Practices Validation - Industry best practices
    6. Changelog & Documentation - Version history and documentation

    Features:
    • Specific tool attribution for errors/warnings (pylint, twine, pyroma, etc.)
    • Reference URLs for rules and standards (PEP 427, Keep a Changelog, etc.)
    • Rich table formatting with text wrapping for long descriptions
    • CSV export for data analysis and integration
    • 6-layer validation system with configurable focus areas

    Examples:

    \b
    # Basic validation with rich table output
    miri lint package.whl --detailed

    \b
    # Focus on specific validation layers
    miri lint package.whl --detailed --focus=miri --focus=changelog

    \b
    # Export detailed results to CSV files
    miri lint package.whl --export-csv ./analysis-results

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
                export_csv,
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
    focus: list[str],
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

    # Layer 6: Changelog & Documentation
    if not focus or "changelog" in focus:
        _render_layer_panel(
            console, "Changelog & Documentation", result.changelog_result, detailed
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
    console: Console, result: LinterReport, output_path: Path | None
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


def _determine_exit_code(result: LinterReport, fail_under: int | None) -> int:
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
    export_csv: Path | None,
    focus: list[str],
    output_format: str,
    output: Path | None,
    ci: bool,
    scoring_method: str,
    fail_under: int | None,
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Path | None,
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
            progress.add_task("Validating package...", total=None)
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

    # Export to CSV if requested
    if export_csv:
        console.print("[dim]Exporting to CSV...[/dim]")
        _export_to_csv(result, package_path, export_csv)
        console.print(f"✅ Results exported to CSV files in: {export_csv}")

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
    focus: list[str],
    output_format: str,
    output: Path | None,
    ci: bool,
    scoring_method: str,
    fail_under: int | None,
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
    reports: list[LinterReport],
    summary_only: bool,
    top: int,
    detailed: bool,
    focus: list[str],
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
    console: Console, reports: list[LinterReport], output: Path | None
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


def _calculate_batch_stats(reports: list[LinterReport]) -> dict[str, Any]:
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
    reports: list[LinterReport], fail_under: int | None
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


def _report_to_dict(report: LinterReport) -> dict[str, Any]:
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
    export_csv: Path | None,
    focus: list[str],
    output_format: str,
    output: Path | None,
    ci: bool,
    scoring_method: str,
    fail_under: int | None,
    wheel_mode: str,
    installed_only: bool,
    download_wheel: bool,
    wheel_cache_dir: Path | None,
    profile: str | None,
    categories: str | None,
    rules: str | None,
    severity: str | None,
    tags: str | None,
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

            # Export to CSV if requested
            if export_csv:
                progress.update(task, description="Exporting to CSV...")
                _export_to_csv(report, package_path, export_csv)
                console.print(f"✅ Results exported to CSV files in: {export_csv}")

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
    focus: list[str],
    output_format: str,
    output: Path | None,
    ci: bool,
    scoring_method: str,
    fail_under: int | None,
    profile: str | None,
    categories: str | None,
    rules: str | None,
    severity: str | None,
    tags: str | None,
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
    console: Console, report: LinterReport, detailed: bool, focus: list[str]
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
        console.print(
            f"Changelog & Documentation: {report.changelog_result.score:.1f}/100"
        )

    if report.total_errors > 0:
        console.print(f"\n[red]❌ {report.total_errors} errors found[/red]")
    if report.total_warnings > 0:
        console.print(f"[yellow]⚠ {report.total_warnings} warnings found[/yellow]")

    # Show detailed errors and warnings breakdown
    _show_detailed_issues(console, report, focus)


def _show_detailed_issues(
    console: Console, report: LinterReport, focus: list[str]
) -> None:
    """Show detailed breakdown of errors, warnings, and suggestions in Rich tables."""

    # Define all layers with their results
    layers = [
        ("Standard WHL", report.standard_whl_result, "standard"),
        ("External Tools", report.external_tools_result, "external"),
        ("MIRI Compliance", report.miri_compliance_result, "miri"),
        ("Quality Assessment", report.quality_assessment_result, "quality"),
        ("Best Practices", report.best_practices_result, "practices"),
        ("Changelog & Documentation", report.changelog_result, "changelog"),
    ]

    # Filter layers based on focus if specified
    if focus:
        layers = [(name, result, key) for name, result, key in layers if key in focus]

    console.print()

    # Show errors in a table
    has_errors = any(len(result.errors) > 0 for _, result, _ in layers)
    if has_errors:
        errors_table = Table(
            title="🔥 [bold red]ERRORS FOUND[/bold red]",
            show_header=True,
            header_style="bold red",
            border_style="red",
            show_lines=True,
        )
        errors_table.add_column("#", style="dim", width=4, justify="right")
        errors_table.add_column("Tool Type", style="dim", width=10)
        errors_table.add_column("Source", style="red bold", width=18)
        errors_table.add_column("Reference", style="dim blue", width=25)
        errors_table.add_column("Error Description", style="white", no_wrap=False)

        error_count = 0
        for layer_name, layer_result, _ in layers:
            # Iterated rather than counted through the owner: the body
            # renders a table row per message, so the loop has to exist
            # and the counter is incidental to it. Replacing the count
            # with an external sum would be a second aggregation, not
            # fewer. This is also the deprecated `miri lint` path that
            # `miri score` replaced.
            for error in layer_result.error_messages():
                error_count += 1

                # Extract tool type, name and reference for external tools
                tool_type, source, reference = _extract_source_and_reference(
                    layer_name, error
                )

                # Clean up external tool messages for better readability
                clean_error = (
                    _clean_external_tool_message(error)
                    if layer_name == "External Tools"
                    else error
                )

                errors_table.add_row(
                    str(error_count), tool_type, source, reference, clean_error
                )

        console.print(errors_table)
        console.print()

    # Show warnings in a table
    has_warnings = any(len(result.warnings) > 0 for _, result, _ in layers)
    if has_warnings:
        warnings_table = Table(
            title="⚠️  [bold yellow]WARNINGS FOUND[/bold yellow]",
            show_header=True,
            header_style="bold yellow",
            border_style="yellow",
            show_lines=True,
        )
        warnings_table.add_column("#", style="dim", width=4, justify="right")
        warnings_table.add_column("Tool Type", style="dim", width=10)
        warnings_table.add_column("Source", style="yellow bold", width=18)
        warnings_table.add_column("Reference", style="dim blue", width=25)
        warnings_table.add_column("Warning Description", style="white", no_wrap=False)

        warning_count = 0
        for layer_name, layer_result, _ in layers:
            # Iterated rather than counted through the owner: the body
            # renders a table row per message, so the loop has to exist
            # and the counter is incidental to it. Replacing the count
            # with an external sum would be a second aggregation, not
            # fewer. This is also the deprecated `miri lint` path that
            # `miri score` replaced.
            for warning in layer_result.warning_messages():
                warning_count += 1

                # Extract tool type, name and reference for external tools
                tool_type, source, reference = _extract_source_and_reference(
                    layer_name, warning
                )

                # Clean up external tool messages for better readability
                clean_warning = (
                    _clean_external_tool_message(warning)
                    if layer_name == "External Tools"
                    else warning
                )

                warnings_table.add_row(
                    str(warning_count), tool_type, source, reference, clean_warning
                )

        console.print(warnings_table)
        console.print()

    # Show improvement suggestions in a table
    if hasattr(report, "improvement_suggestions") and report.improvement_suggestions:
        suggestions_table = Table(
            title="💡 [bold blue]IMPROVEMENT SUGGESTIONS[/bold blue]",
            show_header=True,
            header_style="bold blue",
            border_style="blue",
            show_lines=True,
        )
        suggestions_table.add_column("#", style="dim", width=4, justify="right")
        suggestions_table.add_column("Priority", style="blue bold", width=12)
        suggestions_table.add_column("Suggestion", style="white")

        for i, suggestion in enumerate(report.improvement_suggestions, 1):
            # Determine priority based on suggestion content
            if "CRITICAL" in suggestion or "🔴" in suggestion:
                priority = "[red]CRITICAL[/red]"
            elif "FILE-" in suggestion or "STRUCT-" in suggestion:
                priority = "[yellow]HIGH[/yellow]"
            elif "sdk-manifest" in suggestion or "usage-patterns" in suggestion:
                priority = "[blue]MEDIUM[/blue]"
            else:
                priority = "[dim]LOW[/dim]"

            # Clean up the suggestion text
            clean_suggestion = (
                suggestion.replace("🔴 CRITICAL: ", "")
                .replace("📋 ", "")
                .replace("💡 ", "")
            )

            suggestions_table.add_row(str(i), priority, clean_suggestion)

        console.print(suggestions_table)
        console.print()

    # Summary panel
    total_issues = report.total_errors + report.total_warnings
    if total_issues > 0:
        summary_color = "red" if report.total_errors > 0 else "yellow"
        console.print(
            Panel(
                f"[bold]Total Issues Found: {total_issues}[/bold]\n"
                f"• [red]{report.total_errors} errors[/red]\n"
                f"• [yellow]{report.total_warnings} warnings[/yellow]\n\n"
                f"[dim]Use --enhanced for more detailed violation analysis[/dim]",
                title="📋 Summary",
                border_style=summary_color,
            )
        )
    else:
        console.print(
            Panel(
                "[green]✅ No errors or warnings found![/green]\n"
                f"Overall Score: [bold]{report.overall_score:.1f}/100[/bold]",
                title="📋 Summary",
                border_style="green",
            )
        )


def _clean_external_tool_message(message: str) -> str:
    """Clean up external tool messages to be more readable.

    Args:
        message: Raw message from external tool

    Returns:
        Cleaned message with key information extracted
    """
    import re

    # Handle check-wheel-contents messages
    if "Wheel structure:" in message:
        # Extract specific file information and error details
        if "W002:" in message and "duplicate files:" in message:
            # Try to extract specific file names from the message
            # Look for patterns like "pkg_resources/_vendor/pyparsing.py"
            file_matches = re.findall(
                r"([a-zA-Z_][a-zA-Z0-9_]*(?:/[a-zA-Z0-9_.-]+)*\.py)", message
            )
            if file_matches:
                if len(file_matches) == 1:
                    return f"W002: Duplicate file: {file_matches[0]}"
                elif len(file_matches) == 2:
                    return (
                        f"W002: Duplicate files: {file_matches[0]} ↔ {file_matches[1]}"
                    )
                else:
                    return f"W002: Duplicate files: {file_matches[0]}, {file_matches[1]} (+{len(file_matches)-2} more)"
            else:
                return "W002: Wheel contains duplicate files"

        elif "W004:" in message:
            # Extract the specific module path
            module_match = re.search(
                r"([a-zA-Z_][a-zA-Z0-9_]*(?:/[a-zA-Z0-9_.-]+)*\.py)", message
            )
            if module_match:
                return f"W004: Module not importable: {module_match.group(1)}"
            else:
                return "W004: Module not located at importable path"

        elif "W009:" in message:
            # Extract the toplevel entries
            entry_matches = re.findall(r"([a-zA-Z_][a-zA-Z0-9_]*(?:\.py|/))", message)
            if entry_matches:
                if len(entry_matches) <= 3:
                    return (
                        f"W009: Multiple toplevel entries: {', '.join(entry_matches)}"
                    )
                else:
                    return f"W009: Multiple toplevel entries: {', '.join(entry_matches[:2])} (+{len(entry_matches)-2} more)"
            else:
                return "W009: Wheel contains multiple toplevel library entries"

        else:
            # Handle individual file entries that are part of multi-line messages
            # These come after the main W00X error and contain specific file paths
            file_match = re.search(
                r"Wheel structure: ([a-zA-Z_][a-zA-Z0-9_]*(?:/[a-zA-Z0-9_.-]+)*\.[a-zA-Z0-9]+)",
                message,
            )
            if file_match:
                file_path = file_match.group(1)
                # Determine the likely issue type based on file path patterns
                if "_vendor/" in file_path:
                    return f"Duplicate vendor file: {file_path}"
                elif file_path.endswith(".exe"):
                    return f"Executable file: {file_path}"
                elif "/" not in file_path:
                    return f"Top-level file: {file_path}"
                else:
                    return f"File issue: {file_path}"

            # For other wheel structure issues, try to extract the error code
            error_match = re.search(r"(W\d{3}): (.+?)(?:\n|$)", message)
            if error_match:
                return f"{error_match.group(1)}: {error_match.group(2)}"
            else:
                return "Wheel structure validation issue"

    # For other messages, return as-is
    return message


def _extract_source_and_reference(
    layer_name: str, message: str
) -> tuple[str, str, str]:
    """Extract the tool type, specific tool name and reference URL from error/warning messages.

    Args:
        layer_name: The validation layer name
        message: The error or warning message

    Returns:
        Tuple of (tool_type, source_tool, reference_url)
    """
    import re

    # For External Tools layer, extract specific tool names
    if layer_name == "External Tools":
        if "Wheel structure:" in message:
            return "Third-party", "check-wheel-contents", "peps.python.org/pep-0427"
        elif "Distribution quality:" in message:
            return "Third-party", "twine check", "twine.readthedocs.io"
        elif "Pyroma validation" in message or "Metadata quality:" in message:
            return "Third-party", "pyroma", "github.com/regebro/pyroma"
        else:
            return "Third-party", "External Tool", ""

    # Extract rule codes and provide references
    rule_match = re.search(r"\[([A-Z]+[0-9]*-[0-9]+)\]", message)
    if rule_match:
        rule_code = rule_match.group(1)

        # Map rule codes to references
        if rule_code.startswith("FILE-") or rule_code.startswith("STRUCT-"):
            return "MIRI", f"MIRI {rule_code}", "miri-standard.org/rules"
        elif rule_code.startswith("PEP"):
            pep_num = rule_code.split("-")[0].replace("PEP", "")
            return (
                "Standard",
                f"PEP {pep_num}",
                f"peps.python.org/pep-{pep_num.zfill(4)}",
            )
        elif rule_code.startswith("MIRI-"):
            return "MIRI", f"MIRI {rule_code}", "miri-standard.org/upgrade"
        elif rule_code.startswith("CHANGELOG-"):
            return "Standard", "Keep a Changelog", "keepachangelog.com"
        else:
            return "MIRI", f"Rule {rule_code}", "miri-standard.org/rules"

    # Layer-specific sources without rule codes
    layer_mappings = {
        "Changelog & Documentation": (
            "MIRI",
            "MIRI Changelog",
            "miri-standard.org/changelog",
        ),
        "Best Practices": (
            "MIRI",
            "MIRI Best Practices",
            "miri-standard.org/practices",
        ),
        "MIRI Compliance": ("MIRI", "MIRI Standard", "miri-standard.org"),
        "Quality Assessment": ("MIRI", "MIRI Quality", "miri-standard.org/quality"),
        "Standard WHL": ("Standard", "WHL Standard", "peps.python.org/pep-0427"),
    }

    return layer_mappings.get(layer_name, ("MIRI", layer_name, ""))


def _export_to_csv(report: LinterReport, package_path: Path, export_dir: Path) -> None:
    """Export linter results to CSV files.

    Args:
        report: The linter validation report
        package_path: Path to the validated package
        export_dir: Directory to export CSV files to
    """
    import csv
    from datetime import datetime

    # Create export directory
    export_dir = Path(export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)

    # Generate timestamp for filenames
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    # 1. Export summary report
    summary_file = export_dir / f"summary-{timestamp}.csv"
    with open(summary_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "Package Path",
                "Overall Score",
                "Total Errors",
                "Total Warnings",
                "Compliance Level",
            ]
        )
        writer.writerow(
            [
                str(package_path),
                f"{report.overall_score:.1f}",
                report.total_errors,
                report.total_warnings,
                getattr(report, "compliance_level", "unknown"),
            ]
        )

    # 2. Export layer scores
    scores_file = export_dir / f"layer-scores-{timestamp}.csv"
    with open(scores_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Layer", "Score", "Errors", "Warnings"])

        layers = [
            ("Standard WHL", report.standard_whl_result),
            ("External Tools", report.external_tools_result),
            ("MIRI Compliance", report.miri_compliance_result),
            ("Quality Assessment", report.quality_assessment_result),
            ("Best Practices", report.best_practices_result),
            ("Changelog & Documentation", report.changelog_result),
        ]

        for layer_name, layer_result in layers:
            writer.writerow(
                [
                    layer_name,
                    f"{layer_result.score:.1f}",
                    len(layer_result.errors),
                    len(layer_result.warnings),
                ]
            )

    # 3. Export detailed errors
    errors_file = export_dir / f"errors-{timestamp}.csv"
    with open(errors_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["#", "Tool Type", "Source", "Reference", "Error Description"])

        error_count = 0
        for layer_name, layer_result in layers:
            # Iterated rather than counted through the owner: the body
            # renders a table row per message, so the loop has to exist
            # and the counter is incidental to it. Replacing the count
            # with an external sum would be a second aggregation, not
            # fewer. This is also the deprecated `miri lint` path that
            # `miri score` replaced.
            for error in layer_result.error_messages():
                error_count += 1
                tool_type, source, reference = _extract_source_and_reference(
                    layer_name, error
                )
                writer.writerow([error_count, tool_type, source, reference, error])

    # 4. Export detailed warnings
    warnings_file = export_dir / f"warnings-{timestamp}.csv"
    with open(warnings_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["#", "Tool Type", "Source", "Reference", "Warning Description"]
        )

        warning_count = 0
        for layer_name, layer_result in layers:
            # Iterated rather than counted through the owner: the body
            # renders a table row per message, so the loop has to exist
            # and the counter is incidental to it. Replacing the count
            # with an external sum would be a second aggregation, not
            # fewer. This is also the deprecated `miri lint` path that
            # `miri score` replaced.
            for warning in layer_result.warning_messages():
                warning_count += 1
                tool_type, source, reference = _extract_source_and_reference(
                    layer_name, warning
                )
                writer.writerow([warning_count, tool_type, source, reference, warning])

    # 5. Export suggestions (if available)
    if hasattr(report, "improvement_suggestions") and report.improvement_suggestions:
        suggestions_file = export_dir / f"suggestions-{timestamp}.csv"
        with open(suggestions_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["#", "Priority", "Suggestion"])

            for i, suggestion in enumerate(report.improvement_suggestions, 1):
                # Determine priority
                if "CRITICAL" in suggestion or "🔴" in suggestion:
                    priority = "CRITICAL"
                elif "FILE-" in suggestion or "STRUCT-" in suggestion:
                    priority = "HIGH"
                elif "sdk-manifest" in suggestion or "usage-patterns" in suggestion:
                    priority = "MEDIUM"
                else:
                    priority = "LOW"

                # Clean up suggestion text
                clean_suggestion = (
                    suggestion.replace("🔴 CRITICAL: ", "")
                    .replace("📋 ", "")
                    .replace("💡 ", "")
                )
                writer.writerow([i, priority, clean_suggestion])
