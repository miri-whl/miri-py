"""MIRI score command — standard-conformance checks and the two scores."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Final

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ...constants.cli import ENV_FLAG_ENABLED, ENV_MIRI_EXECUTE
from ...linter.checks import CheckRegistry, GradeBand, OutcomeStatus, get_registry
from ...linter.checks.constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
)
from ...linter.checks.context import WheelContext
from ...linter.checks.findings import CheckOutcome
from ...linter.checks.lint_report import LintReport, ReportArtifact
from ...linter.checks.presentation import SectionTier
from ...linter.checks.report import build_lint_report
from ...linter.checks.runner import LinterCapabilities, run_checks
from ...linter.wheel_filename import WheelFilename
from ..main import MIRIContext
from ..output import (
    ErrorCode,
    OutputFormat,
    emit_error,
    json_output_option,
    resolve_output_format,
)

# The default filename a PDF report is written to.
PDF_REPORT_SUFFIX: Final[str] = "-miri-report.pdf"

_STATUS_GLYPHS: Final[dict] = {
    OutcomeStatus.PASSED: "[green]✓ pass[/green]",
    OutcomeStatus.FAILED: "[red]✗ fail[/red]",
    OutcomeStatus.SKIPPED: "[yellow]– skip[/yellow]",
}

CONFORMING_VERDICT: Final[str] = "CONFORMING"
NON_CONFORMING_VERDICT: Final[str] = "NON-CONFORMING"

# `undetermined` is its own answer: the obligation applied, nobody
# checked it, and neither of the other two words is true.
VERDICT_FOR_BAND: Final[dict[str, str]] = {
    GradeBand.UNDETERMINED.value: "UNDETERMINED — a MUST check went unassessed",
}

_BAND_STYLES: Final[dict] = {
    "gold": "bold yellow",
    "silver": "bold white",
    "bronze": "bold dark_orange",
    "non-conforming": "bold red",
}


def _artifact_of(wheel_path: Path) -> ReportArtifact:
    """What the wheel says it is.

    Was `_artifact_identity`, returning only a name and a version — so
    the report could say which package it had scored and nothing about
    what that package is. The rest of the block is METADATA quoted back.

    Args:
        wheel_path: The wheel being scored.

    Returns:
        The artifact block, with identity from METADATA when readable
        and from the filename otherwise.
    """
    context = WheelContext(wheel_path)
    # Fall back to the filename only when the wheel does not declare its
    # own identity. A name that is not a PEP 427 wheel name yields no
    # fallback rather than a guess: reading component one as a version
    # is how an interpreter tag became a version elsewhere.
    filename = WheelFilename.of(wheel_path)
    fallback_name = filename.distribution if filename else wheel_path.stem
    fallback_version = filename.version if filename else "unknown"
    return ReportArtifact(
        name=context.declared_name or fallback_name,
        version=context.declared_version or fallback_version,
        summary=context.declared_summary,
        author=context.declared_author,
        license=context.declared_license,
        requires_python=context.declared_requires_python,
        homepage=context.declared_homepage,
    )


def _render_summary(
    console: Console, report: LintReport, registry: CheckRegistry
) -> None:
    """Render the two-score summary panel.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document.
        registry: The vendored definitions (names for the MUST failures).
    """
    conformance = report.scores.conformance_detail
    health = report.scores.health_detail
    band = conformance.band
    band_style = _BAND_STYLES.get(band, "bold")
    # Three states, not two. A forfeited MUST leaves the artifact
    # neither known to conform nor known to fail, and printing
    # NON-CONFORMING for it would assert a failure nobody established.
    verdict = VERDICT_FOR_BAND.get(
        conformance.band,
        CONFORMING_VERDICT if conformance.is_conforming else NON_CONFORMING_VERDICT,
    )
    lines = [
        f"Conformance: [bold]{conformance.score}[/bold]/100 "
        f"([{band_style}]{band.upper()}[/{band_style}]) — {verdict}",
        f"Health:      [bold]{health.score}[/bold]/100 "
        f"via {health.method}/{health.profile} "
        f"({health.violation_count} violation(s))",
    ]
    if conformance.must_failures:
        lines.append("[red]MUST failures — non-conforming regardless of score:[/red]")
        lines.extend(
            f"  [red]•[/red] {check_id} — {registry.get(check_id).name}"
            for check_id in conformance.must_failures
        )
    if conformance.forfeited:
        lines.append(
            f"[yellow]Forfeited (skipped):[/yellow] "
            f"{len(conformance.forfeited)} check(s)"
        )
    console.print(
        Panel(
            "\n".join(lines),
            title=f"MIRI Score — {report.artifact.name} " f"{report.artifact.version}",
            border_style=band_style.split()[-1],
        )
    )


_SECTION_BAR_WIDTH: Final[int] = 24
_FULL_BAR: Final[float] = 100.0


def _render_sections(console: Console, report: LintReport) -> None:
    """Render the per-section score bars.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document (its ``sections`` array).
    """
    sections = report.sections
    if not sections:
        return
    table = Table(
        title="Section Scores",
        show_header=True,
        header_style="bold cyan",
        expand=False,
    )
    table.add_column("Section")
    table.add_column("Score", justify="right")
    table.add_column("")
    for section in sections:
        percent = section.percent
        style = SectionTier.for_percent(percent).color
        filled = round(_SECTION_BAR_WIDTH * percent / _FULL_BAR)
        bar = "█" * filled + "░" * (_SECTION_BAR_WIDTH - filled)
        table.add_row(
            section.category,
            f"{section.earned} / {section.possible}",
            f"[{style}]{bar}[/{style}]",
        )
    console.print(table)


def _render_checks_table(
    console: Console, registry: CheckRegistry, outcomes: list
) -> None:
    """Render the per-check results grouped by checklist category.

    Args:
        console: The Rich console to print to.
        registry: The vendored definitions (names, categories, weights).
        outcomes: One outcome per active check.
    """
    by_id = {outcome.check_id: outcome for outcome in outcomes}
    table = Table(show_header=True, header_style="bold cyan", expand=False)
    table.add_column("Check", style="dim")
    table.add_column("Name")
    table.add_column("Lvl", justify="center")
    table.add_column("Wt", justify="right")
    table.add_column("Result", justify="left")
    table.add_column("Detail", overflow="fold", max_width=48)

    previous_category: str | None = None
    for definition in registry.active():
        outcome: CheckOutcome = by_id[definition.id]
        if definition.category != previous_category:
            table.add_section()
            table.add_row(f"[bold]{definition.category}[/bold]", "", "", "", "", "")
            previous_category = definition.category
        # The same three branches the PDF renderer computes, and they
        # disagreed about the words: this printed the skip reason's
        # enum value with underscores swapped — "condition not
        # applicable", "network" — where the PDF said "not applicable"
        # and named the flag that would answer it. The reason describes
        # itself now, and both renderers say the same thing.
        detail = outcome.detail()
        table.add_row(
            definition.id,
            definition.name,
            definition.level.initial,
            str(definition.weight),
            _STATUS_GLYPHS[outcome.status],
            detail,
        )
    console.print(table)


def _render_footer(console: Console, report: LintReport) -> None:
    """Render the provenance footer.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document.
    """
    checklist = report.checklist
    # Labelled. This read "Checklist 0.2-draft @ cc5d0a4fece9 · miri-py
    # 0.2.0", which puts the checklist's version beside the tool's with
    # nothing saying which is which, and omits the one a reader is most
    # likely to want: the MIRI Standard release being scored against.
    console.print(
        f"[dim]MIRI Standard {checklist.standard_version} · "
        f"checklist {checklist.checklist_version} @ "
        f"{checklist.checks_commit_sha[:12]} · "
        f"scored by {report.linter.name} {report.linter.version} · "
        f"run {report.generated_at}[/dim]"
    )


@click.command("score")
@click.argument("wheel_path", type=click.Path(path_type=Path))
@click.option(
    "--profile",
    default=DEFAULT_HEALTH_PROFILE,
    show_default=True,
    type=click.Choice(sorted(HEALTH_PROFILES)),
    help="Versioned severity-weight profile for the health score.",
)
@click.option(
    "--method",
    default=HEALTH_METHOD_WEIGHTED_LINEAR,
    show_default=True,
    type=click.Choice(list(HEALTH_METHODS)),
    help="Health-score method; annex methods are declared with their "
    "parameters in the report (no naked scores).",
)
@click.option(
    "--format",
    "output_format",
    default=OutputFormat.RICH.value,
    show_default=True,
    type=click.Choice(
        [OutputFormat.RICH.value, OutputFormat.JSON.value, OutputFormat.PDF.value]
    ),
    help="rich console, lint-report-v1 JSON, or a branded PDF report.",
)
@click.option(
    "--previous-release",
    "previous_releases",
    type=click.Path(path_type=Path),
    multiple=True,
    help="Prior release wheel(s), newest first; one enables silent-removal "
    "detection (MIRI-PY-030), two or more enable the grace-period check "
    "(MIRI-PY-034).",
)
@click.option(
    "--network",
    is_flag=True,
    default=False,
    help="Enable the network capability: verify attestations, VEX, and "
    "security-policy URLs against live endpoints.",
)
@click.option(
    "--execute",
    is_flag=True,
    default=False,
    help="RUNS THE WHEEL'S CODE with your privileges, filesystem, and "
    "environment in a child process — not a sandbox; the network block is "
    "best-effort and bypassable. Use a disposable container for untrusted "
    "wheels. Prompts for confirmation on a terminal (--yes skips).",
)
@click.option(
    "--yes",
    "assume_yes",
    is_flag=True,
    default=False,
    help="Skip the --execute confirmation prompt (for scripts and CI).",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    default=None,
    help="Write the JSON report to a file instead of stdout.",
)
@json_output_option
@click.pass_context
def score(
    ctx: click.Context,
    wheel_path: Path,
    profile: str,
    method: str,
    output_format: str,
    previous_releases: tuple,
    network: bool,
    execute: bool,
    assume_yes: bool,
    output: Path | None,
) -> None:
    """🏅 Score a wheel against the MIRI Standard checklist.

    Runs all 40 standard-defined checks (MIRI-PY-001…040) and reports the
    two scores: Conformance (additive checklist weights, MUST-gated,
    Gold/Silver/Bronze) and Health (severity-graded violations under a
    versioned profile). Checks needing capabilities this run lacks are
    skipped with the standard's reasons — forfeited and reported, never
    silently passed.

    \b
    Examples:
        miri score dist/pkg-1.0.0-py3-none-any.whl
        miri score pkg.whl --format json -o report.json
        miri score pkg.whl --format pdf -o report.pdf
        miri score pkg.whl --profile strict@1
    """
    miri_ctx = MIRIContext.of(ctx)
    console: Console = miri_ctx.console

    # The standard `--json` flag (MIRI-CLI-009) selects the JSON format.
    selected = resolve_output_format(output_format, miri_ctx.json_output)
    if miri_ctx.json_output and selected is OutputFormat.RICH:
        selected = OutputFormat.JSON

    # Argument validation happens here, not in click's Path(exists=True),
    # so machine callers get the MIRI-CLI-013 error envelope instead of
    # Click prose on stderr.
    missing = [path for path in (wheel_path, *previous_releases) if not path.is_file()]
    if missing:
        message = f"not a wheel file: {missing[0]}"
        if selected.is_machine():
            emit_error(ErrorCode.INVALID_PACKAGE_PATH, message, exit_code=2)
        console.print(f"[red]✗ {message}[/red]")
        ctx.exit(2)

    # --execute runs the wheel's code with the caller's privileges; that
    # requires explicit consent on EVERY path: an interactive yes on a
    # terminal, or --yes / MIRI_EXECUTE=1 elsewhere. A non-interactive run
    # without opt-in ABORTS — a stderr warning is not consent.
    env_consent = os.environ.get(ENV_MIRI_EXECUTE) == ENV_FLAG_ENABLED
    if execute and not assume_yes and not env_consent:
        _require_execute_consent(ctx, wheel_path, selected)

    registry = get_registry()
    outcomes = run_checks(
        wheel_path,
        registry,
        LinterCapabilities(execution=execute, network=network),
        previous_wheel_paths=list(previous_releases),
    )
    artifact = _artifact_of(wheel_path)
    report = build_lint_report(
        outcomes,
        registry,
        artifact.name,
        artifact.version,
        profile=profile,
        method=method,
        artifact=artifact,
    )

    if selected is OutputFormat.PDF:
        _write_pdf(
            ctx,
            miri_ctx,
            console,
            report,
            registry,
            output,
            artifact.name,
            artifact.version,
        )
    elif selected is OutputFormat.JSON:
        _write_json(miri_ctx, console, report, output)
    elif not miri_ctx.quiet:
        _render_summary(console, report, registry)
        _render_sections(console, report)
        _render_checks_table(console, registry, outcomes)
        _render_footer(console, report)

    # Exit 1 means the artifact was found wanting, so it is reserved for
    # a MUST that actually FAILED. `undetermined` is not
    # non-conformance: the obligation applied and nobody checked it, and
    # reporting that as a failure asserts something no one established.
    # This follows the tri-state `check-update` already uses, where an
    # offline run answers `update_available: null` and exits 0 —
    # not knowing is a successful answer (MIRI-CLI-027). The verdict
    # line says UNDETERMINED; the exit code does not overstate it.
    if report.scores.conformance_detail.must_failures:
        ctx.exit(1)


def _require_execute_consent(
    ctx: click.Context, wheel_path: Path, selected: OutputFormat
) -> None:
    """Refuse `--execute` unless the caller has consented on this path.

    `--execute` runs the wheel's code with the caller's privileges, so
    it requires explicit consent on EVERY path: an interactive yes on a
    terminal, or `--yes` / `MIRI_EXECUTE=1` elsewhere. A non-interactive
    run without opt-in aborts — a stderr warning is not consent.

    Args:
        ctx: The click context, for exiting.
        wheel_path: The wheel whose code would run.
        selected: The output format, which decides how a refusal is
            reported.
    """
    warning = (
        f"--execute will RUN CODE FROM {wheel_path.name} with your "
        "privileges, filesystem, and environment. The network block is "
        "best-effort and bypassable; use a disposable container for "
        "untrusted wheels."
    )

    if sys.stdin.isatty():
        click.echo(warning, err=True)
        if not click.confirm("Execute the wheel's code?", err=True):
            ctx.exit(2)
        return

    message = (
        "refusing --execute on a non-interactive run without "
        f"explicit consent: pass --yes or set {ENV_MIRI_EXECUTE}="
        f"{ENV_FLAG_ENABLED}. {warning}"
    )
    if selected.is_machine():
        emit_error(ErrorCode.EXECUTE_NOT_CONFIRMED, message, exit_code=2)
    click.echo(f"error: {message}", err=True)
    ctx.exit(2)


def _write_pdf(
    ctx: click.Context,
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    registry: CheckRegistry,
    output: Path | None,
    name: str,
    version: str,
) -> None:
    """Render the report as a PDF.

    Args:
        ctx: The click context, for exiting on a render failure.
        miri_ctx: The shared CLI context.
        console: Where to print.
        report: The score report.
        registry: The check definitions.
        output: Where to write, when the caller named a path.
        name: The distribution name, for the default filename.
        version: Its version, likewise.
    """
    from ...linter.checks.pdf_report import PdfRenderError, render_pdf

    target = output or Path(f"{name}-{version}{PDF_REPORT_SUFFIX}")
    try:
        render_pdf(report, registry, target)
    except PdfRenderError as failure:
        if miri_ctx.json_output:
            emit_error(ErrorCode.RENDER_FAILED, str(failure), exit_code=2)
        console.print(f"[red]{failure}[/red]")
        ctx.exit(2)

    if not miri_ctx.quiet:
        console.print(f"PDF report written to [green]{target}[/green]")


def _write_json(
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    output: Path | None,
) -> None:
    """Write the report as JSON, to a file or to stdout.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        report: The score report.
        output: Where to write, when the caller named a path.
    """
    document = json.dumps(report.as_document(), indent=2)
    if output is None:
        click.echo(document)
        return

    output.write_text(document + "\n")
    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(f"Report written to [green]{output}[/green]")
