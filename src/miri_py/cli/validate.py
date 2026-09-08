"""
Validate command implementation for miri-py CLI

Handles MIRI Standard compliance validation with Rich output.
"""

from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..core.models import MessageSeverity
from ..core.validator import MiriValidator, ValidationResult

console = Console()

# Rich colours for each severity. The heading, the icon and the order
# come from the result; only the colour is this renderer's choice, which
# is why this map holds nothing else.
GROUP_STYLES: Final[dict[MessageSeverity, str]] = {
    MessageSeverity.ERRORS: "red",
    MessageSeverity.WARNINGS: "yellow",
    MessageSeverity.SUGGESTIONS: "blue",
}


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
        validator = MiriValidator(strict=strict)

        if not quiet:
            scope_text = (
                "metadata"
                if metadata_only
                else (
                    "schemas"
                    if schemas_only
                    else "examples"
                    if examples_only
                    else "full project"
                )
            )
            console.print(
                f"🔍 Validating MIRI compliance for: [bold]{project_path}[/bold]"
            )
            console.print(f"Scope: [bold]{scope_text}[/bold]")
            if strict:
                console.print("[yellow]Using strict validation rules[/yellow]")

        # Determine validation scope and run with progress
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
            transient=not verbose,
            disable=quiet,
        ) as progress:
            task = progress.add_task("Running validation...", total=None)

            if metadata_only:
                result = validator.validate_metadata(project_path)
                scope = "metadata"
            elif schemas_only:
                result = validator.validate_schemas(project_path)
                scope = "schemas"
            elif examples_only:
                result = validator.validate_examples(project_path)
                scope = "examples"
            else:
                result = validator.validate_project(project_path)
                scope = "full project"

            progress.update(task, description="✅ Validation completed")

        # Apply auto-fixes if requested
        if fix_auto and not result.is_compliant:
            if not quiet:
                console.print("\n🔧 Applying automatic fixes...")

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                transient=not verbose,
                disable=quiet,
            ) as progress:
                task = progress.add_task("Applying fixes...", total=None)
                fixes_applied = _apply_auto_fixes(
                    project_path, result, validator, quiet
                )

                if fixes_applied:
                    progress.update(
                        task, description=f"✅ Applied {fixes_applied} fixes"
                    )

                    # Re-validate after fixes
                    task2 = progress.add_task("Re-validating...", total=None)
                    if metadata_only:
                        result = validator.validate_metadata(project_path)
                    elif schemas_only:
                        result = validator.validate_schemas(project_path)
                    elif examples_only:
                        result = validator.validate_examples(project_path)
                    else:
                        result = validator.validate_project(project_path)

                    progress.update(task2, description="✅ Re-validation completed")
                else:
                    progress.update(task, description="⚠ No automatic fixes available")

        # Output results
        if output == "json":
            _output_json(result, scope)
        else:
            _output_text(result, scope, quiet, fix_auto)

        return 0 if result.is_compliant else 1

    except Exception as e:
        console.print(f"[red]❌ Validation failed: {e}[/red]")
        if verbose:
            console.print_exception()
        return 1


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

    # Create summary table
    summary_table = Table(show_header=False, box=None, padding=(0, 1))
    summary_table.add_row(
        "Errors:",
        f"[red]{len(result.errors)}[/red]" if result.errors else "[green]0[/green]",
    )
    summary_table.add_row(
        "Warnings:",
        (
            f"[yellow]{len(result.warnings)}[/yellow]"
            if result.warnings
            else "[green]0[/green]"
        ),
    )
    summary_table.add_row(
        "Suggestions:",
        (
            f"[blue]{len(result.suggestions)}[/blue]"
            if result.suggestions
            else "[green]0[/green]"
        ),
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
            console.print(f"  {position}. {message}")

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
                "Run [bold]miri validate --fix-auto[/bold] to apply automatic fixes"
            )


class ValidationSummary(BaseModel):
    """Aggregate counts for a validation run."""

    model_config = ConfigDict(frozen=True)

    error_count: int = Field(default=0, ge=0)
    warning_count: int = Field(default=0, ge=0)
    suggestion_count: int = Field(default=0, ge=0)


