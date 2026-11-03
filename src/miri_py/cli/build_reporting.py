"""What a build run tells the person watching it.

Split out of `cli/build.py` when it crossed the ~700-line cap. These
three functions only render: they decide nothing and change nothing, so
they are the part of that module with no stake in the build's outcome.
The command keeps the decisions.

Every path here goes through Rich, which this project treats as a
feature rather than a detail — `cli/build.py` holds the machine
channel, and mixing the two is how a `--json` run came to print Rich
markup on stdout.
"""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ..linter.wheel_path import names_a_wheel
from .build_models import BuildPayload, BuildPlan
from .output import emit_success


def _report_build_configuration(
    console: Console,
    project_path: Path,
    output_dir: Path,
    generate_metadata: bool,
    validate_first: bool,
    wheel_only: bool,
) -> None:
    """Print what this build is about to do.

    Args:
        console: Where to print.
        project_path: The project root.
        output_dir: Where artifacts will land.
        generate_metadata: Whether metadata will be regenerated.
        validate_first: Whether validation gates the build.
        wheel_only: Whether a source distribution is skipped.
    """
    console.print(
        Panel(
            f"[bold]MIRI Enhanced Build[/bold]\n\n"
            f"📁 Project: {project_path}\n"
            f"📦 Output: {output_dir}\n"
            f"✅ Generate Metadata: {'Yes' if generate_metadata else 'No'}\n"
            f"🔍 Validate First: {'Yes' if validate_first else 'No'}\n"
            f"🚀 Build Type: "
            f"{'Wheel Only' if wheel_only else 'Wheel + Source'}",
            title="🏗️ Build Configuration",
            border_style="blue",
        )
    )


def _report_build_result(
    console: Console,
    plan: BuildPlan,
    built_wheels: list[Path],
    output_dir: Path,
) -> None:
    """Print what the build produced, for a person.

    Args:
        console: Where to print.
        plan: What the build set out to do.
        built_wheels: The wheels this run produced.
        output_dir: Where they landed.
    """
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

    # Show next steps. The wheel is named rather than globbed: `score`
    # takes one WHEEL_PATH and exits 2 on a second argument, and anyone
    # following the release gate keeps the previous wheel in the same
    # directory for --verify to find — so `dist/*.whl` is a command that
    # breaks exactly when the guide said to use it.
    wheels = sorted(
        path for path in all_built_files if path.is_file() and names_a_wheel(path)
    )
    newest = wheels[-1] if wheels else output_dir / "your-wheel.whl"
    console.print(
        Panel(
            "🎯 **Next Steps:**\n\n"
            "1. Score your MIRI-enhanced wheel:\n"
            f"   `miri score {newest}`\n\n"
            "2. Install and validate:\n"
            f"   `pip install {newest}`\n\n"
            "3. Publish to PyPI:\n"
            f"   `twine upload {newest}`",
            title="✨ Success!",
            border_style="green",
        )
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
