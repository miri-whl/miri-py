"""
Validate command implementation for miri-py CLI

Handles MIRI Standard compliance validation with Rich output.
"""

from pathlib import Path
from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_framework.cli.output import OutputFormat

from ....core.models import MessageSeverity, ValidationResult
from ....core.service_bridge import RichProgressSink
from ..service.validate import (
    ValidationPayload,
    ValidationScope,
    run_validation,
)

console = Console()

# Rich colours for each severity. The heading, the icon and the order
# come from the result; only the colour is this renderer's choice, which
# is why this map holds nothing else.
GROUP_STYLES: Final[dict[MessageSeverity, str]] = {
    MessageSeverity.ERRORS: "red",
    MessageSeverity.WARNINGS: "yellow",
    MessageSeverity.SUGGESTIONS: "blue",
}


def _progress(console: Console, *, transient: bool, disabled: bool) -> Progress:
    """A spinner for one phase of the run.

    Args:
        console: Where to draw it.
        transient: Whether it clears when the phase ends.
        disabled: Whether to draw anything at all.

    Returns:
        The progress display.
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=transient,
        disable=disabled,
    )


def validate_command(
    strict: bool = False,
    output: str = "text",
    metadata_only: bool = False,
    schemas_only: bool = False,
    examples_only: bool = False,
    project_path: Path = Path.cwd(),
    verbose: bool = False,
    quiet: bool = False,
) -> int:
    """Run MIRI Standard validation.

    Args:
        strict: Use strict validation rules
        output: Output format (text or json)
        metadata_only: Validate metadata files only
        schemas_only: Validate JSON schemas only
        examples_only: Validate examples only
        project_path: Path to project directory
        verbose: Enable verbose output
        quiet: Suppress non-error output

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    try:
        scope = ValidationScope.chosen(
            metadata_only=metadata_only,
            schemas_only=schemas_only,
            examples_only=examples_only,
        )

        if not quiet:
            console.print(
                f"🔍 Validating MIRI compliance for: [bold]{project_path}[/bold]"
            )
            console.print(f"Scope: [bold]{scope.label}[/bold]")
            if strict:
                console.print("[yellow]Using strict validation rules[/yellow]")

        with _progress(console, transient=not verbose, disabled=quiet) as progress:
            result = run_validation(
                project_path,
                strict=strict,
                scope=scope,
                progress=RichProgressSink(progress),
            )

        if output == OutputFormat.JSON:
            _output_json(result, scope.label)
        else:
            _output_text(result, scope.label, quiet)

        return 0 if result.is_compliant else 1

    except Exception as e:
        # Under `--json` stdout is the payload channel: a prose line here
        # was the whole of stdout, with no error envelope after it. The
        # command reports the failure as the envelope instead.
        if output == OutputFormat.JSON:
            raise
        console.print(f"[red]❌ Validation failed: {escape(str(e))}[/red]")
        if verbose:
            console.print_exception()
        return 1


def _output_text(result: ValidationResult, scope: str, quiet: bool = False) -> None:
    """Output validation results in Rich text format."""
    if quiet and result.is_compliant:
        return

    # Overall status
    status_color = "green" if result.is_compliant else "red"
    status_icon = "✅" if result.is_compliant else "❌"
    status_text = "COMPLIANT" if result.is_compliant else "NON-COMPLIANT"

    console.print(
        Panel(
            f"{status_icon} [bold {status_color}]{status_text}[/bold {status_color}]\n"
            f"Scope: [bold]{scope}[/bold]\n"
            f"Compliance Level: [bold]{result.compliance_level}[/bold]",
            title="[bold]MIRI Validation Results[/bold]",
            border_style=status_color,
        )
    )

    # Create summary table. The three rows were the same "count in its
    # own colour, or a green zero" expression written three times, each
    # with its own `len(...)` beside its own truthiness test.
    counts = result.counts()
    summary_table = Table(show_header=False, box=None, padding=(0, 1))
    for label, count, colour in (
        ("Errors:", counts.errors, "red"),
        ("Warnings:", counts.warnings, "yellow"),
        ("Suggestions:", counts.suggestions, "blue"),
    ):
        summary_table.add_row(
            label,
            f"[{colour}]{count}[/{colour}]" if count else "[green]0[/green]",
        )

    console.print(
        Panel(summary_table, title="[bold]Summary[/bold]", border_style="blue")
    )

    # Which severities exist, their order, and their icons belong to the
    # result; the colour and bullet syntax below are this renderer's.
    for group in result.message_groups():
        style = GROUP_STYLES[group.severity]
        console.print(
            f"\n[bold {style}]{group.icon} {group.label} ({group.count()}):"
            f"[/bold {style}]"
        )
        for position, message in group.numbered():
            console.print(f"  {position}. {escape(message)}")

    # Final message
    if result.is_compliant:
        console.print(
            f"\n[green]🎉 Project is MIRI compliant at [bold]{result.compliance_level}[/bold] level![/green]"
        )
    else:
        console.print(
            f"\n[red]❌ Project needs [bold]{len(result.errors)}[/bold] fixes to be compliant[/red]"
        )
        console.print(
            "Run [bold]miri init --dry-run[/bold] to see which missing "
            "scaffold files init would create"
        )


def _output_json(result: ValidationResult, scope: str) -> None:
    """Output validation results as the machine-channel JSON payload.

    Args:
        result: The validation result to serialize.
        scope: Human-readable description of what was validated.
    """
    from miri_framework.cli.output import emit_success

    emit_success(ValidationPayload.of(result, scope))
