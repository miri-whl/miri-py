#!/usr/bin/env python3
"""
MIRI Build Command

Creates MIRI-enhanced wheel packages with integrated metadata and validation.
"""

import subprocess
import sys
import time
from pathlib import Path
from typing import Final

import click
import rich_click as rich_click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_py.core.generator import MetadataGenerator, PlannedDocument
from miri_py.core.json_types import JsonObject
from miri_py.core.validator import MiriValidator

from ..constants.files import ProjectDirectory
from .build_models import BuildPayload as BuildPayload
from .build_models import BuildPlan as BuildPlan
from .build_reporting import (
    _report_build_configuration,
    _report_build_plan,
    _report_build_result,
)
from .build_steps import attest_wheels, enhance_dist_info
from .main import MIRIContext
from .output import (
    ErrorCode,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
)

# The PEP 427 build tag a MIRI-enhanced wheel carries.
# `--miri-suffix` copied each wheel to `pkg-1.0-miri-py3-none-any.whl`.
# PEP 427 requires a build tag to begin with a digit, so that filename is
# invalid — a packaging conformance tool must not be able to emit one.
# Miri-ness is detectable from the wheel's own metadata, which is the
# standard's mechanism and needs no filename convention.

# How many validation errors the failure table lists before it
# summarises the rest.
MAX_REPORTED_ERRORS: Final[int] = 5

# Slack on the "was this file written by this run" comparison. Some
# filesystems record modification times to the second, so a wheel
# written in the same second the build started can carry a stamp just
# below it.
MTIME_GRANULARITY_SECONDS: Final[float] = 2.0


def _run_validation(project_path: Path, progress: Progress, console: Console) -> None:
    """Refuse to build a project that does not validate.

    Args:
        project_path: The project root.
        progress: The progress display to report into.
        console: Where to print the failure table.

    Raises:
        SystemExit: When validation fails. A build must not produce an
            artifact from a project that did not pass.
    """
    task = progress.add_task("🔍 Validating MIRI compliance...", total=None)
    result = MiriValidator().validate_project(project_path)

    if result.is_compliant:
        progress.update(task, description="✅ Validation passed")
        return

    progress.stop()
    console.print("[red]❌ Validation failed. Build aborted.[/red]")

    table = Table(title="❌ Validation Errors", show_header=True)
    table.add_column("Error", style="red")
    for error in result.errors[:MAX_REPORTED_ERRORS]:
        table.add_row(error)
    if len(result.errors) > MAX_REPORTED_ERRORS:
        table.add_row(f"... and {len(result.errors) - MAX_REPORTED_ERRORS} more errors")
    console.print(table)
    console.print("\n💡 [yellow]Fix validation errors and try again[/yellow]")
    sys.exit(1)


def _generate_metadata(
    project_path: Path,
    progress: Progress,
    console: Console,
    verbose: bool,
    include_api_graph: bool = False,
    machine: bool = False,
) -> dict[str, bool]:
    """Regenerate the agent metadata the wheel will carry.

    Always forced: build-time metadata must carry build-time
    `generated_at` stamps, or the built wheel fails MIRI-PY-011.

    Args:
        project_path: The project root.
        progress: The progress display.
        console: Where to print a failure.
        verbose: Whether to show the traceback.
        include_api_graph: Also build the relationship graph over the
            declared surface. The generator has always been able to;
            until now no build flag reached it, so a project could only
            ship one by generating it separately.
        machine: Whether to emit a machine-channel error too. Under
            `--json` every exit owes the caller an envelope, and a bare
            `sys.exit` leaves stdout holding nothing a parser can read.

    Returns:
        Each planned document and whether it was written. Reported
        rather than raised, because the wheel is still built: the same
        reasoning the MUST-failure path already applies, that an
        artifact you can open is how you find out what went wrong. The
        run still exits nonzero.

        The whole verdict rather than the failures alone, because
        GENERATION_FAILED's own suggestions tell a caller to "see
        `written` and `failed`", and `build --json` was emitting
        neither while `generate --json` emitted both (miri-py #48
        item 1).

    Raises:
        SystemExit: When generation raises outright, which leaves no
            per-document verdict to report.
    """
    task = progress.add_task("📋 Generating MIRI metadata...", total=None)
    try:
        written = MetadataGenerator(project_path).generate_all_metadata(
            include_api_graph=include_api_graph
        )
    except Exception as error:
        progress.stop()
        if machine:
            emit_error(
                ErrorCode.GENERATION_FAILED,
                f"metadata generation failed: {error}",
                command="build",
            )
        console.print(f"[red]❌ Metadata generation failed: {error}[/red]")
        if verbose:
            console.print_exception()
        sys.exit(1)
    # `generate_all_metadata` catches each writer and RETURNS a
    # per-document verdict; it does not raise. Only the exception path
    # above was handled here, so a document that failed to write was
    # invisible: `miri generate` reported GENERATION_FAILED and exit 1
    # on a tree where `miri build --json` reported `ok: true` and exit
    # 0, then shipped a wheel missing that document (miri-py #44).
    # `miri generate` decides with `all(results.values())`, and one
    # command's verdict on one tree should not depend on which command
    # asked.
    failed = sorted(name for name, ok in written.items() if not ok)
    if failed:
        progress.update(task, description="⚠️ MIRI metadata incomplete")
        return written
    progress.update(task, description="✅ MIRI metadata generated")
    return written


