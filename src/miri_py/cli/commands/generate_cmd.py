"""MIRI generate command - Enhanced metadata generation."""

from pathlib import Path

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.panel import Panel

from ...cli.generate import generate_command as original_generate
from ...core.generator import MetadataGenerator, PlannedDocument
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
        exit_code = original_generate(
            project_path=package_path,
            output_dir=output_dir,
            verbose=miri_ctx.verbose,
            quiet=miri_ctx.quiet or machine,
        )
        success = exit_code == 0

        if machine:
            if not success:
                emit_error(
                    ErrorCode.GENERATION_FAILED,
                    f"generation reported failure for {package_path}",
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
