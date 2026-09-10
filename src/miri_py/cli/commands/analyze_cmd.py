"""MIRI analyze-code command - Comprehensive code quality analysis."""

from collections.abc import Callable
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

# The output formats `--format` accepts, and where each writes when no
# path is given.
FORMAT_RICH: Final[str] = "rich"
FORMAT_JSON: Final[str] = "json"
FORMAT_CSV: Final[str] = "csv"
FORMAT_TABLE: Final[str] = "table"

DEFAULT_JSON_PATH: Final[Path] = Path("code-analysis-results.json")
DEFAULT_CSV_PATH: Final[Path] = Path("code-analysis-results.csv")

# How each tool status is shown, and what a status means.
STATUS_COMPLETED: Final[str] = "completed"
STATUS_ERROR: Final[str] = "error"
STATUS_TIMEOUT: Final[str] = "timeout"
UNKNOWN_STATUS: Final[str] = "unknown"

STATUS_DISPLAYS: Final[dict[str, str]] = {
    STATUS_COMPLETED: "\u2705 PASS",
    STATUS_ERROR: "\u274c ERROR",
    STATUS_TIMEOUT: "\u23f1\ufe0f TIMEOUT",
}

# The counts a completed tool may report, in the order the detail column
# prefers them.
COUNT_KEYS: Final[tuple[tuple[str, str], ...]] = (
    ("violation_count", "issues"),
    ("error_count", "errors"),
    ("total_issues", "issues"),
)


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

    _present(miri_ctx, console, package_path, tools, output, format, results)
    return results


def _present(
    miri_ctx: MIRIContext,
    console: Console,
    package_path: Path,
    tools: list[str],
    output: Path | None,
    format: str,
    results: dict[str, Any],
) -> None:
    """Write the analysis out in whichever form was asked for.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        package_path: What was analysed.
        tools: Which tools were requested.
        output: Where a file-writing format should write.
        format: The requested format.
        results: The analysis document.
    """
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
        return

    if format == FORMAT_RICH:
        display_rich_analysis(console, results, miri_ctx.verbose)
        return

    if format == FORMAT_TABLE:
        display_table_analysis(console, results)
        return

    if format == FORMAT_CSV:
        _save_and_report(
            miri_ctx, console, save_csv_analysis, results, output, DEFAULT_CSV_PATH
        )
        return

    if format == FORMAT_JSON or output:
        _save_and_report(
            miri_ctx, console, save_json_analysis, results, output, DEFAULT_JSON_PATH
        )


def _save_and_report(
    miri_ctx: MIRIContext,
    console: Console,
    save: Callable[[dict[str, Any], Path], None],
    results: dict[str, Any],
    output: Path | None,
    default: Path,
) -> None:
    """Write the results to a file and say where they went.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        save: Which writer to use.
        results: The analysis document.
        output: Where to write, when the caller named a path.
        default: Where to write otherwise.
    """
    destination = output or default
    save(results, destination)
    if not miri_ctx.quiet:
        console.print(f"✅ Results saved to: {destination}")


def display_rich_analysis(
    console: Console, results: dict[str, Any], verbose: bool
) -> None:
    """Display analysis results using Rich formatting.

    Args:
        console: Where to print.
        results: The analysis document.
        verbose: Accepted for signature compatibility; the table shows
            the same columns either way.
    """
    summary = results.get("summary", {})
    average = summary.get("average_score", 0)

    console.print(
        Panel(
            (
                f"Average Score: [bold green]{average:.1f}/100[/bold green] "
                f"([bold]{summary.get('overall_grade', 'F')}[/bold])\n"
                f"Tools Completed: {summary.get('tools_completed', 0)}"
                f"/{summary.get('tools_run', 0)}\n"
                f"Score Range: {summary.get('min_score', 0):.1f} - "
                f"{summary.get('max_score', 0):.1f}"
            ),
            title="📊 Analysis Summary",
            border_style="green" if average >= GOOD_SUMMARY_SCORE else "yellow",
        )
    )

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Tool", style="cyan", no_wrap=True)
    table.add_column("Status", style="white")
    table.add_column("Score", style="white", justify="right")
    table.add_column("Details", style="dim")

    for tool, result in results.get("tool_results", {}).items():
        status = result.get("status", UNKNOWN_STATUS)
        score = result.get("score", 0.0)
        table.add_row(
            tool,
            _status_display(status),
            f"{score:.1f}" if score > 0 else "-",
            _status_detail(status, result),
        )

    console.print("\n")
    console.print(table)


def _status_display(status: str) -> str:
    """How a tool status is shown in the table.

    Args:
        status: What the tool reported.

    Returns:
        The display string.
    """
    known = STATUS_DISPLAYS.get(status)
    return known if known else f"❓ {status.upper()}"


def _status_detail(status: str, result: dict[str, Any]) -> str:
    """The detail column for one tool.

    Args:
        status: What the tool reported.
        result: Its full result.

    Returns:
        A count of what it found, its error, or an empty string.
    """
    if status == STATUS_ERROR:
        return str(result.get("error", "Unknown error"))
    if status != STATUS_COMPLETED:
        return ""

    for key, noun in COUNT_KEYS:
        if key in result:
            return f"{result[key]} {noun}"
    return ""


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
