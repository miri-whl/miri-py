"""MIRI score command — standard-conformance checks and the two scores."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Final, NoReturn

import click
from rich.console import Console

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import (
    ErrorCode,
    MachineError,
    OutputFormat,
    emit_error,
    emit_success,
    json_output_option,
    resolve_output_format,
)

from ....constants.cli import ENV_FLAG_ENABLED, ENV_MIRI_EXECUTE
from ....core.service import ServiceError
from ....core.service_bridge import emit_service_error
from ..engine import (
    CheckRegistry,
)
from ..engine.constants import (
    DEFAULT_GATE_LEVEL,
    DEFAULT_HEALTH_PROFILE,
    GATE_LEVELS,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
    MAX_CONFORMANCE,
    NO_CONFORMANCE,
    GateLevel,
)
from ..engine.lint_report import (
    LintReport,
    ReportArtifact,
)
from ..service.execution import (
    ExecutionConsent,
    ExecutionPlan,
    execution_warning,
    plan_execution,
)
from ..service.score import ScoreRun, require_wheels, score_wheel
from .render import (
    render_checks_table,
    render_first_move,
    render_movement,
    render_sections,
    render_substance,
    render_summary,
)

# The default filename a PDF report is written to.
PDF_REPORT_SUFFIX: Final[str] = "-miri-report.pdf"
HTML_REPORT_SUFFIX: Final[str] = "-miri-report.html"
ERROR_DRY_RUN_NEEDS_EXECUTE: Final[str] = (
    "--dry-run previews --execute; without --execute a score runs no code, "
    "so there is nothing to preview"
)


def render_footer(console: Console, report: LintReport) -> None:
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
        [
            OutputFormat.RICH.value,
            OutputFormat.JSON.value,
            OutputFormat.HTML.value,
            OutputFormat.PDF.value,
        ]
    ),
    help="rich console, lint-report-v1 JSON, a standalone HTML report, or "
    "the same report as a branded PDF. HTML needs no browser; PDF needs "
    "Chrome on the machine, so prefer HTML in a hook or on a CI runner.",
)
@click.option(
    "--previous-release",
    "previous_releases",
    type=click.Path(path_type=Path),
    multiple=True,
    help="Prior release wheel(s), newest first; one enables silent-removal "
    "detection, two or more enable the grace-period check.",
)
@click.option(
    "--compare-to",
    "compare_to",
    type=click.Path(path_type=Path),
    default=None,
    help="An earlier lint-report-v1 JSON for this package. The report "
    "then carries what moved since it - which substance rows rose or "
    "fell, what is newly owed, what is cleared - so an iterating "
    "maintainer reads the answer instead of diffing two PDFs. Runs with "
    "different capabilities are flagged as not comparable.",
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
    "--dry-run",
    "dry_run",
    is_flag=True,
    default=False,
    help="With --execute: list the code a run would execute (the package it "
    "imports, the example files it runs, the checks that need it) and run "
    "nothing.",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    default=None,
    # Said "the JSON report" while the example two lines down wrote a
    # PDF. The flag has always honoured --format; only the help was
    # wrong, which is the kind of thing a reader trusts and a test
    # never reads.
    help="Write the report to a file instead of stdout, in whatever "
    "--format selects.",
)
@click.option(
    "--fail-on",
    "fail_on",
    type=click.Choice(GATE_LEVELS),
    default=DEFAULT_GATE_LEVEL,
    help="Which checklist level fails the run. `must` is what the exit "
    "code has always meant. `should` also fails on a SHOULD, for a team "
    "holding a line above the MUST gate.",
    show_default=True,
)
@click.option(
    "--fail-under",
    "fail_under",
    type=click.FloatRange(NO_CONFORMANCE, MAX_CONFORMANCE),
    default=None,
    help="Exit 1 when the Conformance score falls below this. Refused on "
    "an UNDETERMINED verdict, where unassessed MUSTs shrink the "
    "denominator and the percentage flatters the wheel; pass "
    "--allow-undetermined to gate anyway.",
)
@click.option(
    "--allow-undetermined",
    "allow_undetermined",
    is_flag=True,
    default=False,
    help="Let --fail-under run against an UNDETERMINED verdict. The score "
    "is then a percentage of whatever this run could assess.",
)
@json_output_option
@click.pass_context
def score(
    ctx: click.Context,
    wheel_path: Path,
    profile: str,
    method: str,
    output_format: str,
    previous_releases: tuple[Path, ...],
    compare_to: Path | None,
    network: bool,
    execute: bool,
    assume_yes: bool,
    dry_run: bool,
    output: Path | None,
    fail_on: str,
    fail_under: float | None,
    allow_undetermined: bool,
) -> None:
    """🏅 Score a wheel against the MIRI Standard checklist.

    Runs every active check the vendored standard defines — withdrawn
    ones are carried as tombstones and never scored — and reports the
    two scores: Conformance (additive checklist weights, MUST-gated,
    Gold/Silver/Bronze) and Health (severity-graded violations under a
    versioned profile). Checks needing capabilities this run lacks are
    skipped with the standard's reasons — forfeited and reported, never
    silently passed.

    \b
    Beside the scores the report carries the Substance section: a
    cheapest-first work order, a layout card showing what this wheel
    ships against the canonical one, and a per-artifact inventory whose
    What-to-do column states the target, the unit of work and the
    execution contract. Substance is report data, never a score input.

    Examples:
        miri score dist/pkg-1.0.0-py3-none-any.whl
        miri score pkg.whl --format json -o report.json
        miri score pkg.whl --format pdf -o report.pdf
        miri score pkg.whl --profile strict@1
        miri score pkg.whl --compare-to last-report.json   # what moved
        miri score pkg.whl --execute --yes                 # run examples
    """
    miri_ctx = MIRIContext.of(ctx)
    console: Console = miri_ctx.console

    selected = _selected_format(miri_ctx, output_format)

    # Argument validation happens here, not in click's Path(exists=True),
    # so machine callers get the MIRI-CLI-013 error envelope instead of
    # Click prose on stderr.
    try:
        require_wheels(wheel_path, previous_releases)
    except ServiceError as error:
        _fail(ctx, console, error, machine=selected.is_machine())

    if dry_run:
        if not execute:
            raise click.BadOptionUsage("dry_run", ERROR_DRY_RUN_NEEDS_EXECUTE)
        _show_execution_plan(miri_ctx, console, plan_execution(wheel_path))
        return

    try:
        run = score_wheel(
            wheel_path,
            profile=profile,
            method=method,
            previous_releases=previous_releases,
            compare_to=compare_to,
            network=network,
            execute=execute,
            consent=_execute_consent(wheel_path, execute, assume_yes),
        )
    except ServiceError as error:
        _fail(ctx, console, error, machine=selected.is_machine())
    _show_warnings(console, run, selected)
    _write_report(ctx, miri_ctx, run, selected, output)

    try:
        gate = run.gate(
            fail_on=GateLevel(fail_on),
            fail_under=fail_under,
            allow_undetermined=allow_undetermined,
        )
    except ServiceError as error:
        _fail(ctx, console, error, machine=miri_ctx.json_output)
    if gate.message and not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(f"[red]✗ {gate.message}[/red]")
    if gate.exit_code:
        ctx.exit(gate.exit_code)


def _selected_format(miri_ctx: MIRIContext, output_format: str) -> OutputFormat:
    """The format to report in.

    Args:
        miri_ctx: The shared CLI context.
        output_format: The `--format` value.

    Returns:
        The format; the standard `--json` flag (MIRI-CLI-009) selects JSON.
    """
    selected = resolve_output_format(output_format, miri_ctx.json_output)
    if miri_ctx.json_output and selected is OutputFormat.RICH:
        return OutputFormat.JSON
    return selected


def _show_warnings(console: Console, run: ScoreRun, selected: OutputFormat) -> None:
    """Print what the run wants a person to know beside the report.

    On the machine channel warnings go to stderr: a warning is not part
    of the envelope, and stdout stays pure JSON (MIRI-CLI-008/009).

    Args:
        console: Where to print for a person.
        run: The finished run.
        selected: The format the report is in.
    """
    warn_to = Console(stderr=True) if selected.is_machine() else console
    for text in run.warnings():
        warn_to.print(f"[yellow]⚠️ {text}[/yellow]")


def _write_report(
    ctx: click.Context,
    miri_ctx: MIRIContext,
    run: ScoreRun,
    selected: OutputFormat,
    output: Path | None,
) -> None:
    """Write the report in the selected format.

    Args:
        ctx: The click context, for exiting on a render failure.
        miri_ctx: The shared CLI context.
        run: The finished run.
        selected: The format.
        output: Where to write, when the caller named a path.
    """
    console: Console = miri_ctx.console
    report, registry, artifact = run.report, run.registry, run.artifact
    if selected is OutputFormat.PDF:
        _write_pdf(ctx, miri_ctx, console, report, registry, output, artifact)
    elif selected is OutputFormat.HTML:
        _write_html(miri_ctx, console, report, registry, output, artifact)
    elif selected is OutputFormat.JSON:
        _write_json(miri_ctx, console, report, output)
    elif not miri_ctx.quiet:
        render_summary(console, report, registry)
        # Straight after the verdict: see `render_first_move`.
        render_first_move(console, report)
        render_movement(console, report)
        render_sections(console, report)
        render_checks_table(console, registry, run.outcomes)
        render_substance(console, report)
        render_footer(console, report)


def _fail(
    ctx: click.Context, console: Console, error: ServiceError, *, machine: bool
) -> NoReturn:
    """Report a refused run and exit with its status.

    Args:
        ctx: The click context, for exiting.
        console: Where a person reads the refusal.
        error: Why the run was refused.
        machine: Whether the caller reads the error envelope.

    Returns:
        Never returns; the process exits.
    """
    if machine:
        emit_service_error(error)
    console.print(f"[red]✗ {error.message}[/red]")
    ctx.exit(error.exit_code)


def _execute_consent(
    wheel_path: Path, execute: bool, assume_yes: bool
) -> ExecutionConsent:
    """Whether this caller agreed to run the wheel's code.

    `--execute` runs the wheel's code with the caller's privileges, so it
    requires explicit consent on every path: a yes on a terminal, or
    `--yes` / `MIRI_EXECUTE=1` elsewhere. A non-interactive run without
    opt-in is refused by the service, which is the gate the MCP server's
    confirmation token opens too: a stderr warning is not consent.

    Args:
        wheel_path: The wheel whose code would run.
        execute: Whether `--execute` was asked for.
        assume_yes: Whether `--yes` was passed.

    Returns:
        The consent, with how to give it on this front.
    """
    how = f"pass --yes or set {ENV_MIRI_EXECUTE}={ENV_FLAG_ENABLED}"
    if not execute:
        return ExecutionConsent(how=how)
    if assume_yes or os.environ.get(ENV_MIRI_EXECUTE) == ENV_FLAG_ENABLED:
        return ExecutionConsent(granted=True, how=how)
    if not sys.stdin.isatty():
        return ExecutionConsent(how=how)
    click.echo(execution_warning(wheel_path), err=True)
    granted = click.confirm("Execute the wheel's code?", err=True)
    return ExecutionConsent(granted=granted, how=how)


def _show_execution_plan(
    miri_ctx: MIRIContext, console: Console, plan: ExecutionPlan
) -> None:
    """Print what `--execute` would run, having run nothing.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        plan: The plan.
    """
    if miri_ctx.json_output:
        emit_success(plan)
        return
    console.print(f"\n[bold]--execute would import[/bold] {plan.package}")
    console.print(f"[bold]and run {len(plan.examples)} example file(s):[/bold]")
    for example in plan.examples:
        console.print(f"  {example}")
    console.print(f"[dim]for the checks {', '.join(plan.checks)}[/dim]")
    console.print(f"\n[yellow]{plan.warning}[/yellow]")
    console.print("[dim]Nothing was run — re-run without --dry-run to execute.[/dim]")


def _write_pdf(
    ctx: click.Context,
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    registry: CheckRegistry,
    output: Path | None,
    artifact: ReportArtifact,
) -> None:
    """Render the report as a PDF.

    Args:
        ctx: The click context, for exiting on a render failure.
        miri_ctx: The shared CLI context.
        console: Where to print.
        report: The score report.
        registry: The check definitions.
        output: Where to write, when the caller named a path.
        artifact: The wheel scored, whose name and version make the
            default filename.
    """
    from ..engine.pdf_report import PdfRenderError, render_pdf

    target = output or Path(f"{artifact.name}-{artifact.version}{PDF_REPORT_SUFFIX}")
    try:
        render_pdf(report, registry, target)
    except PdfRenderError as failure:
        if miri_ctx.json_output:
            emit_error(
                MachineError.for_code(ErrorCode.RENDER_FAILED, str(failure)),
                exit_code=2,
            )
        console.print(f"[red]{failure}[/red]")
        ctx.exit(2)

    if not miri_ctx.quiet:
        console.print(f"PDF report written to [green]{target}[/green]")


def _write_html(
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    registry: CheckRegistry,
    output: Path | None,
    artifact: ReportArtifact,
) -> None:
    """Write the report as a standalone HTML file.

    The same document the PDF is printed from, written out instead of
    deleted. It needs no browser, which is what makes it the format a
    git hook or a CI job can produce: `--format pdf` requires Chrome on
    the machine, and a runner rarely has one.

    Args:
        miri_ctx: The shared CLI context.
        console: Where to print.
        report: The score report.
        registry: The check definitions.
        output: Where to write, when the caller named a path.
        artifact: The wheel scored, whose name and version make the
            default filename.
    """
    from ..engine.pdf_report import render_html

    target = output or Path(f"{artifact.name}-{artifact.version}{HTML_REPORT_SUFFIX}")
    target.write_text(render_html(report, registry), encoding="utf-8")

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(f"HTML report written to [green]{target}[/green]")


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
