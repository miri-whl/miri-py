"""MIRI init command - Initialize MIRI in projects."""

from pathlib import Path

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.panel import Panel

from ..init import InitPlan
from ..main import MIRIContext
from ..output import (
    ErrorCode,
    emit_error,
    emit_success,
    expected_version_option,
    guard_expected_version,
    json_output_option,
)


class InitPayload(BaseModel):
    """Machine payload for `miri init`.

    Attributes:
        dry_run: Always present, so a caller reading the payload alone
            can tell a preview from a report of work done.
        planned: What the run would create, or did.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="init")
    project_path: str = Field(default="")
    template: str = Field(default="basic")
    dry_run: bool = Field(default=False)
    planned: list[InitPlan] = Field(default_factory=list)


@click.command("init")
@click.argument("package_path", type=click.Path(path_type=Path), default=".")
@click.option("--template", type=str, help="Project template to use")
@click.option("--force", is_flag=True, help="Overwrite existing files")
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Report what would be created without creating anything.",
)
@expected_version_option
@json_output_option
@click.pass_context
def init(
    ctx: click.Context,
    package_path: Path,
    template: str,
    force: bool,
    dry_run: bool,
    expected_version: str,
) -> None:
    """🚀 Initialize MIRI in a Python project.

    Sets up MIRI configuration, metadata templates, and project
    structure for agent-friendly package development.

    Examples:
        miri init                    # Initialize in current directory
        miri init ./new-project      # Initialize in specific directory
        miri init --dry-run          # Show what would be created
        miri init --template saas    # Use SAAS template
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    json_mode = miri_ctx.json_output

    if not miri_ctx.quiet and not json_mode:
        console.print(
            Panel(
                f"🚀 [bold cyan]MIRI Project Initialization[/bold cyan]\n"
                f"Path: [green]{package_path}[/green]\n"
                f"Template: [yellow]{template or 'default'}[/yellow]",
                title="Initialization Started",
                border_style="cyan",
            )
        )

    from ...core.generator import MetadataGenerator
    from ..init import init_command, plan_init

    if expected_version:
        try:
            recorded = MetadataGenerator(
                project_path=package_path.resolve()
            ).recorded_version()
        except Exception:
            recorded = ""
        guard_expected_version(
            expected_version,
            recorded,
            command="init",
            target=f"{package_path}'s agent metadata",
        )

    if dry_run:
        _report_init_plan(ctx, package_path, template or "basic")
        return

    failure_reasons: list = []
    exit_code = init_command(
        template=template or "basic",
        force=force,
        verbose=miri_ctx.verbose,
        project_path=package_path.resolve(),
        quiet=json_mode,
        failure_reasons=failure_reasons,
    )

    if json_mode:
        if exit_code == 0:
            emit_success(
                InitPayload(
                    project_path=str(package_path.resolve()),
                    template=template or "basic",
                    planned=list(
                        plan_init(
                            package_path.resolve(),
                            _package_name_for(package_path.resolve()),
                            template or "basic",
                        )
                    ),
                )
            )
        else:
            emit_error(
                ErrorCode.INIT_FAILED,
                "; ".join(failure_reasons) or "initialization failed",
            )

    if exit_code != 0:
        ctx.exit(1)


def _package_name_for(project_path: Path) -> str:
    """The package `init` would operate on.

    Args:
        project_path: The project root.

    Returns:
        The detected package name, or the directory name when detection
        finds nothing — the same fallback `init_command` uses.
    """
    from ..init import _detect_package_name

    return _detect_package_name(project_path) or project_path.name.replace("-", "_")


def _report_init_plan(ctx: click.Context, package_path: Path, template: str) -> None:
    """Print what a real run would create, having created nothing.

    Args:
        ctx: The click context carrying the shared CLI context.
        package_path: The project root.
        template: The chosen project template.
    """
    from ..init import plan_init

    miri_ctx = MIRIContext.of(ctx)
    resolved = package_path.resolve()
    package_name = _package_name_for(resolved)
    plan = list(plan_init(resolved, package_name, template))

    if miri_ctx.json_output:
        emit_success(
            InitPayload(
                project_path=str(resolved),
                template=template,
                dry_run=True,
                planned=plan,
            )
        )
        return

    console = miri_ctx.console
    if not plan:
        console.print(
            f"[yellow]No package directory found under {resolved} — "
            "init would have nothing to set up.[/yellow]"
        )
        return
    console.print(f"\n[bold]Would set up[/bold] {package_name} in {resolved}")
    for entry in plan:
        console.print(
            f"  [cyan]{entry.action():>10}[/cyan]  {entry.kind.value:<10} "
            f"{Path(entry.path).relative_to(resolved)}"
        )
    console.print(
        f"\n[dim]{len(plan)} entry(s) planned. Nothing was created — "
        "re-run without --dry-run to apply.[/dim]"
    )
