"""MIRI analyze-code command - Comprehensive code quality analysis."""

from pathlib import Path
from typing import Any, Final

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...linter.integrations import (
    ToolStatus,
)
from ..main import MIRIContext
from ..output import ErrorCode, emit_error, emit_success, json_output_option
from .code_quality import CodeQualityAnalyzer


class AnalyzePayload(BaseModel):
    """Machine payload for `miri analyze-code`.

    The tool results arrive as nested dicts from a dozen external
    programs with no shared shape, so `results` is a genuine boundary
    value and stays typed as such rather than being forced into a model
    that would misrepresent what those tools return.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="analyze-code")
    package: str = Field(default="")
    tools_requested: list[str] = Field(default_factory=list)
    results: dict[str, Any] = Field(default_factory=dict)


@click.command("analyze-code")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--tools",
    multiple=True,
    type=click.Choice(
        [
            "pylint",
            "mypy",
            "ruff",
            "bandit",
            "radon",
            "check-wheel-contents",
            "twine",
            "pyroma",
            "pydistcheck",
        ]
    ),
    help="Specific tools to run (default: all available)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output file for results (JSON format)",
)
@click.option(
    "--format",
    type=click.Choice(["rich", "json", "csv", "table"]),
    default="rich",
    help="Output format",
)
@click.option(
    "--include-miri", is_flag=True, default=True, help="Include MIRI-specific analysis"
)
@click.option(
    "--parallel",
    is_flag=True,
    default=True,
    help="Run tools in parallel for faster analysis",
)
@click.option(
    "--timeout", type=int, default=300, help="Timeout for each tool in seconds"
)
@json_output_option
@click.pass_context
def analyze_code(
    ctx: click.Context,
    package_path: Path,
    tools: list[str],
    output: Path | None,
    format: str,
    include_miri: bool,
    parallel: bool,
    timeout: int,
) -> dict[str, Any]:
    """📊 Analyze code quality using multiple tools.

    Runs comprehensive code analysis including static analysis, type checking,
    security scanning, complexity analysis, and package quality assessment.

    \b
    Available Tools:
        • pylint          - Code quality and style analysis
        • mypy            - Static type checking
        • ruff            - Fast Python linter and formatter
        • bandit          - Security vulnerability scanner
        • radon           - Code complexity analysis
        • check-wheel-contents - Wheel structure validation
        • twine           - Package distribution checks
        • pyroma          - Package quality rating
        • pydistcheck     - Distribution validation

    \b
    Examples:
        miri analyze-code ./my-package                    # Run all tools
        miri analyze-code ./pkg --tools pylint,mypy      # Specific tools
        miri analyze-code ./pkg --format json -o results.json
        miri analyze-code ./pkg --no-include-miri        # Skip MIRI analysis

    \b
    Output Formats:
        rich    - Beautiful terminal output (default)
        json    - Machine-readable JSON format
        csv     - Spreadsheet-compatible CSV format
        table   - Simple table format
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                f"📊 [bold cyan]Code Quality Analysis[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]\n"
                f"Tools: [yellow]{', '.join(tools) if tools else 'all available'}[/yellow]",
                title="Analysis Started",
                border_style="cyan",
            )
        )

    # Initialize analyzer
    # Machine mode silences decoration as well as prose: a progress bar
    # is Rich writing cursor moves to stdout, which corrupts the payload
    # just as surely as a banner would (MIRI-CLI-011).
    analyzer = CodeQualityAnalyzer(
        console=console,
        verbose=miri_ctx.verbose,
        quiet=miri_ctx.quiet or miri_ctx.json_output,
    )

    # Run analysis
    try:
        results = analyzer.analyze_package(
            package_path=package_path,
            tools=list(tools) if tools else None,
            include_miri=include_miri,
            parallel=parallel,
            timeout=timeout,
        )
    except Exception as e:
        # A failure reported as an empty success is the exact shape
        # MIRI-CLI-013 exists to stop: a caller cannot tell "analyzed and
        # found nothing" from "did not analyze".
        if miri_ctx.json_output:
            emit_error(
                ErrorCode.ANALYSIS_FAILED,
                f"analysis failed for {package_path}: {e}",
                command="analyze-code",
            )
        console.print(f"❌ [red]Analysis error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        raise click.exceptions.Exit(1) from e

    # Display results
    if miri_ctx.json_output:
        # The shared flag puts the payload on stdout. `--format json`
        # keeps its own behaviour — it writes a file — which is why the
        # two are not folded together here.
        emit_success(
            AnalyzePayload(
                package=str(package_path),
                tools_requested=sorted(tools) if tools else [],
                results=results,
            )
        )
    elif format == "rich":
        display_rich_analysis(console, results, miri_ctx.verbose)
    elif format == "json" or output:
        save_json_analysis(results, output or Path("code-analysis-results.json"))
        if not miri_ctx.quiet:
            console.print(
                f"✅ Results saved to: {output or 'code-analysis-results.json'}"
            )
    elif format == "csv":
        save_csv_analysis(results, output or Path("code-analysis-results.csv"))
        if not miri_ctx.quiet:
            console.print(
                f"✅ Results saved to: {output or 'code-analysis-results.csv'}"
            )
    elif format == "table":
        display_table_analysis(console, results)

    return results


def display_rich_analysis(
    console: Console, results: dict[str, Any], verbose: bool
) -> None:
    """Display analysis results using Rich formatting."""
    summary = results.get("summary", {})

    # Summary panel
    summary_text = (
        f"Average Score: [bold green]{summary.get('average_score', 0):.1f}/100[/bold green] "
        f"([bold]{summary.get('overall_grade', 'F')}[/bold])\n"
        f"Tools Completed: {summary.get('tools_completed', 0)}/{summary.get('tools_run', 0)}\n"
        f"Score Range: {summary.get('min_score', 0):.1f} - {summary.get('max_score', 0):.1f}"
    )

    console.print(
        Panel(
            summary_text,
            title="📊 Analysis Summary",
            border_style="green"
            if summary.get("average_score", 0) >= GOOD_SUMMARY_SCORE
            else "yellow",
        )
    )

    # Tool results table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Tool", style="cyan", no_wrap=True)
    table.add_column("Status", style="white")
    table.add_column("Score", style="white", justify="right")
    table.add_column("Details", style="dim")

    for tool, result in results.get("tool_results", {}).items():
        status = result.get("status", "unknown")
        score = result.get("score", 0.0)

        # Status formatting
        if status == "completed":
            status_display = "✅ PASS"
        elif status == "error":
            status_display = "❌ ERROR"
        elif status == "timeout":
            status_display = "⏱️ TIMEOUT"
        else:
            status_display = f"❓ {status.upper()}"

        # Details
        details = ""
        if status == "completed":
            if "violation_count" in result:
                details = f"{result['violation_count']} issues"
            elif "error_count" in result:
                details = f"{result['error_count']} errors"
            elif "total_issues" in result:
                details = f"{result['total_issues']} issues"
        elif status == "error":
            details = result.get("error", "Unknown error")

        table.add_row(
            tool, status_display, f"{score:.1f}" if score > 0 else "-", details
        )

    console.print("\n")
    console.print(table)


def save_json_analysis(results: dict[str, Any], output_path: Path) -> None:
    """Save analysis results to JSON file."""
    import json

    with output_path.open("w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)


# What a tool's detail column reports, by the key it publishes. Each
# runner names its own count, so the first key present wins — which is
# what the if/elif chain did.
DETAIL_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("violation_count", "{} violations"),
    ("error_count", "{} errors"),
    ("total_issues", "{} issues"),
)

# Above this average the summary panel is drawn as healthy.
GOOD_SUMMARY_SCORE: Final[float] = 70.0

UNKNOWN_ERROR: Final[str] = "Unknown error"
DETAIL_PRECISION: Final[int] = 1


def _detail_for(result: dict[str, Any], status: str) -> str:
    """What the CSV's detail column says about one tool.

    Args:
        result: The tool's entry in the report.
        status: What became of its run.

    Returns:
        The detail text, or "" when the tool reported no count.
    """
    for key, template in DETAIL_FIELDS:
        if key in result:
            return str(template.format(result[key]))
    if status == ToolStatus.ERROR:
        return str(result.get("error", UNKNOWN_ERROR))
    return ""


def save_csv_analysis(results: dict[str, Any], output_path: Path) -> None:
    """Save analysis results to CSV file."""
    import csv

    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Tool", "Status", "Score", "Details"])

        # Tool results
        for tool, result in results.get("tool_results", {}).items():
            status = result.get("status", "unknown")
            score = result.get("score", 0.0)

            writer.writerow(
                [
                    tool,
                    status,
                    f"{score:.{DETAIL_PRECISION}f}",
                    _detail_for(result, status),
                ]
            )


def display_table_analysis(console: Console, results: dict[str, Any]) -> None:
    """Display analysis results in simple table format."""
    console.print("\n[bold]Code Quality Analysis Results[/bold]")
    console.print("=" * 50)

    for tool, result in results.get("tool_results", {}).items():
        status = result.get("status", "unknown")
        score = result.get("score", 0.0)

        console.print(f"{tool:20} | {status:10} | {score:6.1f}")

    console.print("=" * 50)

    summary = results.get("summary", {})
    console.print(f"Average Score: {summary.get('average_score', 0):.1f}/100")
    console.print(f"Overall Grade: {summary.get('overall_grade', 'F')}")
