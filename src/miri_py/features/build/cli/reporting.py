"""What a build run tells the person watching it.

Split out of `build.py` when it crossed the ~700-line cap. These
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
from typing import Final

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from miri_framework.cli.output import emit_success

from ....core.pyproject import PyprojectDocument
from ....core.wheel_path import names_a_wheel
from ..service import BuildPayload, BuildPlan

#: What `[tool.miri.lifecycle] distribution` says when the artifact is
#: not published to a public index.
PRIVATE_DISTRIBUTION: Final[str] = "private"


def _declares_private(plan: BuildPlan) -> bool:
    """Whether the project says it is not publicly published.

    Read from the project rather than guessed at. A private
    distribution has already told us so, and repeating `twine upload`
    at it is the same class of defect as `lifecycle.json` asserting a
    PyPI registry nobody declared.

    Two statements count, because the first one did not reach the teams
    this was written for. `[tool.miri.lifecycle] distribution` is ours,
    and a team that ships no `lifecycle.json` has no reason to have
    written it, so the panel went on naming PyPI at exactly the
    projects that cannot use it. `Private :: Do Not Upload` is the
    classifier a distribution already carries to make an index refuse
    it, costs an adopter nothing, and says the same thing. Reported by
    a second consumer team against 0.11.1.

    Args:
        plan: The build plan, which carries the project path.

    Returns:
        True when the project declares a private distribution by
        either statement.
    """
    document = PyprojectDocument.read(Path(plan.project_path))
    if document is None:
        return False
    if any(
        table is not None and table.forbids_upload()
        for table in (document.project, document.poetry)
    ):
        return True
    if document.miri is None:
        return False
    lifecycle = document.miri.lifecycle
    return bool(lifecycle and lifecycle.distribution == PRIVATE_DISTRIBUTION)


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
    # A project that declared itself private was still told to run
    # `twine upload`, which is the one thing it has decided not to do.
    # The declaration exists — `[tool.miri.lifecycle] distribution` —
    # and suppresses the public claims in `lifecycle.json`; this panel
    # was the last place still assuming PyPI (miri-py #23).
    publish = (
        "3. Share it the way you distribute:\n"
        f"   `pip install {newest}` from wherever you publish it"
        if _declares_private(plan)
        else f"3. Publish to PyPI:\n   `twine upload {newest}`"
    )
    console.print(
        Panel(
            "🎯 **Next Steps:**\n\n"
            "1. Score your MIRI-enhanced wheel:\n"
            f"   `miri score {newest}`\n\n"
            "2. Install and validate:\n"
            f"   `pip install {newest}`\n\n" + publish,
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