class ValidationPayload(BaseModel):
    """Machine payload for `miri validate`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="validate")
    scope: str = Field(default="full project")
    is_compliant: bool = Field(default=False)
    compliance_level: str = Field(default="none")
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    summary: ValidationSummary = Field(default_factory=ValidationSummary)


def _output_json(result: ValidationResult, scope: str) -> None:
    """Output validation results as the machine-channel JSON payload.

    Args:
        result: The validation result to serialize.
        scope: Human-readable description of what was validated.
    """
    from .output import emit_success

    emit_success(
        ValidationPayload(
            scope=scope,
            is_compliant=result.is_compliant,
            compliance_level=str(result.compliance_level),
            errors=list(result.errors),
            warnings=list(result.warnings),
            suggestions=list(result.suggestions),
            summary=ValidationSummary(
                error_count=len(result.errors),
                warning_count=len(result.warnings),
                suggestion_count=len(result.suggestions),
            ),
        )
    )


def _apply_auto_fixes(
    project_path: Path,
    result: ValidationResult,
    validator: MiriValidator,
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
        if _can_auto_fix(error):
            try:
                if _apply_fix(project_path, error):
                    fixes_applied += 1
                    if not quiet:
                        console.print(f"  [green]✅[/green] Fixed: {error}")
                elif not quiet:
                    console.print(f"  [red]❌[/red] Could not fix: {error}")
            except Exception as e:
                if not quiet:
                    console.print(f"  [red]❌[/red] Error fixing '{error}': {e}")

    return fixes_applied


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


def _apply_fix(project_path: Path, error: str) -> bool:
    """Apply a specific fix for an error."""
    from ..core.templates import ProjectTemplates

    templates = ProjectTemplates()

    # Fix missing __init__.py files
    if "Missing examples/__init__.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = _find_package_directory(project_path, package_name)
            if package_dir:
                init_file = package_dir / "examples" / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = templates.get_examples_init_template(package_name)
                init_file.write_text(content)
                return True

    elif "Missing docs/__init__.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = _find_package_directory(project_path, package_name)
            if package_dir:
                init_file = package_dir / "docs" / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = f'"""\nDocs module for {package_name}\n"""\n'
                init_file.write_text(content)
                return True

    elif "Missing templates/__init__.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = _find_package_directory(project_path, package_name)
            if package_dir:
                init_file = package_dir / "templates" / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = f'"""\nTemplates module for {package_name}\n"""\n'
                init_file.write_text(content)
                return True

    elif "Missing quickstart.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = _find_package_directory(project_path, package_name)
            if package_dir:
                quickstart_file = package_dir / "examples" / "quickstart.py"
                quickstart_file.parent.mkdir(parents=True, exist_ok=True)
                content = templates.get_quickstart_template(package_name)
                quickstart_file.write_text(content)
                return True

    return False


def _detect_package_name(project_path: Path) -> str:
    """Detect package name from project structure."""
    # Check pyproject.toml
    pyproject_path = project_path / "pyproject.toml"
    if pyproject_path.exists():
        try:
            import tomllib

            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)
                if "project" in data and "name" in data["project"]:
                    return str(data["project"]["name"]).replace("-", "_")
        except ImportError:
            try:
                import tomli

                with open(pyproject_path, "rb") as f:
                    data = tomli.load(f)
                    if "project" in data and "name" in data["project"]:
                        return str(data["project"]["name"]).replace("-", "_")
            except ImportError:
                pass

    # Check src/ directory
    src_dir = project_path / "src"
    if src_dir.exists():
        package_dirs = [
            d for d in src_dir.iterdir() if d.is_dir() and not d.name.startswith(".")
        ]
        if len(package_dirs) == 1:
            return package_dirs[0].name

    return "unknown_package"


def _find_package_directory(project_path: Path, package_name: str) -> Path | None:
    """Find the main package directory."""
    # Check src/package_name
    src_package = project_path / "src" / package_name
    if src_package.exists() and src_package.is_dir():
        return src_package

    # Check package_name directly
    direct_package = project_path / package_name
    if direct_package.exists() and direct_package.is_dir():
        return direct_package

    return None
