"""MIRI build command - Build MIRI-enhanced wheel packages.

The work is `service.BuildJob`: this module asks it to plan or
run, shows its notes and result, and reports its verdict.
"""

from pathlib import Path
from typing import Final

import click
import rich_click as rich_click
from rich.console import Console
from rich.table import Table

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import ErrorCode

from ..service import (
    DETAIL_ERRORS,
    DETAIL_MUST_FAILURES,
    DETAIL_STDERR,
    BuildJob,
    BuildNote,
    BuildRun,
    NoteLevel,
)
from ....core.service import ServiceError
from .reporting import (
    _report_build_configuration,
    _report_build_plan,
    _report_build_result,
)
from miri_framework.cli.output import emit_success, expected_version_option, json_output_option
from ....core.service_bridge import progress_sink, report_service_error

COMMAND_NAME: Final[str] = "build"
# How many validation errors the failure table lists before it
# summarises the rest.
MAX_REPORTED_ERRORS: Final[int] = 5
# How each note level is drawn; DETAIL is shown only with --verbose.
NOTE_STYLES: Final[dict[NoteLevel, str]] = {
    NoteLevel.DETAIL: "[dim]{text}[/dim]",
    NoteLevel.INFO: "[dim]{text}[/dim]",
    NoteLevel.WARNING: "[yellow]⚠️ {text}[/yellow]",
}
# What a person needs after each failure beyond its one-line message.
FAILURE_ADVICE: Final[dict[ErrorCode, str]] = {
    ErrorCode.GENERATION_FAILED: "The wheel was written but ships without those "
    "documents. Run `miri generate` for the reason each one failed.",
    ErrorCode.BUILD_FAILED: "A gate that assessed no artifact cannot report "
    "success. Check the build backend's output above.",
    ErrorCode.VERIFICATION_FAILED: "The wheel was still written so you can "
    "inspect it. Run `miri score` on it for the full report and the fix for "
    "each failure.",
    ErrorCode.VALIDATION_ERROR: "💡 Fix validation errors and try again",
}


@rich_click.command()
@click.option(
    "--project-path",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path.cwd(),
    help="Path to project directory",
    show_default="current directory",
)
@click.option(
    "--output-dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=None,
    help="Output directory for built packages",
    show_default="project/dist",
)
@click.option(
    "--validate-first",
    is_flag=True,
    default=False,
    help="Validate MIRI compliance before building",
)
@click.option(
    "--verify",
    "verify",
    is_flag=True,
    default=False,
    help="Score the built wheel and END THE BUILD when a MUST check "
    "fails. With a previous release to compare against (given by "
    "--previous-release, or the newest older wheel found beside the "
    "output) this is what refuses a release that changed the API and "
    "never said so in the changelog or the migration guide.",
    show_default=True,
)
@click.option(
    "--previous-release",
    "previous_releases",
    type=click.Path(path_type=Path, exists=True),
    multiple=True,
    help="Prior release wheel(s), newest first. Wakes the freshness "
    "checks - silent removals, changelog validity, uncovered delta, "
    "dangling claim - which skip without one. Defaults to the newest "
    "older wheel of the same distribution in the output directory.",
)
@click.option(
    "--attest",
    "attest",
    is_flag=True,
    default=False,
    help="Score the built wheel and write a self-issued conformance "
    "receipt into its dist-info (MIRI-CONFORMANCE.json). The receipt "
    "binds to the wheel's contents, names the checklist commit it was "
    "scored against, and records what the run could see - so a consumer "
    "can tell a stale or copied claim from a current one. It is evidence "
    "the linter ran, never proof the result is favourable.",
    show_default=True,
)
@click.option(
    "--api-graph",
    "api_graph",
    is_flag=True,
    default=False,
    help="Also generate agent-metadata/api-graph.json. WITHDRAWN from the "
    "standard in 0.7.3: its check is a tombstone and the Discovery "
    "Contract's `graph` operation reads the declared code index instead. "
    "The document scores nothing and is no longer part of the metadata "
    "set; the flag remains only for consumers that still read one. "
    "Without it, a graph left over from an earlier release is removed, "
    "so its generated_at cannot go stale against the rest of the set.",
    show_default=True,
)
@click.option(
    "--generate-metadata/--no-generate-metadata",
    "generate_metadata",
    default=True,
    help="Regenerate MIRI metadata before building (always fresh: stale "
    "generated_at stamps in a built wheel fail the build-time-generation "
    "check). Use --no-generate-metadata to build with existing metadata "
    "untouched.",
    show_default=True,
)
@click.option(
    "--wheel-only/--no-wheel-only",
    "wheel_only",
    default=True,
    help="Build the wheel only. Use --no-wheel-only to build an sdist " "alongside it.",
    show_default=True,
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report the build plan without validating, generating, or building.",
)
@expected_version_option
@json_output_option
@click.pass_context
def build(
    ctx: click.Context,
    project_path: Path,
    output_dir: Path | None,
    validate_first: bool,
    verify: bool,
    previous_releases: tuple[Path, ...],
    attest: bool,
    api_graph: bool,
    generate_metadata: bool,
    wheel_only: bool,
    dry_run: bool,
    expected_version: str,
) -> None:
    """🏗️ Build MIRI-enhanced wheel packages.

    Creates wheel packages with integrated MIRI metadata for enhanced
    agent discoverability and compliance.

    **Features:**
    - Generates MIRI metadata automatically
    - Injects AGENT_EXAMPLES.json into dist-info (RECORD-coherent)
    - Optional pre-build validation
    - Comprehensive build reporting

    **Examples:**

        `miri build`                    Build current project with MIRI metadata
        `miri build --validate-first`   Validate compliance before building
        `miri build --output-dir ./pkg` Custom output directory
        `miri build --verify`           Fail the build on a MUST failure
    """
    settings = MIRIContext.of(ctx)
    machine = settings.json_output
    quiet = settings.quiet or machine
    # Everything the build narrates goes to STDERR under --json: stdout
    # holds the envelope alone (MIRI-CLI-008/009).
    console: Console = Console(stderr=True) if machine else settings.console

    try:
        job = BuildJob.prepare(
            project_path,
            output_dir,
            validate_first=validate_first,
            verify=verify,
            previous_releases=previous_releases,
            attest=attest,
            api_graph=api_graph,
            generate_metadata=generate_metadata,
            wheel_only=wheel_only,
            expected_version=expected_version,
        )
    except ServiceError as error:
        report_service_error(settings, error, COMMAND_NAME)

    plan = job.build_plan
    if dry_run:
        _report_build_plan(console, plan, machine)
        return
    if not quiet:
        _report_build_configuration(
            console,
            Path(plan.project_path),
            Path(plan.output_dir),
            generate_metadata,
            validate_first,
            wheel_only,
        )

    try:
        with progress_sink(settings, transient=False) as progress:
            run = job.run(progress)
    except ServiceError as error:
        _show_aborted(console, error, quiet)
        report_service_error(settings, error, COMMAND_NAME)

    _show_notes(console, run, settings.verbose)
    failure = run.failure()
    if not quiet and (
        failure is None or failure.code is not ErrorCode.GENERATION_FAILED
    ):
        _report_build_result(console, plan, list(run.wheels), Path(plan.output_dir))
    if failure is not None:
        _show_failure(console, failure, quiet)
        report_service_error(settings, failure, COMMAND_NAME)
    if machine:
        emit_success(run.payload())


