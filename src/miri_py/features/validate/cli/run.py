"""
Validate command implementation for miri-py CLI

Handles MIRI Standard compliance validation with Rich output.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from miri_framework.cli.output import OutputFormat

from ....constants.files import ProjectDirectory
from ....core.models import MessageSeverity, ValidationResult
from ....core.package_layout import detect_package_name, locate_named_package
from ....core.service_bridge import RichProgressSink
from ...init import ProjectTemplates
from ..service.validate import (
    ValidationPayload,
    ValidationScope,
    run_validation,
)

# What the layer reports when no package name could be determined.
UNKNOWN_PACKAGE: Final[str] = "unknown_package"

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
    fix_auto: bool = False,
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
        fix_auto: Automatically fix issues where possible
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

        if fix_auto and not result.is_compliant:
            result = _fix_and_revalidate(
                scope, project_path, result, strict=strict, verbose=verbose, quiet=quiet
            )

        if output == OutputFormat.JSON:
            _output_json(result, scope.label)
        else:
            _output_text(result, scope.label, quiet, fix_auto)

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


def _fix_and_revalidate(
    scope: ValidationScope,
    project_path: Path,
    result: ValidationResult,
    *,
    strict: bool,
    verbose: bool,
    quiet: bool,
) -> ValidationResult:
    """Apply what fixes are available and validate again.

    Args:
        scope: What the run covers.
        project_path: The project being fixed.
        result: What the first run found.
        strict: Whether the re-run applies the strict rules.
        verbose: Whether the progress display persists.
        quiet: Whether to draw anything.

    Returns:
        The re-validated result, or the original when nothing was fixed.
    """
    if not quiet:
        console.print("\n🔧 Applying automatic fixes...")

    with _progress(console, transient=not verbose, disabled=quiet) as progress:
        task = progress.add_task("Applying fixes...", total=None)
        fixes_applied = _apply_auto_fixes(project_path, result, quiet)

        if not fixes_applied:
            progress.update(task, description="⚠ No automatic fixes available")
            return result

        progress.update(task, description=f"✅ Applied {fixes_applied} fixes")
        # The scope was re-derived from the three flags here, a third
        # time; it is decided once now.
        result = run_validation(
            project_path,
            strict=strict,
            scope=scope,
            progress=RichProgressSink(progress),
        )

    return result


def _output_text(
    result: ValidationResult, scope: str, quiet: bool = False, fix_auto: bool = False
) -> None:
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
        if not fix_auto:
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


def _apply_auto_fixes(
    project_path: Path,
    result: ValidationResult,
    quiet: bool = False,
) -> int:
    """Apply automatic fixes for validation issues."""
    fixes_applied = 0

    # Iterated here rather than selected on the owner: which errors THIS
    # module knows how to repair is the fixer's knowledge, not the
    # result's. A `result.auto_fixable_errors()` would put validate.py's
    # repair catalogue inside the model, and every other caller of that
    # model would inherit a question it cannot answer.
    for error in result.error_messages():
        if not _can_auto_fix(error):
            continue
        if _attempt_fix(project_path, error, quiet):
            fixes_applied += 1

    return fixes_applied


def _attempt_fix(project_path: Path, error: str, quiet: bool) -> bool:
    """Try one repair, reporting whichever way it goes.

    Args:
        project_path: The project to repair.
        error: The recorded error to act on.
        quiet: Whether to stay silent about the outcome.

    Returns:
        True when the repair was made.
    """
    try:
        repaired = _apply_fix(project_path, error)
    except OSError as failure:
        if not quiet:
            console.print(
                f"  [red]❌[/red] Error fixing '{escape(error)}': "
                f"{escape(str(failure))}"
            )
        return False

    if not quiet:
        console.print(
            f"  [green]✅[/green] Fixed: {escape(error)}"
            if repaired
            else f"  [red]❌[/red] Could not fix: {escape(error)}"
        )
    return repaired


def _can_auto_fix(error: str) -> bool:
    """Check if an error can be automatically fixed."""
    auto_fixable_patterns = [
        "Missing examples/__init__.py",
        "Missing docs/__init__.py",
        "Missing templates/__init__.py",
        "Missing quickstart.py",
        "Invalid JSON in",
        "Missing required field in pyproject.toml",
    ]

    return any(pattern in error for pattern in auto_fixable_patterns)


@dataclass(frozen=True)
class MissingFileFix:
    """A file this command knows how to create.

    The four fixes were four near-identical blocks — the same package
    lookup, the same `mkdir`, the same `write_text`, the same `return
    True` — differing only in which error selects them, where the file
    goes, what it is called, and how its content is produced.

    Attributes:
        marker: The error text that selects this fix.
        directory: Where the file goes, under the package.
        filename: What the file is called.
        content: How its text is produced, from the templates and the
            package name.
    """

    marker: str
    directory: str
    filename: str
    content: Callable[[ProjectTemplates, str], str]


def _module_docstring(role: str, package_name: str) -> str:
    """A bare module docstring for a generated `__init__`.

    Args:
        role: What the module is for.
        package_name: The package it belongs to.

    Returns:
        The file's contents.
    """
    return f'"""\n{role} module for {package_name}\n"""\n'


INIT_FILENAME: Final[str] = "__init__.py"
QUICKSTART_FILENAME: Final[str] = "quickstart.py"

FIXES: Final[tuple[MissingFileFix, ...]] = (
    MissingFileFix(
        marker="Missing examples/__init__.py",
        directory=ProjectDirectory.EXAMPLES,
        filename=INIT_FILENAME,
        content=lambda templates, package: templates.get_examples_init_template(
            package
        ),
    ),
    MissingFileFix(
        marker="Missing docs/__init__.py",
        directory=ProjectDirectory.DOCS,
        filename=INIT_FILENAME,
        content=lambda _templates, package: _module_docstring("Docs", package),
    ),
    MissingFileFix(
        marker="Missing templates/__init__.py",
        directory=ProjectDirectory.TEMPLATES,
        filename=INIT_FILENAME,
        content=lambda _templates, package: _module_docstring("Templates", package),
    ),
    MissingFileFix(
        marker="Missing quickstart.py",
        directory=ProjectDirectory.EXAMPLES,
        filename=QUICKSTART_FILENAME,
        content=lambda templates, package: templates.get_quickstart_template(package),
    ),
)


def _fix_for(error: str) -> MissingFileFix | None:
    """The fix an error message selects, if any.

    Args:
        error: The validation error text.

    Returns:
        The matching fix, or None when nothing is known to fix it.
    """
    for fix in FIXES:
        if fix.marker in error:
            return fix
    return None


def _apply_fix(project_path: Path, error: str) -> bool:
    """Apply a specific fix for an error.

    Args:
        project_path: The project being fixed.
        error: The validation error to act on.

    Returns:
        True when a file was written.
    """
    from ...init import ProjectTemplates

    fix = _fix_for(error)
    if fix is None:
        return False

    package_name = _detect_package_name(project_path)
    if not package_name:
        return False

    package_dir = locate_named_package(project_path, package_name)
    if package_dir is None:
        return False

    target = package_dir / fix.directory / fix.filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(fix.content(ProjectTemplates(), package_name))
    return True


def _detect_package_name(project_path: Path) -> str:
    """The project's package name, or a stand-in.

    Args:
        project_path: The project root.

    Returns:
        The detected name, or `UNKNOWN_PACKAGE` when none was found.
        The copy this replaces answered only from `src/`; the shared
        detector also reads the declared project name and the flat
        layout, so a project this used to call unknown may now be named.
    """
    return detect_package_name(project_path) or UNKNOWN_PACKAGE
