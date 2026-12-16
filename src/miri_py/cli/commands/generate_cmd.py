"""MIRI generate command - Enhanced metadata generation."""

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel

from ...cli.generate import generate_command as original_generate
from ...core.generator import MetadataGenerator, PlannedAction, PlannedDocument
from ..main import MIRIContext
from ..output import (
    ErrorCode,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
)


class GeneratePayload(BaseModel):
    """Machine payload for `miri generate`.

    Attributes:
        dry_run: Whether this was a preview. The field is always present
            so a caller reading the payload alone can tell a plan from a
            report of work done — the two carry the same `planned` list
            by construction, and without this they would be
            indistinguishable.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="generate")
    package: str = Field(default="")
    output_dir: str = Field(default="")
    dry_run: bool = Field(default=False)
    planned: list[PlannedDocument] = Field(default_factory=list)
    written: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)


@click.command("generate")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option("--template", type=str, help="Template to use for generation")
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    help="Output directory (default: the package's agent-metadata/)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would be written without writing anything.",
)
@expected_version_option
@json_output_option
@click.pass_context
def generate(
    ctx: click.Context,
    package_path: Path,
    template: str,
    output_dir: Path,
    dry_run: bool,
    expected_version: str,
) -> bool:
    """🛠️ Generate MIRI metadata for packages.

    Generates comprehensive MIRI metadata including manifests,
    usage patterns, and migration guides.

    With `--dry-run` it reports the same plan the real run executes —
    both read it from the generator, so the preview cannot describe work
    the run does not do.

    Examples:
        miri generate ./my-package
        miri generate ./pkg --dry-run
        miri generate ./pkg --expected-version 0.2.0
        miri generate ./pkg --template saas
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    machine = miri_ctx.json_output

    if not miri_ctx.quiet and not machine:
        console.print(
            Panel(
                f"🛠️ [bold cyan]MIRI Metadata Generation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]"
                + (
                    "\n[yellow]dry run — nothing will be written[/yellow]"
                    if dry_run
                    else ""
                ),
                title="Generation Started",
                border_style="cyan",
            )
        )

    try:
        planner = MetadataGenerator(project_path=package_path, output_dir=output_dir)
        plan = list(planner.plan_metadata())
    except Exception as e:
        if machine:
            emit_error(
                ErrorCode.GENERATION_FAILED,
                f"cannot plan generation for {package_path}: {e}",
                command="generate",
            )
        console.print(f"❌ [red]Generation error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        ctx.exit(1)

    guard_expected_version(
        expected_version,
        planner.recorded_version(),
        command="generate",
        target=str(planner.output_dir / "lifecycle.json"),
    )

    if dry_run:
        _report_plan(ctx, plan, package_path, planner.output_dir)
        return True

    try:
        started_at = time.time()
        exit_code = original_generate(
            project_path=package_path,
            output_dir=output_dir,
            verbose=miri_ctx.verbose,
            quiet=miri_ctx.quiet or machine,
        )
        success = exit_code == 0

        if machine:
            if not success:
                left_behind = _documents_on_disk(plan, planner, started_at)
                emit_error(
                    ErrorCode.GENERATION_FAILED,
                    f"generation reported failure for {package_path}",
                    details=left_behind.model_dump(),
                    command="generate",
                )
            emit_success(
                GeneratePayload(
                    package=str(package_path),
                    output_dir=str(planner.output_dir),
                    dry_run=False,
                    planned=plan,
                    written=[entry.name for entry in plan],
                )
            )
            return True

        if not miri_ctx.quiet:
            if success:
                console.print("✅ [green]Generation completed![/green]")
                _offer_discoverability(console, planner)
            else:
                console.print("❌ [red]Generation failed[/red]")

        if not success:
            ctx.exit(1)

    except Exception as e:
        if machine:
            emit_error(
                ErrorCode.GENERATION_FAILED,
                f"generation failed for {package_path}: {e}",
                command="generate",
            )
        console.print(f"❌ [red]Generation error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        ctx.exit(1)
    return True


#: Some filesystems record modification times to the second, so a
#: document written in the same second the run started can carry a
#: stamp just below it. Same allowance `cli/build.py` makes for
#: wheels, and the same reason.
_MTIME_GRANULARITY_SECONDS: Final[float] = 2.0


def _offer_discoverability(console: Console, planner: MetadataGenerator) -> None:
    """Offer the one line that makes a wheel say it ships metadata.

    An agent reading a package looks at the package docstring first,
    then the wheel's metadata, then the README. None of them mentioned
    MIRI, so a reader who had not been told miri existed never ran
    `miri consume` at all and read the source as usual (reported as C5
    by a consuming agent). `agent-metadata/README.md` is found too
    late to fix that: it is inside the directory you have to know
    about already.

    Offered rather than applied. The package docstring and the
    distribution's description are the publisher's own words, and
    editing them without being asked is not this command's business.

    Args:
        console: Where to write.
        planner: The generation planner, for the import name.
    """
    # `package_dir` is narrowed in the generator's constructor, which
    # raises when no package directory is found, so there is nothing
    # to guard against here.
    import_name = planner.package_dir.name
    line = f"This package ships agent metadata: run `miri consume {import_name}`"
    console.print("\n[bold]Make it discoverable[/bold] [dim](optional, one line)[/dim]")
    console.print(
        "  An agent reads the package docstring and the distribution "
        "description before it finds\n  `agent-metadata/`. Neither mentions "
        "miri unless you say so. Add:",
        highlight=False,
    )
    console.print(f"\n    [cyan]{line}[/cyan]\n")
    console.print(
        f"  to [bold]{import_name}/__init__.py[/bold]'s module docstring, and "
        "to your long description\n  (the README your packaging metadata "
        "points at). Both travel in the wheel.",
        highlight=False,
    )


class DocumentsOnDisk(BaseModel):
    """What a failed generation run left behind.

    Was `tuple[list[str], list[str]]`, unpacked by position and then
    rebuilt as a dict with the two key names spelled again by hand. The
    field names are the published `details` keys of GENERATION_FAILED,
    which its suggestions tell a caller to read.

    Attributes:
        written: Documents this run wrote, sorted.
        failed: Documents absent or untouched, sorted.
    """

    model_config = ConfigDict(frozen=True)

    written: list[str]
    failed: list[str]


def _documents_on_disk(
    plan: Sequence[PlannedDocument],
    planner: MetadataGenerator,
    started_at: float,
) -> DocumentsOnDisk:
    """Which planned documents this run actually wrote, and which it did not.

    A failed run told a caller nothing about the tree it had just
    changed. The suggestion said documents "written before the failure"
    were on disk, which misdescribes it twice over: generation does not
    stop at a failure, so what is on disk is partial throughout rather
    than complete up to a point, and `_miri.py` plus the appended
    discovery block in `__init__.py` are changes a caller believing the
    tree untouched would not look for (miri-py #29).

    Read from the filesystem rather than from the generator, because
    the command holds its own `MetadataGenerator` instance and the one
    that ran is out of reach. What is on disk is also the more useful
    answer: it is what the caller has to deal with.

    `started_at` separates a document this run wrote from one that was
    already there and failed to regenerate. Modification times are
    recorded to the second on some filesystems, so the comparison
    allows the same granularity `_wheels_this_run_built` does for
    wheels.

    Args:
        plan: The documents this run intended to write.
        planner: A generator over the same project, for its paths.
        started_at: When the run began, as `time.time()`.

    Returns:
        The names written by this run, and the names that are absent or
        untouched. Both sorted, so a reader diffing two runs sees only
        what moved.
    """
    written: list[str] = []
    failed: list[str] = []
    for entry in plan:
        if entry.action is PlannedAction.REMOVE:
            continue
        path = planner.output_dir / entry.name
        if entry.name.endswith(".py"):
            path = planner.package_dir / entry.name
        fresh = (
            path.exists()
            and path.stat().st_mtime >= started_at - _MTIME_GRANULARITY_SECONDS
        )
        (written if fresh else failed).append(entry.name)
    return DocumentsOnDisk(written=sorted(written), failed=sorted(failed))


def _report_plan(
    ctx: click.Context,
    plan: list[PlannedDocument],
    package_path: Path,
    output_dir: Path,
) -> None:
    """Print the plan a real run would execute, having written nothing.

    Args:
        ctx: The click context carrying the shared CLI context.
        plan: The planned documents, from the generator.
        package_path: The project being generated for.
        output_dir: Where the metadata would land.
    """
    miri_ctx = MIRIContext.of(ctx)
    if miri_ctx.json_output:
        emit_success(
            GeneratePayload(
                package=str(package_path),
                output_dir=str(output_dir),
                dry_run=True,
                planned=plan,
            )
        )
        return

    console = miri_ctx.console
    console.print(f"\n[bold]Would write into[/bold] {output_dir}")
    for entry in plan:
        verb = "overwrite" if entry.is_overwrite() else entry.action.value
        console.print(
            f"  [cyan]{verb:>14}[/cyan]  {entry.name}  [dim]({entry.reason})[/dim]"
        )
    console.print(
        f"\n[dim]{len(plan)} document(s) planned. Nothing was written — "
        "re-run without --dry-run to apply.[/dim]"
    )
