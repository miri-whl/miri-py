"""MIRI init command - Initialize MIRI in projects."""

from pathlib import Path

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.panel import Panel

from ..output import ErrorCode, emit_error, emit_success, json_output_option


class InitPayload(BaseModel):
    """Machine payload for `miri init`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="init")
    project_path: str = Field(default="")
    template: str = Field(default="basic")


@click.command("init")
@click.argument("package_path", type=click.Path(path_type=Path), default=".")
@click.option("--template", type=str, help="Project template to use")
@click.option("--force", is_flag=True, help="Overwrite existing files")
@json_output_option
@click.pass_context
def init(ctx: click.Context, package_path: Path, template: str, force: bool) -> None:
    """🚀 Initialize MIRI in a Python project.

    Sets up MIRI configuration, metadata templates, and project
    structure for agent-friendly package development.

    Examples:
        miri init                    # Initialize in current directory
        miri init ./new-project      # Initialize in specific directory
        miri init --template saas    # Use SAAS template
    """
    miri_ctx = ctx.obj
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

    from ..init import init_command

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
                )
            )
        else:
            emit_error(
                ErrorCode.INIT_FAILED,
                "; ".join(failure_reasons) or "initialization failed",
            )

    if exit_code != 0:
        ctx.exit(1)
