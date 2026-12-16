"""MIRI analyze-code command - Comprehensive code quality analysis."""

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Final

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...core.json_types import JsonObject
from ...linter.constants.measurement import (
    UNMEASURED_NOTE,
    UNMEASURED_QUALITY_NOTE,
)
from ...linter.integrations import ToolStatus
from ...service.analysis import AnalysisReport, AnalyzePayload
from ...service.analysis import analyze_code as run_analysis
from ...service.analysis.code_quality import QualityTool
from ...service.core import ServiceError
from ..main import MIRIContext
from ..output import emit_success, json_output_option
from ..service_bridge import progress_sink, report_service_error

COMMAND_NAME: Final[str] = "analyze-code"


class AnalysisFormat(StrEnum):
    """The output formats `--format` accepts.

    Four `Final[str]` constants, with the `click.Choice` spelling the same
    four values out again as literals: two copies of one closed set, free
    to disagree. The choice is now built from this enum.
    """

    RICH = "rich"
    JSON = "json"
    CSV = "csv"
    TABLE = "table"


# Where a file-writing format writes when no `--output` is given.
DEFAULT_JSON_PATH: Final[Path] = Path("code-analysis-results.json")
DEFAULT_CSV_PATH: Final[Path] = Path("code-analysis-results.csv")

# How each tool status is shown in the table. Keyed by the report's own
# `ToolStatus`; this held three string constants restating its values.
# A status with no entry (`not_available`) is shown by name.
STATUS_DISPLAYS: Final[dict[ToolStatus, str]] = {
    ToolStatus.COMPLETED: "\u2705 PASS",
    ToolStatus.ERROR: "\u274c ERROR",
    ToolStatus.TIMEOUT: "\u23f1\ufe0f TIMEOUT",
}


@click.command(COMMAND_NAME)
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--tools",
    multiple=True,
    type=click.Choice([tool.value for tool in QualityTool]),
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
    type=click.Choice([member.value for member in AnalysisFormat]),
    default=AnalysisFormat.RICH.value,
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

    # `--parallel` is accepted and unused: the tools run in sequence.
    del parallel
    try:
        with progress_sink(miri_ctx, transient=False) as progress:
            payload = run_analysis(
                package_path,
                list(tools),
                include_miri=include_miri,
                timeout=timeout,
                progress=progress,
            )
    except ServiceError as error:
        if miri_ctx.json_output:
            report_service_error(miri_ctx, error, COMMAND_NAME)
        console.print(f"❌ [red]Analysis error: {error.__cause__ or error}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        raise click.exceptions.Exit(1) from error

    _present(
        miri_ctx, console, package_path, tools, output, AnalysisFormat(format), payload
    )
    return payload.results.to_wire()


def _present(
    miri_ctx: MIRIContext,
    console: Console,
    package_path: Path,
    tools: list[str],
    output: Path | None,
    format: AnalysisFormat,
    payload: AnalyzePayload,
) -> None:
    """Write the analysis out in whichever form was asked for.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        package_path: What was analysed.
        tools: Which tools were requested.
        output: Where a file-writing format should write.
        format: The requested format.
        payload: What the run produced.
    """
    if miri_ctx.json_output:
        # The shared flag puts the payload on stdout. `--format json`
        # keeps its own behaviour — it writes a file — which is why the
        # two are not folded together here.
        emit_success(payload)
        return

    report = payload.results

    if format == AnalysisFormat.RICH:
        display_rich_analysis(console, report, miri_ctx.verbose)
        return

    if format == AnalysisFormat.TABLE:
        display_table_analysis(console, report)
        return

    if format == AnalysisFormat.CSV:
        _save_and_report(
            miri_ctx, console, save_csv_analysis, report, output, DEFAULT_CSV_PATH
        )
        return

    # Only JSON is left. This read `format == JSON or output`, as if
    # `--output` wrote a file whatever the format; the three returns above
    # mean it never did, and typing `format` let mypy prove the `or` dead.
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


def _status_display(status: ToolStatus) -> str:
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
