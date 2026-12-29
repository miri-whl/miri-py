"""MIRI validate command - Package validation (enhanced from existing)."""

from pathlib import Path

import click
from rich.markup import escape
from rich.panel import Panel

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import json_output_option

from ....core.deprecations import deprecation_warning
from .run import validate_command as original_validate


@click.command("validate")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option("--strict", is_flag=True, help="Use strict validation mode")
@click.option("--output", "-o", type=click.Path(path_type=Path), help="Output file")
@click.option(
    "--fix-auto",
    is_flag=True,
    help="Deprecated: it has fixed nothing since the validator's messages "
    "changed. Run `miri init` to create the missing scaffold files.",
)
@json_output_option
@click.pass_context
def validate(
    ctx: click.Context,
    package_path: Path,
    strict: bool,
    output: Path | None,
    fix_auto: bool,
) -> bool:
    """✅ Validate package structure and metadata.

    Checks that the project is laid out as the standard expects and that
    every agent-metadata document on disk is schema-valid. Source-level
    and fast, which is what makes it suitable for a pre-commit hook.

    \b
    This does NOT assess checklist conformance. The checks engine scores
    a wheel archive and cannot run on a source tree, so a passing run
    here says the metadata is well-formed, not that the wheel conforms.
    Build the wheel and run `miri score`, or `miri build --verify`, for
    that answer.

    \b
    Examples:
        miri validate ./my-package
        miri validate ./pkg --strict
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    json_mode = miri_ctx.json_output
    if fix_auto:
        click.echo(deprecation_warning("validate --fix-auto"), err=True)

    if not miri_ctx.quiet and not json_mode:
        console.print(
            Panel(
                f"✅ [bold cyan]Package Validation[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]",
                title="Validation Started",
                border_style="cyan",
            )
        )

    # Use existing validate functionality. ctx.exit must stay outside the
    # try block: click's Exit is an Exception subclass and would be caught
    # and re-reported as a validation error.
    try:
        # Call original validate function with appropriate parameters
        exit_code = original_validate(
            strict=strict,
            output="json" if json_mode else "text",
            fix_auto=fix_auto,
            project_path=package_path,
            verbose=miri_ctx.verbose,
            quiet=miri_ctx.quiet or json_mode,
        )
    except Exception as e:
        if miri_ctx.verbose:
            console.print_exception()
        if json_mode:
            from miri_framework.cli.output import ErrorCode, MachineError, emit_error

            emit_error(MachineError.for_code(ErrorCode.VALIDATION_ERROR, str(e)))
        console.print(f"❌ [red]Validation error: {escape(str(e))}[/red]")
        ctx.exit(1)

    success = exit_code == 0

    if not miri_ctx.quiet and not json_mode:
        if success:
            console.print("✅ [green]Validation passed![/green]")
        else:
            console.print("❌ [red]Validation failed[/red]")

    ctx.exit(0 if success else 1)
