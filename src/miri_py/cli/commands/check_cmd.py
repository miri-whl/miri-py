"""MIRI check command - Quick health check."""

from pathlib import Path

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.panel import Panel

from ...core.validator import MiriValidator
from ..main import MIRIContext
from ..output import emit_success, json_output_option


class CheckPayload(BaseModel):
    """Machine payload for `miri check`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="check")
    package_path: str = Field(default="")
    is_compliant: bool = Field(default=False)
    compliance_level: str = Field(default="none")
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


@click.command("check")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@json_output_option
@click.pass_context
def check(ctx: click.Context, package_path: Path) -> bool:
    """🔍 Quick package health check.

    Performs a fast health check of the package structure and basic
    MIRI compliance without running full validation.

    Examples:
        miri check ./my-package
        miri check ./my-package --json
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                f"🔍 [bold cyan]Quick Health Check[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Check Started",
                border_style="cyan",
            )
        )

    validator = MiriValidator()
    result = validator.quick_check(package_path.resolve())

    if miri_ctx.json_output:
        emit_success(
            CheckPayload(
                package_path=str(package_path),
                is_compliant=result.is_compliant,
                compliance_level=str(result.compliance_level),
                errors=list(result.errors),
                warnings=list(result.warnings),
            )
        )
    elif not miri_ctx.quiet:
        status = (
            "✅ [green]COMPLIANT[/green]"
            if result.is_compliant
            else "❌ [red]NON-COMPLIANT[/red]"
        )
        console.print(
            f"{status}  Compliance level: [bold]{result.compliance_level}[/bold]"
        )
        # Left as two loops rather than routed through
        # `result.message_groups()`: a quick check deliberately shows
        # errors and warnings only, and suggestions would be noise here.
        # Using the grouping method and then filtering it back down would
        # re-decide outside the owner which groups exist, which is the
        # thing the method exists to stop.
        for error in result.error_messages():
            console.print(f"  [red]✗[/red] {error}")
        for warning in result.warning_messages():
            console.print(f"  [yellow]⚠[/yellow] {warning}")

    ctx.exit(0 if result.is_compliant else 1)
