"""
Validate command implementation for miri-py CLI

Handles MIRI Standard compliance validation with Rich output.
"""

from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..constants.files import ProjectDirectory
from ..core.models import MessageSeverity
from ..core.package_layout import locate_named_package
from ..core.validator import MiriValidator, ValidationResult
from .output import OutputFormat

console = Console()

# Rich colours for each severity. The heading, the icon and the order
# come from the result; only the colour is this renderer's choice, which
# is why this map holds nothing else.
GROUP_STYLES: Final[dict[MessageSeverity, str]] = {
    MessageSeverity.ERRORS: "red",
    MessageSeverity.WARNINGS: "yellow",
    MessageSeverity.SUGGESTIONS: "blue",
}


class ValidationScope(StrEnum):
    """What a validation run covers.

    This four-way choice was carried as three booleans and spelled out
    three separate times: once as a nested conditional building the
    label, once as an if/elif choosing which validator method to call,
    and once more to repeat that choice when re-validating after fixes.
    Three copies of one decision, each free to disagree with the others.

    Attributes:
        label: How the scope is described to the reader.
    """

    label: str

    def __new__(cls, value: str, label: str) -> "ValidationScope":
        """Build a member carrying its label.

        Args:
            value: The scope's name.
            label: How it is described to the reader.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.label = label
        return member

    METADATA = ("metadata", "metadata")
    SCHEMAS = ("schemas", "schemas")
    EXAMPLES = ("examples", "examples")
    PROJECT = ("project", "full project")

    @classmethod
    def chosen(
        cls,
        *,
        metadata_only: bool,
        schemas_only: bool,
        examples_only: bool,
    ) -> "ValidationScope":
        """The scope the flags select.

        Args:
            metadata_only: Whether to validate metadata alone.
            schemas_only: Whether to validate schemas alone.
            examples_only: Whether to validate examples alone.

        Returns:
            The scope, defaulting to the whole project.
        """
        if metadata_only:
            return cls.METADATA
        if schemas_only:
            return cls.SCHEMAS
        if examples_only:
            return cls.EXAMPLES
        return cls.PROJECT

    def run(self, validator: MiriValidator, project_path: Path) -> ValidationResult:
        """Validate a project at this scope.

        Args:
            validator: The validator to run.
            project_path: The project to validate.

        Returns:
            What it found.
        """
        return {
            ValidationScope.METADATA: validator.validate_metadata,
            ValidationScope.SCHEMAS: validator.validate_schemas,
            ValidationScope.EXAMPLES: validator.validate_examples,
            ValidationScope.PROJECT: validator.validate_project,
        }[self](project_path)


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
        validator = MiriValidator(strict=strict)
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
            task = progress.add_task("Running validation...", total=None)
            result = scope.run(validator, project_path)
            progress.update(task, description="✅ Validation completed")

        if fix_auto and not result.is_compliant:
            result = _fix_and_revalidate(
                scope, validator, project_path, result, verbose=verbose, quiet=quiet
            )

        if output == OutputFormat.JSON:
            _output_json(result, scope.label)
        else:
            _output_text(result, scope.label, quiet, fix_auto)

        return 0 if result.is_compliant else 1

    except Exception as e:
        console.print(f"[red]❌ Validation failed: {e}[/red]")
        if verbose:
            console.print_exception()
        return 1


def _fix_and_revalidate(
    scope: ValidationScope,
    validator: MiriValidator,
    project_path: Path,
    result: ValidationResult,
    *,
    verbose: bool,
    quiet: bool,
) -> ValidationResult:
    """Apply what fixes are available and validate again.

    Args:
        scope: What the run covers.
        validator: The validator to re-run.
        project_path: The project being fixed.
        result: What the first run found.
        verbose: Whether the progress display persists.
        quiet: Whether to draw anything.

    Returns:
        The re-validated result, or the original when nothing was fixed.
    """
    if not quiet:
        console.print("\n🔧 Applying automatic fixes...")

    with _progress(console, transient=not verbose, disabled=quiet) as progress:
        task = progress.add_task("Applying fixes...", total=None)
        fixes_applied = _apply_auto_fixes(project_path, result, validator, quiet)

        if not fixes_applied:
            progress.update(task, description="⚠ No automatic fixes available")
            return result

        progress.update(task, description=f"✅ Applied {fixes_applied} fixes")
        revalidation = progress.add_task("Re-validating...", total=None)
        # The scope was re-derived from the three flags here, a third
        # time; it is decided once now.
        result = scope.run(validator, project_path)
        progress.update(revalidation, description="✅ Re-validation completed")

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
            package_dir = locate_named_package(project_path, package_name)
            if package_dir:
                init_file = package_dir / ProjectDirectory.EXAMPLES / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = templates.get_examples_init_template(package_name)
                init_file.write_text(content)
                return True

    elif "Missing docs/__init__.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = locate_named_package(project_path, package_name)
            if package_dir:
                init_file = package_dir / ProjectDirectory.DOCS / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = f'"""\nDocs module for {package_name}\n"""\n'
                init_file.write_text(content)
                return True

    elif "Missing templates/__init__.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = locate_named_package(project_path, package_name)
            if package_dir:
                init_file = package_dir / ProjectDirectory.TEMPLATES / "__init__.py"
                init_file.parent.mkdir(parents=True, exist_ok=True)
                content = f'"""\nTemplates module for {package_name}\n"""\n'
                init_file.write_text(content)
                return True

    elif "Missing quickstart.py" in error:
        package_name = _detect_package_name(project_path)
        if package_name:
            package_dir = locate_named_package(project_path, package_name)
            if package_dir:
                quickstart_file = (
                    package_dir / ProjectDirectory.EXAMPLES / "quickstart.py"
                )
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
    src_dir = project_path / ProjectDirectory.SRC
    if src_dir.exists():
        package_dirs = [
            d for d in src_dir.iterdir() if d.is_dir() and not d.name.startswith(".")
        ]
        if len(package_dirs) == 1:
            return package_dirs[0].name

    return "unknown_package"
