"""MIRI score command — standard-conformance checks and the two scores."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Final

import click
from rich.console import Console

from miri_framework.engine.models import Level
from miri_framework.engine.policy import get_policy
from miri_framework.scoring import GradeBand

from ...constants.cli import ENV_FLAG_ENABLED, ENV_MIRI_EXECUTE
from ...linter.checks import (
    CheckOutcome,
    CheckRegistry,
    OutcomeStatus,
    SkipReason,
    get_registry,
)
from ...linter.checks.constants import (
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
from ...linter.checks.context import WheelContext
from ...linter.checks.lint_report import (
    LintReport,
    ReportArtifact,
    RunRecord,
)
from ...linter.checks.report import build_lint_report
from ...linter.checks.runner import LinterCapabilities, run_checks
from ...linter.checks.substance import (
    CONDITION_NOT_APPLICABLE,
    CONDITION_UNDETERMINED,
    measure_substance,
)
from ...linter.wheel_filename import WheelFilename
from ..main import MIRIContext
from ..output import (
    ErrorCode,
    OutputFormat,
    emit_error,
    json_output_option,
    resolve_output_format,
)
from ..previous_release import previous_release_warning
from .score_render import (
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


def _earlier_report(path: Path | None, console: Console) -> LintReport | None:
    """Read a prior report to measure movement against.

    A missing or malformed prior is a warning, never a failure: the
    run that matters is this one, and refusing to score because an old
    file moved would be the tail wagging the dog.

    Args:
        path: The report JSON named by --compare-to.
        console: Where to warn.

    Returns:
        The parsed report, or None.
    """
    if path is None:
        return None
    if not path.is_file():
        console.print(f"[yellow]no report at {path}; scoring without a delta[/yellow]")
        return None
    try:
        return LintReport.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as error:
        console.print(
            f"[yellow]{path} is not a readable lint-report-v1 "
            f"({error}); scoring without a delta[/yellow]"
        )
        return None


def _document_conditions(outcomes: list) -> dict[str, str]:
    """What each conditional document's governing check decided.

    A document whose check reports its condition absent is not owed,
    and a work order that demands it anyway contradicts the check table
    printed a page later. Which check governs which document is family
    policy (relations.yaml), not something this module decides.

    Args:
        outcomes: This run's check outcomes.

    Returns:
        Artifact name to verdict — "not_applicable" when the standard
        says it is not owed, "undetermined" when this run could not
        tell. Documents whose check reached a verdict are absent from
        the mapping and stay plainly owed.
    """
    governed = get_policy().conditional_documents
    verdicts: dict[str, str] = {}
    for outcome in outcomes:
        artifact = governed.get(outcome.check_id)
        if artifact is None or outcome.status is not OutcomeStatus.SKIPPED:
            continue
        verdicts[artifact] = (
            CONDITION_NOT_APPLICABLE
            if outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
            else CONDITION_UNDETERMINED
        )
    return verdicts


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
        import_name=context.package_import_name,
        version=context.declared_version or fallback_version,
        summary=context.declared_summary,
        author=context.declared_author,
        license=context.declared_license,
        requires_python=context.declared_requires_python,
        homepage=context.declared_homepage,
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
    previous_releases: tuple,
    compare_to: Path | None,
    network: bool,
    execute: bool,
    assume_yes: bool,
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

    # The same-version warning was wired into `miri build` only, so the
    # command most people score with took `--previous-release` at its
    # word and said nothing (miri-py #51, second round). On the machine
    # channel it goes to stderr: a warning is not part of the envelope,
    # and stdout stays pure JSON (MIRI-CLI-008/009).
    warn_to = Console(stderr=True) if selected.is_machine() else console
    run_warnings = [
        text
        for prior in previous_releases
        if (text := previous_release_warning(wheel_path, prior))
    ]
    for text in run_warnings:
        warn_to.print(f"[yellow]⚠️ {text}[/yellow]")

    registry = get_registry()
    outcomes = run_checks(
        wheel_path,
        registry,
        LinterCapabilities(execution=execute, network=network),
        previous_wheel_paths=list(previous_releases),
    )
    artifact = _artifact_of(wheel_path)
    # The coverage lenses ride the report beside the score, so 99%
    # can never be read alone (report data, never a score input).
    substance = measure_substance(
        WheelContext(wheel_path),
        executed=execute,
        conditions=_document_conditions(outcomes),
    )
    earlier = _earlier_report(compare_to, console)
    report = build_lint_report(
        outcomes,
        registry,
        artifact.name,
        artifact.version,
        run=RunRecord(
            execution=execute,
            network=network,
            previous_releases=len(previous_releases),
        ),
        compare_to=earlier,
        profile=profile,
        method=method,
        substance=substance,
        artifact=artifact,
    )
    if run_warnings:
        # Attached rather than passed through `build_lint_report`: these
        # are conditions of the invocation, not of the checks, and the
        # builder reads outcomes. Absent when empty, so no consumer sees
        # a new key unless there is something in it.
        report = report.model_copy(update={"warnings": run_warnings})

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
    elif selected is OutputFormat.HTML:
        _write_html(
            miri_ctx, console, report, registry, output, artifact.name, artifact.version
        )
    elif selected is OutputFormat.JSON:
        _write_json(miri_ctx, console, report, output)
    elif not miri_ctx.quiet:
        render_summary(console, report, registry)
        # Straight after the verdict: see `render_first_move`.
        render_first_move(console, report)
        render_movement(console, report)
        render_sections(console, report)
        render_checks_table(console, registry, outcomes)
        render_substance(console, report)
        render_footer(console, report)

    _apply_gates(
        ctx,
        miri_ctx,
        console,
        report,
        outcomes,
        registry,
        fail_on,
        fail_under,
        allow_undetermined,
    )


def _should_failures(
    outcomes: list[CheckOutcome], registry: CheckRegistry
) -> list[str]:
    """SHOULD checks that failed on this run.

    The report publishes `must_failures` and nothing equivalent for
    SHOULD, so this reads the outcomes. The level comes from the
    registry, never from a local judgement.

    Args:
        outcomes: Every check's result.
        registry: The vendored definitions.

    Returns:
        The failing SHOULD check ids, sorted.
    """
    return sorted(
        outcome.check_id
        for outcome in outcomes
        if outcome.status is OutcomeStatus.FAILED
        and registry.get(outcome.check_id).level is Level.SHOULD
    )


def _apply_gates(
    ctx: click.Context,
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    fail_on: str,
    fail_under: float | None,
    allow_undetermined: bool,
) -> None:
    """Decide the exit code.

    Exit 1 means the artifact was found wanting, so it is reserved for a
    check that actually FAILED. `undetermined` is not non-conformance:
    the obligation applied and nobody checked it, and reporting that as
    a failure asserts something no one established. This follows the
    tri-state `check-update` already uses, where an offline run answers
    `update_available: null` and exits 0 — not knowing is a successful
    answer (MIRI-CLI-027). The verdict line says UNDETERMINED; the exit
    code does not overstate it.

    With no flags this is exactly the MUST gate it has always been.

    Args:
        ctx: The click context, for exiting.
        miri_ctx: The shared CLI context.
        console: Where to print.
        report: The score report.
        outcomes: Every check's result, for the SHOULD level.
        registry: The vendored definitions.
        fail_on: The checklist level that fails the run.
        fail_under: A Conformance floor, when the caller set one.
        allow_undetermined: Whether to gate on an unassessable score.
    """
    failures = list(report.scores.conformance_detail.must_failures)
    if fail_on == GateLevel.SHOULD:
        failures.extend(_should_failures(outcomes, registry))

    if failures:
        ctx.exit(1)

    if fail_under is None:
        return

    scores = report.scores
    # A percentage of a denominator that unassessed MUSTs have shrunk
    # flatters the wheel: a run that could assess five points and passed
    # them all reads 100. Refusing is the difference between a floor and
    # a number that happens to be high.
    if scores.grade == GradeBand.UNDETERMINED.value and not allow_undetermined:
        message = (
            f"--fail-under {fail_under:g} cannot be applied to an "
            f"UNDETERMINED verdict: {len(scores.conformance_detail.undetermined)} "
            "check(s) went unassessed, so the score is a percentage of "
            f"{scores.effective_denominator:g} assessed points rather than of "
            "the checklist. Supply the missing capabilities "
            "(--execute, --previous-release) or pass --allow-undetermined."
        )
        if miri_ctx.json_output:
            emit_error(ErrorCode.USAGE_ERROR, message, exit_code=2)
        console.print(f"[red]✗ {message}[/red]")
        ctx.exit(2)

    if scores.conformance < fail_under:
        if not miri_ctx.quiet and not miri_ctx.json_output:
            console.print(
                f"[red]✗ Conformance {scores.conformance:g} is below the floor "
                f"of {fail_under:g} "
                f"({scores.earned:g} of {scores.effective_denominator:g} "
                "assessed points).[/red]"
            )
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


def _write_html(
    miri_ctx: MIRIContext,
    console: Console,
    report: LintReport,
    registry: CheckRegistry,
    output: Path | None,
    name: str,
    version: str,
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
        name: The distribution name, for the default filename.
        version: Its version, likewise.
    """
    from ...linter.checks.pdf_report import render_html

    target = output or Path(f"{name}-{version}{HTML_REPORT_SUFFIX}")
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