def _show_notes(console: Console, run: BuildRun, verbose: bool) -> None:
    """Print what the steps wanted a person to know.

    Args:
        console: Where to print.
        run: The finished run.
        verbose: Whether to include the detail notes.
    """
    for note in run.notes:
        if note.level is NoteLevel.DETAIL and not verbose:
            continue
        console.print(_styled(note))


def _styled(note: BuildNote) -> str:
    """One note in its level's style.

    Args:
        note: The note.

    Returns:
        The Rich markup.
    """
    return NOTE_STYLES[note.level].format(text=note.text)


def _show_aborted(console: Console, error: ServiceError, quiet: bool) -> None:
    """Print what stopped the run before a wheel existed.

    Args:
        console: Where to print.
        error: Why it stopped.
        quiet: Whether to stay silent.
    """
    if quiet or not error.details:
        return
    errors = error.details.get(DETAIL_ERRORS)
    if isinstance(errors, list):
        table = Table(title="❌ Validation Errors", show_header=True)
        table.add_column("Error", style="red")
        for message in errors[:MAX_REPORTED_ERRORS]:
            table.add_row(str(message))
        if len(errors) > MAX_REPORTED_ERRORS:
            table.add_row(f"... and {len(errors) - MAX_REPORTED_ERRORS} more errors")
        console.print(table)
        console.print(FAILURE_ADVICE[ErrorCode.VALIDATION_ERROR])
    stderr = error.details.get(DETAIL_STDERR)
    if isinstance(stderr, str):
        console.print(stderr)


def _show_failure(console: Console, error: ServiceError, quiet: bool) -> None:
    """Print the MUST failures and what to do, after the result panel.

    Args:
        console: Where to print.
        error: The verdict.
        quiet: Whether to stay silent.
    """
    if quiet:
        return
    failures = (error.details or {}).get(DETAIL_MUST_FAILURES)
    if isinstance(failures, list):
        console.print(
            "\n[red]❌ Verification failed — these MUST checks did not pass:[/red]"
        )
        for failure in failures:
            console.print(f"   [red]{failure}[/red]")
    advice = FAILURE_ADVICE.get(error.code)
    if advice:
        console.print(f"[yellow]{advice}[/yellow]")
