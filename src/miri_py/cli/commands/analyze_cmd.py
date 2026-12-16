"""MIRI analyze-code command - Comprehensive code quality analysis."""

from collections.abc import Callable
from pathlib import Path
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field, field_serializer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...core.json_types import JsonObject
from ...linter.constants.measurement import (
    UNMEASURED_NOTE,
    UNMEASURED_QUALITY_NOTE,
)
from ..main import MIRIContext
from ..output import ErrorCode, emit_error, emit_success, json_output_option
from .analysis_report import AnalysisReport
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

STATUS_DISPLAYS: Final[dict[str, str]] = {
    STATUS_COMPLETED: "\u2705 PASS",
    STATUS_ERROR: "\u274c ERROR",
    STATUS_TIMEOUT: "\u23f1\ufe0f TIMEOUT",
}


class AnalyzePayload(BaseModel):
    """Machine payload for `miri analyze-code`.

    `results` was `dict[str, Any]`, justified as a genuine boundary
    because "the tool results arrive as nested dicts from a dozen
    external programs with no shared shape". They do not arrive that
    way: `analyze_package` returns an `AnalysisReport`, whose
    `tool_results` is `SerializeAsAny[ToolReport]` precisely so each
    program's own subclass keeps its fields. The model existed and the
    handoff flattened it with `to_wire()` one line before the payload
    was built.

    Attributes:
        command: The command this payload answers for.
        package: The artifact analysed.
        tools_requested: Which tools the caller asked for.
        results: The analysis report.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="analyze-code")
    package: str = Field(default="")
    tools_requested: list[str] = Field(default_factory=list)
    results: AnalysisReport = Field(default_factory=AnalysisReport)

    @field_serializer("results")
    def _publish_results(self, report: AnalysisReport) -> JsonObject:
        """Publish the report the way the command always has.

        The envelope dumps this payload without `exclude_none`, and
        `to_wire()` omits nulls — so the report must publish itself
        rather than being recursed into, or every unset tool field
        appears as a null it never used to.

        Args:
            report: The analysis report.

        Returns:
            The JSON-ready document, nulls omitted.
        """
        return report.to_wire()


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
) -> JsonObject:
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
    return results.to_wire()


def _present(
    miri_ctx: MIRIContext,
    console: Console,
    package_path: Path,
    tools: list[str],
    output: Path | None,
    format: str,
    report: AnalysisReport,
) -> None:
    """Write the analysis out in whichever form was asked for.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        package_path: What was analysed.
        tools: Which tools were requested.
        output: Where a file-writing format should write.
        format: The requested format.
        report: What the run produced.
    """
    if miri_ctx.json_output:
        # The shared flag puts the payload on stdout. `--format json`
        # keeps its own behaviour — it writes a file — which is why the
        # two are not folded together here.
        emit_success(
            AnalyzePayload(
                package=str(package_path),
                tools_requested=sorted(tools) if tools else [],
                results=report,
            )
        )
        return

    if format == FORMAT_RICH:
        display_rich_analysis(console, report, miri_ctx.verbose)
        return

    if format == FORMAT_TABLE:
        display_table_analysis(console, report)
        return

    if format == FORMAT_CSV:
        _save_and_report(
            miri_ctx, console, save_csv_analysis, report, output, DEFAULT_CSV_PATH
        )
        return

    if format == FORMAT_JSON or output:
        _save_and_report(
            miri_ctx, console, save_json_analysis, report, output, DEFAULT_JSON_PATH
        )


def _save_and_report(
    miri_ctx: MIRIContext,
    console: Console,
    save: Callable[[AnalysisReport, Path], None],
    report: AnalysisReport,
    output: Path | None,
    default: Path,
) -> None:
    """Write the results to a file and say where they went.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        save: Which writer to use.
        report: What the run produced.
        output: Where to write, when the caller named a path.
        default: Where to write otherwise.
    """
    destination = output or default
    save(report, destination)
    if not miri_ctx.quiet:
        console.print(f"✅ Results saved to: {destination}")


def display_rich_analysis(
    console: Console, report: AnalysisReport, verbose: bool
) -> None:
    """Display analysis results using Rich formatting.

    Args:
        console: Where to print.
        report: What the run produced.
        verbose: Accepted for signature compatibility; the table shows
            the same columns either way.
    """
    summary = report.summary
    average = summary.average_score
    shown = _reported_score(average, SUMMARY_PRECISION)

    console.print(
        Panel(
            (
                f"Average Score: [bold green]{shown}/100[/bold green] "
                f"([bold]{summary.overall_grade or SCORE_NOT_RUN}[/bold])\n"
                f"Tools Completed: {summary.tools_completed}"
                f"/{summary.tools_run}\n"
                f"Score Range: "
                f"{_reported_score(summary.min_score, SUMMARY_PRECISION)} - "
                f"{_reported_score(summary.max_score, SUMMARY_PRECISION)}\n"
                "[dim]A vendor metric, not a MIRI Standard score: it "
                "averages external tool verdicts and can hide a "
                "conformance failure. Run `miri score` for the "
                f"standard's two numbers.\nIts miri entry is "
                f"{UNMEASURED_NOTE}, and {UNMEASURED_QUALITY_NOTE}.[/dim]"
            ),
            title="📊 Analysis Summary (vendor metric)",
            border_style=(
                "green"
                if average is not None and average >= GOOD_SUMMARY_SCORE
                else "yellow"
            ),
        )
    )

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Tool", style="cyan", no_wrap=True)
    table.add_column("Status", style="white")
    table.add_column("Score", style="white", justify="right")
    table.add_column("Details", style="dim")

    for tool, result in report.tool_results.items():
        table.add_row(
            tool,
            _status_display(result.status),
            f"{result.score:.1f}" if result.score else "-",
            result.detail(),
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


def save_json_analysis(report: AnalysisReport, output_path: Path) -> None:
    """Save analysis results to JSON file.

    Args:
        report: What the run produced.
        output_path: Where to write it.
    """
    import json

    with output_path.open("w") as f:
        json.dump(report.to_wire(), f, indent=2, ensure_ascii=False, default=str)


# Above this average the summary panel is drawn as healthy.
GOOD_SUMMARY_SCORE: Final[float] = 70.0

UNKNOWN_ERROR: Final[str] = "Unknown error"
DETAIL_PRECISION: Final[int] = 1
CONSOLE_PRECISION: Final[int] = 1
SUMMARY_PRECISION: Final[int] = 1

#: What a score column shows for a tool that did not run. `ToolReport.score`
#: is documented as "absent when the tool did not run", and both readers
#: rendered it `0.0` — a tool that genuinely scored zero and one that never
#: started printed the same number, next to a status column that already
#: said which had happened.
SCORE_NOT_RUN: Final[str] = "-"


def _reported_score(score: float | None, precision: int) -> str:
    """One tool's score, or the mark for not having run.

    Args:
        score: The score, absent when the tool did not run.
        precision: Decimal places for a score that exists.

    Returns:
        The formatted score, or `SCORE_NOT_RUN`.
    """
    if score is None:
        return SCORE_NOT_RUN
    return f"{score:.{precision}f}"


def save_csv_analysis(report: AnalysisReport, output_path: Path) -> None:
    """Save analysis results to CSV file.

    Args:
        report: What the run produced.
        output_path: Where to write it.
    """
    import csv

    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Tool", "Status", "Score", "Details"])

        # Tool results
        for tool, result in report.tool_results.items():
            writer.writerow(
                [
                    tool,
                    result.status,
                    _reported_score(result.score, DETAIL_PRECISION),
                    result.detail(),
                ]
            )


def display_table_analysis(console: Console, report: AnalysisReport) -> None:
    """Display analysis results in simple table format.

    Args:
        console: Where to print.
        report: What the run produced.
    """
    console.print("\n[bold]Code Quality Analysis Results[/bold]")
    console.print("=" * 50)

    for tool, result in report.tool_results.items():
        shown = _reported_score(result.score, CONSOLE_PRECISION)
        console.print(f"{tool:20} | {result.status:10} | {shown:>6}")

    console.print("=" * 50)
    average = _reported_score(report.summary.average_score, SUMMARY_PRECISION)
    console.print(f"Average Score: {average}/100")
    console.print(f"Overall Grade: {report.summary.overall_grade or SCORE_NOT_RUN}")
    console.print("(vendor metric, not a MIRI Standard score; see `miri score`)")
    console.print(f"(miri entry: {UNMEASURED_NOTE})")
    console.print(f"(miri entry: {UNMEASURED_QUALITY_NOTE})")
