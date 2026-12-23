"""`miri analyze-code`: run the external quality tools over a package."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Final

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option

from ...core.deprecations import deprecation_warning
from ...core.json_types import JsonObject
from ...core.service import ServiceError
from ...core.service_bridge import progress_sink, report_service_error
from ...linter.constants.measurement import (
    UNMEASURED_NOTE,
    UNMEASURED_QUALITY_NOTE,
)
from .service import (
    AnalysisReport,
    AnalyzePayload,
    AnalyzePlan,
    QualityTool,
    ToolStatus,
    plan_analysis,
)
from .service import analyze_code as run_analysis

COMMAND_NAME: Final[str] = "analyze-code"
OUTPUT_PARAMETER: Final[str] = "output"
# `--output` with `rich` or `table` was accepted and ignored, so a run that
# asked for a file printed to the terminal and wrote nothing.
ERROR_OUTPUT_NEEDS_FILE_FORMAT: Final[str] = (
    "--output writes a file, and --format {format} prints to the terminal; "
    "use --format json or --format csv with --output"
)
#: The deprecation record's name for the old linter's row.
INCLUDE_MIRI_SURFACE: Final[str] = "analyze-code --include-miri"
#: Said after the warning: the row is on by default, so a reader needs the
#: switch that leaves it out before 0.14.0 does.
HINT_SKIP_MIRI_ROW: Final[str] = "pass --no-include-miri to leave the row out now."


class AnalysisFormat(StrEnum):
    """The output formats `--format` accepts, each knowing where it writes.

    Four `Final[str]` constants, with the `click.Choice` spelling the same
    four values out again as literals: two copies of one closed set, free
    to disagree. The choice is now built from this enum. Each file format
    carries its default path, which two module constants held apart from
    the format they belonged to.

    Attributes:
        default_path: Where the format writes when no `--output` is given;
            absent for a format that prints to the terminal.
    """

    default_path: Path | None

    def __new__(cls, value: str, default_path: Path | None = None) -> AnalysisFormat:
        """Build a member carrying its default path.

        Args:
            value: The format's name.
            default_path: Where it writes by default, if it writes a file.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.default_path = default_path
        return member

    RICH = ("rich", None)
    JSON = ("json", Path("code-analysis-results.json"))
    CSV = ("csv", Path("code-analysis-results.csv"))
    TABLE = ("table", None)

    def writes_file(self) -> bool:
        """Whether this format writes a file rather than printing.

        Returns:
            True for a format with a default output path.
        """
        return self.default_path is not None

    def destination(self, output: Path | None) -> Path | None:
        """Where this format writes, given what `--output` named.

        Args:
            output: The path the caller named, if any.

        Returns:
            The file to write, or None for a terminal format. The command
            refuses `--output` with a terminal format before this is
            asked, so a terminal format never has one to ignore.
        """
        if self.default_path is None:
            return None
        return output or self.default_path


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
    help="The file --format json or csv writes (default: "
    "code-analysis-results.json or .csv). Refused with rich and table, "
    "which print to the terminal.",
)
@click.option(
    "--format",
    type=click.Choice([member.value for member in AnalysisFormat]),
    default=AnalysisFormat.RICH.value,
    help="Output format",
)
@click.option(
    "--include-miri/--no-include-miri",
    default=True,
    help="Add the old layered linter's row, a vendor metric (deprecated in "
    "0.12.0, removed in 0.14.0; `miri score` runs the standard's checks)",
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
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    default=False,
    help="List the tools a run would use, and which of them run the "
    "project's own build code, and run nothing.",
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
    dry_run: bool,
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
    The old linter's row (--include-miri) builds the project, and pyroma
    reads a source folder by building it: both run the project's own
    setup.py or build backend.

    \b
    Examples:
        miri analyze-code ./my-package                    # Run all tools
        miri analyze-code ./pkg --tools pylint --tools mypy  # Specific tools
        miri analyze-code ./pkg --dry-run                # What would run
        miri analyze-code ./pkg --format json -o results.json
        miri analyze-code ./pkg --no-include-miri        # Leave out the deprecated row

    \b
    Output Formats:
        rich    - Beautiful terminal output (default)
        json    - Machine-readable JSON format
        csv     - Spreadsheet-compatible CSV format
        table   - Simple table format
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    chosen = AnalysisFormat(format)
    if output is not None and not chosen.writes_file():
        raise click.BadOptionUsage(
            OUTPUT_PARAMETER, ERROR_OUTPUT_NEEDS_FILE_FORMAT.format(format=chosen)
        )
    requested = [QualityTool(tool) for tool in tools]
    if dry_run:
        plan = plan_analysis(
            package_path, requested, include_miri=include_miri, timeout=timeout
        )
        _show_plan(miri_ctx, console, plan)
        return plan.model_dump(mode="json")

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
    if include_miri:
        click.echo(deprecation_warning(INCLUDE_MIRI_SURFACE), err=True)
        click.echo(HINT_SKIP_MIRI_ROW, err=True)
    try:
        with progress_sink(miri_ctx, transient=False) as progress:
            payload = run_analysis(
                package_path,
                requested,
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

    _present(miri_ctx, console, output, chosen, payload)
    return payload.results.to_wire()


def _show_plan(miri_ctx: MIRIContext, console: Console, plan: AnalyzePlan) -> None:
    """Print what the analysis would run, having run nothing.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        plan: The plan.
    """
    if miri_ctx.json_output:
        emit_success(plan)
        return
    console.print(f"\n[bold]analyze-code would run on[/bold] {plan.package}:")
    for tool in plan.tools:
        console.print(f"  {tool}")
    if plan.include_miri:
        console.print("  miri (deprecated)")
    console.print(f"\n[yellow]{plan.warning}[/yellow]")
    console.print("[dim]Nothing was run: re-run without --dry-run to analyse.[/dim]")


def _present(
    miri_ctx: MIRIContext,
    console: Console,
    output: Path | None,
    format: AnalysisFormat,
    payload: AnalyzePayload,
) -> None:
    """Write the analysis out in whichever form was asked for.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        output: Where a file-writing format should write.
        format: The requested format.
        payload: What the run produced.
    """
    if miri_ctx.json_output:
        # The shared flag puts the payload on stdout. `--format json`
        # keeps its own behaviour (it writes a file), which is why the
        # two are not folded together here.
        emit_success(payload)
        return

    report = payload.results
    destination = format.destination(output)
    if destination is None:
        _show(miri_ctx, console, format, report)
        return

    FILE_WRITERS[format](report, destination)
    if not miri_ctx.quiet:
        console.print(f"✅ Results saved to: {destination}")


def _show(
    miri_ctx: MIRIContext,
    console: Console,
    format: AnalysisFormat,
    report: AnalysisReport,
) -> None:
    """Print the analysis to the terminal.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        format: A terminal format, `rich` or `table`.
        report: What the run produced.
    """
    if format is AnalysisFormat.TABLE:
        display_table_analysis(console, report)
        return
    display_rich_analysis(console, report, miri_ctx.verbose)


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


# Which writer each file format uses. Defined after the writers it names;
# `AnalysisFormat.destination` decides whether a format writes at all.
FILE_WRITERS: Final[dict[AnalysisFormat, Callable[[AnalysisReport, Path], None]]] = {
    AnalysisFormat.JSON: save_json_analysis,
    AnalysisFormat.CSV: save_csv_analysis,
}
