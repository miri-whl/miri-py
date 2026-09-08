#!/usr/bin/env python3
"""
MIRI Build Command

Creates MIRI-enhanced wheel packages with integrated metadata and validation.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import click
import rich_click as rich_click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_py.core.generator import MetadataGenerator, PlannedDocument
from miri_py.core.validator import MiriValidator

from ..constants.files import ProjectDirectory
from ..linter.wheel_path import names_a_wheel
from .main import MIRIContext
from .output import (
    ErrorCode,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
)


class BuildPlan(BaseModel):
    """Every decision a build run makes, settled before it makes any.

    The executor reads its branches from here rather than re-deriving
    them, so `--dry-run` reporting this plan is reporting the run itself
    — not a parallel description of it that can drift (MIRI-CLI-039).
    """

    model_config = ConfigDict(frozen=True)

    project_path: str = Field(default="")
    output_dir: str = Field(default="")
    validate_first: bool = Field(default=False)
    generate_metadata: bool = Field(default=False)
    metadata_documents: list[PlannedDocument] = Field(default_factory=list)
    build_command: list[str] = Field(default_factory=list)
    enhance_dist_info: bool = Field(default=True)
    miri_suffix: bool = Field(default=False)
    existing_artifacts: list[str] = Field(default_factory=list)

    def steps(self) -> list[str]:
        """The run's steps in order, for a human reading a dry run.

        Returns:
            One line per step this build would perform.
        """
        lines: list[str] = []
        if self.validate_first:
            lines.append("validate MIRI compliance; abort the build if it fails")
        if self.generate_metadata:
            lines.append(
                f"regenerate {len(self.metadata_documents)} metadata document(s) "
                "with build-time stamps"
            )
        lines.append(f"run: {' '.join(self.build_command)}")
        if self.enhance_dist_info:
            lines.append("inject AGENT_EXAMPLES.json into the new wheel's dist-info")
        if self.miri_suffix:
            lines.append("copy each new wheel to a '-miri-' suffixed name")
        return lines


class BuildPayload(BaseModel):
    """Machine payload for `miri build`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="build")
    dry_run: bool = Field(default=False)
    plan: BuildPlan = Field(default_factory=BuildPlan)
    artifacts: list[str] = Field(default_factory=list)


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
    "--miri-suffix",
    is_flag=True,
    default=False,
    help="Add '-miri' to the wheel filename. WARNING: produces a "
    "PEP 427-invalid build tag (must start with a digit); Miri-ness is "
    "detectable from the wheel's own metadata, which is the standard's "
    "mechanism. Off by default.",
    show_default=True,
)
@click.option(
    "--validate-first",
    is_flag=True,
    default=False,
    help="Validate MIRI compliance before building",
)
@click.option(
    "--generate-metadata",
    is_flag=True,
    default=True,
    help="Regenerate MIRI metadata before building (always fresh: stale "
    "generated_at stamps in a built wheel fail MIRI-PY-011). Use "
    "--no-generate-metadata to build with existing metadata untouched.",
    show_default=True,
)
@click.option(
    "--wheel-only",
    is_flag=True,
    default=True,
    help="Build wheel only (skip sdist)",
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
    miri_suffix: bool,
    validate_first: bool,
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
        `miri build --no-miri-suffix`   Build without -miri suffix
        `miri build --output-dir ./pkg` Custom output directory
    """
    try:
        settings = MIRIContext.of(ctx)
        console: Console = settings.console
        verbose: bool = settings.verbose
        machine: bool = settings.json_output
        quiet: bool = settings.quiet or machine

        # Set default output directory
        if output_dir is None:
            output_dir = project_path / ProjectDirectory.DIST

        plan = _plan_build(
            project_path=project_path,
            output_dir=output_dir,
            miri_suffix=miri_suffix,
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
            console.print(
                Panel(
                    f"[bold]MIRI Enhanced Build[/bold]\n\n"
                    f"📁 Project: {project_path}\n"
                    f"📦 Output: {output_dir}\n"
                    f"🏷️  MIRI Suffix: {'Yes' if miri_suffix else 'No'}\n"
                    f"✅ Generate Metadata: {'Yes' if generate_metadata else 'No'}\n"
                    f"🔍 Validate First: {'Yes' if validate_first else 'No'}\n"
                    f"🚀 Build Type: "
                    f"{'Wheel Only' if wheel_only else 'Wheel + Source'}",
                    title="🏗️ Build Configuration",
                    border_style="blue",
                )
            )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            disable=quiet,
        ) as progress:
            # Step 1: Optional validation
            if plan.validate_first:
                task = progress.add_task("🔍 Validating MIRI compliance...", total=None)
                validator = MiriValidator()
                result = validator.validate_project(project_path)

                if not result.is_compliant:
                    progress.stop()
                    console.print("[red]❌ Validation failed. Build aborted.[/red]")

                    # Show validation errors in a table
                    table = Table(title="❌ Validation Errors", show_header=True)
                    table.add_column("Error", style="red")
                    for error in result.errors[:5]:  # Show first 5 errors
                        table.add_row(error)
                    if len(result.errors) > 5:
                        table.add_row(f"... and {len(result.errors) - 5} more errors")

                    console.print(table)
                    console.print(
                        "\n💡 [yellow]Fix validation errors and try again[/yellow]"
                    )
                    sys.exit(1)

                progress.update(task, description="✅ Validation passed")

            # Step 2: Generate MIRI metadata. Always force: build-time
            # metadata must carry build-time generated_at stamps, or the
            # built wheel fails MIRI-PY-011 (build-time freshness).
            if plan.generate_metadata:
                task = progress.add_task("📋 Generating MIRI metadata...", total=None)
                try:
                    generator = MetadataGenerator(project_path, force=True)
                    generator.generate_all_metadata()
                    progress.update(task, description="✅ MIRI metadata generated")
                except Exception as e:
                    progress.stop()
                    console.print(f"[red]❌ Metadata generation failed: {e}[/red]")
                    if verbose:
                        console.print_exception()
                    sys.exit(1)

            # Step 3: Build the package
            task = progress.add_task("🏗️ Building package...", total=None)

            # Ensure output directory exists
            output_dir.mkdir(parents=True, exist_ok=True)

            # The command the plan named, verbatim: a dry run that
            # reported one invocation and a real run that made another
            # would be the divergence MIRI-CLI-039 rejects.
            build_result = subprocess.run(
                plan.build_command, cwd=project_path, capture_output=True, text=True
            )

            if build_result.returncode != 0:
                progress.stop()
                if machine:
                    emit_error(
                        ErrorCode.BUILD_FAILED,
                        f"build exited {build_result.returncode}",
                        command="build",
                    )
                console.print("[red]❌ Build failed[/red]")
                console.print(build_result.stderr)
                sys.exit(1)

            progress.update(task, description="✅ Package built")

            # Step 3b: Inject Miri dist-info metadata (AGENT_EXAMPLES.json).
            # Only into wheels THIS run produced. Globbing the output
            # directory would rewrite artifacts from earlier builds that
            # this invocation was never asked to touch.
            built_wheels = [
                wheel
                for wheel in output_dir.glob("*.whl")
                if str(wheel) not in set(plan.existing_artifacts)
            ]
            task = progress.add_task("🧬 Enhancing wheel dist-info...", total=None)
            try:
                from ..core.wheel_enhancer import enhance_wheel

                for wheel_path in built_wheels:
                    enhance_wheel(wheel_path)
                progress.update(task, description="✅ Dist-info enhanced")
            except Exception as e:
                progress.update(task, description="⚠️ Dist-info enhancement skipped")
                if verbose:
                    console.print(f"[yellow]Enhancement warning: {e}[/yellow]")

            # Step 4: Rename wheel with MIRI suffix if requested
            miri_wheels = []

            if plan.miri_suffix and built_wheels:
                task = progress.add_task("🏷️ Adding MIRI suffix...", total=None)

                for wheel_path in built_wheels:
                    if "-miri-" not in wheel_path.name:  # Don't double-suffix
                        # Parse wheel name: package-version-python-abi-platform.whl
                        name_parts = wheel_path.stem.split("-")
                        if len(name_parts) >= 5:
                            package = name_parts[0]
                            version = name_parts[1]
                            python_tag = name_parts[2]
                            abi_tag = name_parts[3]
                            platform_tag = "-".join(name_parts[4:])

                            # Create MIRI-enhanced name
                            miri_name = (
                                f"{package}-{version}-miri-{python_tag}-"
                                f"{abi_tag}-{platform_tag}.whl"
                            )
                            miri_path = output_dir / miri_name

                            # Copy (don't move) to preserve original
                            shutil.copy2(wheel_path, miri_path)
                            miri_wheels.append(miri_path)

                            if verbose:
                                console.print(f"   🔄 {wheel_path.name} → {miri_name}")

                progress.update(task, description="✅ MIRI wheels created")

            progress.stop()

        # Step 5: Show build results
        if machine:
            emit_success(
                BuildPayload(
                    dry_run=False,
                    plan=plan,
                    artifacts=sorted(
                        str(path) for path in [*built_wheels, *miri_wheels]
                    ),
                )
            )
            return

        if not quiet:
            result_table = Table(title="🎉 Build Results", show_header=True)
            result_table.add_column("File", style="cyan")
            result_table.add_column("Type", style="green")
            result_table.add_column("Size", style="yellow")

            all_built_files = list(output_dir.glob("*"))
            for file_path in sorted(all_built_files):
                if file_path.is_file():
                    size_mb = file_path.stat().st_size / (1024 * 1024)
                    file_type = (
                        "MIRI Wheel"
                        if "-miri-" in file_path.name and names_a_wheel(file_path)
                        else "Standard Wheel"
                        if names_a_wheel(file_path)
                        else "Source Distribution"
                        if file_path.suffix == ".gz"
                        else "Other"
                    )

                    result_table.add_row(file_path.name, file_type, f"{size_mb:.2f} MB")

            console.print(result_table)

            # Show next steps
            console.print(
                Panel(
                    "🎯 **Next Steps:**\n\n"
                    "1. Score your MIRI-enhanced wheel:\n"
                    f"   `miri score {output_dir}/*.whl`\n\n"
                    "2. Install and validate:\n"
                    f"   `pip install {output_dir}/*.whl`\n\n"
                    "3. Publish to PyPI:\n"
                    f"   `twine upload {output_dir}/*.whl`",
                    title="✨ Success!",
                    border_style="green",
                )
            )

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
    miri_suffix: bool,
    validate_first: bool,
    generate_metadata: bool,
    wheel_only: bool,
) -> BuildPlan:
    """Settle every decision this build will make.

    Args:
        project_path: The project to build.
        output_dir: Where artifacts land.
        miri_suffix: Whether to also emit `-miri-` named copies.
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
            documents = list(
                MetadataGenerator(project_path, force=True).plan_metadata()
            )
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
        miri_suffix=miri_suffix,
        existing_artifacts=sorted(str(path) for path in output_dir.glob("*.whl"))
        if output_dir.is_dir()
        else [],
    )


def _report_build_plan(console: Console, plan: BuildPlan, machine: bool) -> None:
    """Print the plan, having built nothing.

    Args:
        console: The Rich console.
        plan: The settled build plan.
        machine: Whether to emit the machine payload instead.
    """
    if machine:
        emit_success(BuildPayload(dry_run=True, plan=plan))
        return

    console.print(
        Panel(
            f"[bold]Would build[/bold] {plan.project_path}\n"
            f"[bold]Into[/bold] {plan.output_dir}",
            title="🏗️ Build plan — nothing will be written",
            border_style="yellow",
        )
    )
    for index, step in enumerate(plan.steps(), start=1):
        console.print(f"  {index}. {step}")
    if plan.metadata_documents:
        console.print("\n[dim]Metadata documents that would be regenerated:[/dim]")
        for document in plan.metadata_documents:
            console.print(f"  [dim]· {document.name} ({document.action.value})[/dim]")
    if plan.existing_artifacts:
        console.print(
            f"\n[dim]{len(plan.existing_artifacts)} wheel(s) already in the output "
            "directory would be left untouched.[/dim]"
        )
