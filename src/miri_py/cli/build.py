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
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_py.core.generator import MetadataGenerator
from miri_py.core.validator import MiriValidator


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
@click.pass_context
def build(
    ctx: click.Context,
    project_path: Path,
    output_dir: Path | None,
    miri_suffix: bool,
    validate_first: bool,
    generate_metadata: bool,
    wheel_only: bool,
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
        console: Console = getattr(ctx.obj, "console", None) or Console()
        verbose: bool = getattr(ctx.obj, "verbose", False)
        quiet: bool = getattr(ctx.obj, "quiet", False)

        # Set default output directory
        if output_dir is None:
            output_dir = project_path / "dist"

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
            if validate_first:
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
            if generate_metadata:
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

            # Build command
            if wheel_only:
                cmd = [
                    sys.executable,
                    "-m",
                    "build",
                    "--wheel",
                    "--outdir",
                    str(output_dir),
                ]
            else:
                cmd = [sys.executable, "-m", "build", "--outdir", str(output_dir)]

            build_result = subprocess.run(
                cmd, cwd=project_path, capture_output=True, text=True
            )

            if build_result.returncode != 0:
                progress.stop()
                console.print("[red]❌ Build failed[/red]")
                console.print(build_result.stderr)
                sys.exit(1)

            progress.update(task, description="✅ Package built")

            # Step 3b: Inject Miri dist-info metadata (AGENT_EXAMPLES.json)
            built_wheels = list(output_dir.glob("*.whl"))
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

            if miri_suffix and built_wheels:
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
                        if "-miri-" in file_path.name and file_path.suffix == ".whl"
                        else "Standard Wheel"
                        if file_path.suffix == ".whl"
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
        if ctx.obj is not None and ctx.obj.verbose:
            console.print_exception()
        else:
            console.print(f"[red]❌ Build error: {e}[/red]")
        sys.exit(1)


# Make command available for import
build_command = build