def _run_build_command(
    plan: "BuildPlan",
    project_path: Path,
    output_dir: Path,
    progress: Progress,
    console: Console,
    machine: bool,
) -> None:
    """Run the build, exactly as the plan described it.

    The command comes from the plan verbatim: a dry run that reported one
    invocation and a real run that made another would be the divergence
    MIRI-CLI-039 rejects.

    Args:
        plan: What this build intends to do.
        project_path: Where to run it.
        output_dir: Where artifacts land.
        progress: The progress display.
        console: Where to print a failure.
        machine: Whether to emit a machine-channel error too.

    Raises:
        SystemExit: When the build command fails.
    """
    task = progress.add_task("🏗️ Building package...", total=None)
    output_dir.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        plan.build_command, cwd=project_path, capture_output=True, text=True
    )
    if result.returncode != 0:
        progress.stop()
        if machine:
            emit_error(
                ErrorCode.BUILD_FAILED,
                f"build exited {result.returncode}",
                command="build",
            )
        console.print("[red]❌ Build failed[/red]")
        console.print(result.stderr)
        sys.exit(1)

    progress.update(task, description="✅ Package built")


def _wheels_this_run_built(
    plan: "BuildPlan", output_dir: Path, started_at: float
) -> list[Path]:
    """The wheels this invocation produced, and only those.

    A wheel counted as this run's only when its path had not been there
    before — but a rebuild of an unchanged version writes the same
    filename, so from the second build onward every wheel looked
    pre-existing. The list came back empty, `_enhance_dist_info` looped
    over nothing, reported "Dist-info enhanced", and shipped a wheel
    with no `AGENT_EXAMPLES.json` in it: MIRI-PY-016 is a MUST, so the
    artifact scored NON-CONFORMING while the build said it succeeded.

    An overwritten wheel is one this invocation produced. Modification
    time says so; the path check stays for a filesystem whose timestamps
    are too coarse to separate the two.

    Args:
        plan: Carries what was already present before the build.
        output_dir: Where artifacts land.
        started_at: When the build command started, as a monotonic-safe
            wall clock reading.

    Returns:
        The wheels this run wrote.
    """
    already_there = set(plan.existing_artifacts)
    return [
        wheel
        for wheel in output_dir.glob("*.whl")
        if str(wheel) not in already_there
        or wheel.stat().st_mtime >= started_at - MTIME_GRANULARITY_SECONDS
    ]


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
    try:
        settings = MIRIContext.of(ctx)
        console: Console = settings.console
        verbose: bool = settings.verbose
        machine: bool = settings.json_output
        quiet: bool = settings.quiet or machine
        # Everything the build narrates goes to STDERR under --json.
        # `quiet` silenced the result panel but not the step notes, so
        # `build --verify --json --previous-release <wheel>` printed
        # "Comparing against ..." and the same-version warning on
        # stdout, ahead of the envelope, and json.loads(stdout) failed.
        # MIRI-CLI-008/009 reserve stdout for the envelope alone.
        if machine:
            console = Console(stderr=True)

        # Both paths are resolved before anything uses them, because the
        # build backend runs with `cwd=project_path` and is handed
        # `--outdir`. A relative `--output-dir` is then resolved by the
        # CHILD against the project, not by us against where the user
        # stood: `miri build --project-path p` put the wheel in
        # `p/p/dist` while this process looked in `p/dist`, found
        # nothing, and reported "Wheel verified" with an exit of 0 on a
        # package that fails a MUST. That is the form
        # check-before-you-push.md recommends for a project below the
        # repo root (miri-py #43).
        project_path = project_path.resolve()
        if output_dir is None:
            output_dir = project_path / ProjectDirectory.DIST
        else:
            output_dir = output_dir.resolve()

        plan = _plan_build(
            project_path=project_path,
            output_dir=output_dir,
            validate_first=validate_first,
            generate_metadata=generate_metadata,
            wheel_only=wheel_only,
        )
        if expected_version:
            guard_expected_version(
                expected_version,
                MetadataGenerator(project_path).recorded_version(),
                command="build",
                target=f"{project_path}'s agent metadata",
            )

        if dry_run:
            _report_build_plan(console, plan, machine)
            return

        # Show build configuration
        if not quiet:
            _report_build_configuration(
                console,
                project_path,
                output_dir,
                generate_metadata,
                validate_first,
                wheel_only,
            )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            disable=quiet,
        ) as progress:
            if plan.validate_first:
                _run_validation(project_path, progress, console)

            documents: dict[str, bool] = {}
            if plan.generate_metadata:
                documents = _generate_metadata(
                    project_path, progress, console, verbose, api_graph, machine
                )

            started_at = time.time()
            _run_build_command(
                plan, project_path, output_dir, progress, console, machine
            )

            built_wheels = _wheels_this_run_built(plan, output_dir, started_at)
            enhance_dist_info(built_wheels, progress, console, verbose)
            must_failures: list[str] = []
            if attest or verify:
                must_failures = attest_wheels(
                    built_wheels,
                    progress,
                    console,
                    verbose,
                    previous_releases,
                    attest=attest,
                )

            progress.stop()

        # A document that failed to write is a failure of the build
        # whether or not --verify was asked for, because the wheel then
        # ships without it. It is reported HERE rather than at the
        # generation step so the wheel still exists to be inspected,
        # which is the same reasoning the MUST-failure path below
        # applies, and so that --verify gets to name the MUST the
        # missing document causes (miri-py #44).
        undocumented = sorted(name for name, ok in documents.items() if not ok)
        if undocumented:
            if machine:
                left_behind: JsonObject = {
                    "written": [*sorted(name for name, ok in documents.items() if ok)],
                    "failed": [*undocumented],
                }
                emit_error(
                    ErrorCode.GENERATION_FAILED,
                    f"metadata generation failed for {', '.join(undocumented)}",
                    details=left_behind,
                    command="build",
                )
                sys.exit(1)
            console.print(
                f"\n[red]❌ Metadata generation failed for "
                f"{', '.join(undocumented)}[/red]"
            )
            console.print(
                "[yellow]The wheel was written but ships without those "
                "documents. Run `miri generate` for the reason each one "
                "failed.[/yellow]"
            )
            sys.exit(1)

        # Step 5: report, and only then declare success.
        #
        # ORDER IS THE WHOLE POINT HERE. `emit_success` used to run
        # first in machine mode and return, so both guards below were
        # unreachable under `--json`: a wheel failing a MUST exited 0
        # with `"ok": true`, and so did a run that built no wheel at
        # all. The human channel exited 1 on the same tree. That is
        # miri-py #49, and it is the same defect as #44 — a verdict
        # computed and then thrown away — reintroduced in the other
        # channel by the fix for #44. A verdict is not a presentation
        # concern, so it is settled before either channel speaks.
        if not quiet:
            _report_build_result(console, plan, built_wheels, output_dir)

        # A gate that checked nothing has not passed. `must_failures` is
        # empty both when every MUST passed and when there was no wheel
        # to ask, and only the first is a success.
        if (verify or attest) and not built_wheels:
            nothing = f"no wheel was built in {output_dir}, so nothing was verified"
            if machine:
                emit_error(ErrorCode.BUILD_FAILED, nothing, command="build")
            console.print(f"\n[red]❌ {nothing.capitalize()}[/red]")
            console.print(
                "[yellow]A gate that assessed no artifact cannot report "
                "success. Check the build backend's output above.[/yellow]"
            )
            sys.exit(1)

        # The wheel is kept even when verification fails: an artifact you
        # can open is how you find out WHY it failed, and deleting it
        # would leave the maintainer with an exit code and nothing to
        # inspect. CI reads the exit code and does not publish.
        if verify and must_failures:
            if machine:
                # The failures are listed, not just counted. A caller
                # that has to re-run `miri score` to learn which MUST
                # failed has been told less than the human channel
                # printed, which was the ask on #49.
                failed: JsonObject = {"must_failures": list(must_failures)}
                # VERIFICATION_FAILED, not BUILD_FAILED: the build
                # produced the wheel and the comment above says it is
                # deliberately kept. Reporting BUILD_FAILED here told a
                # producer that no artifact was produced while their
                # wheel sat on disk beside the message, because
                # BUILD_FAILED's suggestions say exactly that.
                emit_error(
                    ErrorCode.VERIFICATION_FAILED,
                    f"{len(must_failures)} MUST check(s) did not pass",
                    details=failed,
                    command="build",
                )
            console.print(
                "\n[red]❌ Verification failed — these MUST checks did not "
                "pass:[/red]"
            )
            for failure in must_failures:
                console.print(f"   [red]{failure}[/red]")
            console.print(
                "[yellow]The wheel was still written so you can inspect it. "
                "Run `miri score` on it for the full report and the fix for "
                "each failure.[/yellow]"
            )
            sys.exit(1)

        if machine:
            emit_success(
                BuildPayload(
                    dry_run=False,
                    plan=plan,
                    artifacts=sorted(str(path) for path in built_wheels),
                )
            )
            return

        # Return success
        sys.exit(0)

    except KeyboardInterrupt:
        console.print("\n[yellow]⏹️ Build cancelled by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        if MIRIContext.of(ctx).verbose:
            console.print_exception()
        else:
            console.print(f"[red]❌ Build error: {e}[/red]")
        sys.exit(1)


# Make command available for import
build_command = build


def _plan_build(
    project_path: Path,
    output_dir: Path,
    validate_first: bool,
    generate_metadata: bool,
    wheel_only: bool,
) -> BuildPlan:
    """Settle every decision this build will make.

    Args:
        project_path: The project to build.
        output_dir: Where artifacts land.
        validate_first: Whether to validate before building.
        generate_metadata: Whether to regenerate metadata first.
        wheel_only: Whether to skip the sdist.

    Returns:
        The plan. The metadata step borrows the generator's own plan
        rather than guessing at it, so a dry run names the documents the
        generator would actually write.
    """
    command = [sys.executable, "-m", "build"]
    if wheel_only:
        command.append("--wheel")
    command.extend(["--outdir", str(output_dir)])

    documents: list[PlannedDocument] = []
    if generate_metadata:
        try:
            documents = list(MetadataGenerator(project_path).plan_metadata())
        except Exception:
            # A project the generator cannot read is a real build
            # failure, but it is not this function's to report: the run
            # raises it with context. An empty list here says only that
            # the plan could not be enumerated.
            documents = []

    return BuildPlan(
        project_path=str(project_path),
        output_dir=str(output_dir),
        validate_first=validate_first,
        generate_metadata=generate_metadata,
        metadata_documents=documents,
        build_command=command,
        existing_artifacts=sorted(str(path) for path in output_dir.glob("*.whl"))
        if output_dir.is_dir()
        else [],
    )
