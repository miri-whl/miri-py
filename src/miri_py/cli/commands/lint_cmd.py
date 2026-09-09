"""MIRI lint command - Enhanced package validation and compliance checking."""

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ...linter.main import MIRILinter
from ...linter.models.results import LinterReport, ValidationResult
from ...linter.wheel_path import names_a_wheel
from ..main import MIRIContext
from ..output import (
    ErrorCode,
    OutputFormat,
    build_success_envelope,
    emit_error,
    emit_success,
    json_output_option,
    resolve_output_format,
)


class FailLevel(StrEnum):
    """Minimum finding severity that fails a lint run (`--fail-on`)."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class LintPackageInfo(BaseModel):
    """Identity of the linted package inside the lint payload."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    version: str = Field(default="")
    path: str = Field(default="")
    package_type: str = Field(default="")
    size_bytes: int = Field(default=0, ge=0)


class LintPayload(BaseModel):
    """Machine payload for `miri lint`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="lint")
    score: float = Field(default=0.0, ge=0.0, le=100.0)
    is_valid: bool = Field(default=False)
    total_errors: int = Field(default=0, ge=0)
    total_warnings: int = Field(default=0, ge=0)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    compliance_level: str = Field(default="none")
    timestamp: str = Field(default="")
    package_info: LintPackageInfo = Field(default_factory=LintPackageInfo)

    @classmethod
    def from_report(cls, report: LinterReport) -> "LintPayload":
        """Build the payload from a linter report.

        Args:
            report: The full linter report.

        Returns:
            The frozen payload ready for the success envelope.
        """
        return cls(
            score=report.overall_score,
            is_valid=report.is_valid,
            total_errors=report.total_errors,
            total_warnings=report.total_warnings,
            errors=list(report.errors),
            warnings=list(report.warnings),
            suggestions=list(report.suggestions),
            compliance_level=str(report.compliance_level),
            timestamp=report.timestamp.isoformat(),
            package_info=LintPackageInfo(
                name=report.package_info.name,
                version=report.package_info.version,
                path=str(report.package_info.path),
                package_type=report.package_info.package_type,
                size_bytes=report.package_info.size_bytes,
            ),
        )


def _is_valid_package_path(package_path: Path) -> bool:
    """Check if the path is a valid package for linting.

    Args:
        package_path: Path to validate

    Returns:
        True if path is valid for linting
    """
    if package_path.is_file():
        # Must be a wheel file
        return names_a_wheel(package_path)

    if package_path.is_dir():
        # Must contain pyproject.toml or setup.py
        return (package_path / "pyproject.toml").exists() or (
            package_path / "setup.py"
        ).exists()

    return False


@click.command("lint")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--profile",
    "-p",
    type=click.Choice(["basic", "standard", "strict", "miri-full"]),
    default="standard",
    help="Validation profile to use",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output file for results (JSON format)",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(
        [OutputFormat.RICH.value, OutputFormat.JSON.value, OutputFormat.CSV.value]
    ),
    default=OutputFormat.RICH.value,
    help="Output format",
)
@click.option(
    "--fail-on",
    type=click.Choice([level.value for level in FailLevel]),
    default=FailLevel.ERROR.value,
    help="Minimum severity level to fail on",
)
@click.option(
    "--show-suggestions",
    is_flag=True,
    default=True,
    help="Show improvement suggestions",
)
@click.option(
    "--external-tools",
    is_flag=True,
    help="Include external tool analysis (pylint, mypy, etc.)",
)
@json_output_option
@click.pass_context
def lint(
    ctx: click.Context,
    package_path: Path,
    profile: str,
    output: Path | None,
    output_format: str,
    fail_on: str,
    show_suggestions: bool,
    external_tools: bool,
) -> bool:
    """🔍 Validate package MIRI compliance and code quality. [DEPRECATED]

    DEPRECATED: this is the legacy 6-layer engine, kept for compatibility.
    It does not run the MIRI Standard checklist and its scores are not
    conformance scores — use `miri score` for that.

    Performs comprehensive validation of Python packages against MIRI standards,
    including metadata validation, code quality checks, and compliance assessment.

    \b
    Validation Layers:
        • MIRI Compliance - Standard compliance and metadata validation
        • Code Quality - Best practices and maintainability
        • External Tools - Integration with pylint, mypy, ruff, etc.
        • Wheel Structure - Package distribution validation
        • Documentation - API documentation and examples
        • Security - Basic security and vulnerability checks

    \b
    Examples:
        miri lint ./my-package                    # Standard validation
        miri lint ./pkg --profile strict         # Strict validation
        miri lint ./pkg --external-tools         # Include external tools
        miri lint ./pkg --output results.json    # Save results to file

    \b
    Profiles:
        basic      - Essential MIRI compliance only
        standard   - Recommended validation (default)
        strict     - Comprehensive validation with strict rules
        miri-full  - Complete MIRI validation with all layers
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console
    selected = resolve_output_format(output_format, miri_ctx.json_output)

    # The 6-layer engine predates the MIRI Standard checklist and does not
    # produce conformance scores. Deprecation goes to stderr so it can
    # never corrupt a JSON payload (MIRI-CLI-011).
    click.echo(
        "warning: `miri lint` is the legacy pre-standard engine and is "
        "deprecated; use `miri score` for MIRI Standard conformance.",
        err=True,
    )

    # Validate input path
    if not _is_valid_package_path(package_path):
        if miri_ctx.json_output:
            emit_error(
                ErrorCode.INVALID_PACKAGE_PATH,
                f"Not a lintable package: {package_path} "
                "(expected a .whl file or a directory with pyproject.toml/setup.py)",
            )
        console.print("❌ [red]Invalid package path[/red]")
        console.print(f"Path: {package_path}")
        console.print("\n[yellow]Expected:[/yellow]")
        console.print("  • A .whl file")
        console.print("  • A directory containing pyproject.toml")
        console.print("  • A directory containing setup.py")
        console.print("\n[cyan]Examples:[/cyan]")
        console.print("  miri lint ./my-package.whl")
        console.print("  miri lint ./my-package-dir")
        return False

    # Get absolute path for clearer display
    abs_path = package_path.resolve()
    display_path = str(abs_path)

    # Truncate very long paths for display
    if len(display_path) > 60:
        display_path = "..." + display_path[-57:]

    # Rich prose is limited to rich format: in machine formats stdout must
    # carry only the payload so it stays parseable.
    if selected is OutputFormat.RICH and not miri_ctx.quiet:
        console.print(
            Panel(
                f"🔍 [bold cyan]MIRI Package Validation[/bold cyan]\n"
                f"Package: [green]{display_path}[/green]\n"
                f"Profile: [yellow]{profile}[/yellow]",
                title="Validation Started",
                border_style="cyan",
            )
        )

    # Initialize linter
    linter = MIRILinter()

    # Run validation with progress indicator
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        disable=miri_ctx.quiet or selected.is_machine(),
    ) as progress:
        task = progress.add_task("Running validation...", total=None)

        try:
            # Passed as `**linter_options` from a dict literal, which
            # joins to `dict[str, object]` and made every one of
            # `lint_package`'s typed parameters an argument error.
            result = linter.lint_package(
                package_path,
                profile=profile,
                include_external_tools=external_tools,
                fail_on_severity=fail_on,
            )

            progress.update(task, description="✅ Validation complete")

        except Exception as e:
            progress.update(task, description="❌ Validation failed")
            if miri_ctx.verbose:
                console.print_exception()
            if miri_ctx.json_output:
                emit_error(ErrorCode.VALIDATION_ERROR, str(e))
            console.print(f"❌ [red]Validation error: {e}[/red]")
            return False

    payload = LintPayload.from_report(result)

    # Write results file whenever -o is given, regardless of display format
    # (CSV format writes CSV; everything else writes JSON).
    if output:
        if selected is OutputFormat.CSV:
            save_csv_results(payload, output)
        else:
            save_json_results(payload, output)
        if selected is OutputFormat.RICH and not miri_ctx.quiet:
            console.print(f"✅ Results saved to: {output}")

    # Display results based on format. In machine formats stdout carries only
    # the payload, and -o redirects that payload to the file instead.
    if selected is OutputFormat.RICH:
        display_rich_results(console, result, show_suggestions, miri_ctx.verbose)
    elif selected is OutputFormat.JSON and not output:
        emit_success(payload)
    elif selected is OutputFormat.CSV and not output:
        click.echo(_result_to_csv(payload), nl=False)

    # Determine exit status
    success = determine_success(result, fail_on)

    if selected is OutputFormat.RICH and not miri_ctx.quiet:
        if success:
            console.print("✅ [green]Validation passed![/green]")
        else:
            console.print("❌ [red]Validation failed - see issues above[/red]")

    ctx.exit(0 if success else 1)


def display_rich_results(
    console: Console, result: LinterReport, show_suggestions: bool, verbose: bool
) -> None:
    """Display validation results using Rich formatting with detailed tables.

    Args:
        console: The Rich console to print to.
        result: The full linter report.
        show_suggestions: Whether to render the suggestions table.
        verbose: Whether verbose mode is active (reserved for detail levels).
    """

    # Summary panel
    summary_text = (
        f"Overall Score: [bold green]{result.overall_score:.1f}/100[/bold green]\n"
        f"Validation Status: {'✅ PASSED' if result.is_valid else '❌ FAILED'}\n"
        f"Issues Found: {result.total_errors} errors, {result.total_warnings} warnings"
    )

    console.print(
        Panel(
            summary_text,
            title="🎯 Validation Summary",
            border_style="green" if result.is_valid else "red",
        )
    )

    # Collect all issues with metadata for detailed tables
    all_errors = []
    all_warnings = []

    # Helper function to extract issues with metadata
    def extract_issues(
        layer_result: ValidationResult, layer_name: str
    ) -> tuple[list[dict], list[dict]]:
        """Collect a layer's errors and warnings as display rows.

        Args:
            layer_result: The layer's validation result object.
            layer_name: Display name for the layer column.

        Returns:
            (errors, warnings) row dicts for the Rich tables.
        """
        errors = []
        warnings = []

        for error in layer_result.errors:
            errors.append(
                {
                    "message": error,
                    "tool_type": _get_tool_type(error, layer_name),
                    "source": _get_source(error, layer_name),
                    "reference": _get_reference(error, layer_name),
                }
            )

        for warning in layer_result.warnings:
            warnings.append(
                {
                    "message": warning,
                    "tool_type": _get_tool_type(warning, layer_name),
                    "source": _get_source(warning, layer_name),
                    "reference": _get_reference(warning, layer_name),
                }
            )

        return errors, warnings

    # Every layer, named once. These were six `if hasattr(result, …)`
    # blocks; `LinterReport` declares all six as required fields, so each
    # guard was always true — and had a field ever been renamed, the
    # guard would have SKIPPED that layer silently instead of raising.
    for attribute, layer_name in (
        ("standard_whl_result", "Standard WHL"),
        ("external_tools_result", "External Tools"),
        ("miri_compliance_result", "MIRI Compliance"),
        ("quality_assessment_result", "Quality Assessment"),
        ("best_practices_result", "Best Practices"),
        ("changelog_result", "Changelog"),
    ):
        errors, warnings = extract_issues(getattr(result, attribute), layer_name)
        all_errors.extend(errors)
        all_warnings.extend(warnings)

    # Display errors table
    if all_errors:
        console.print(f"\n❌ [bold red]{len(all_errors)} errors found[/bold red]")
        console.print("\n[bold red]🔥 ERRORS FOUND[/bold red]", justify="center")

        error_table = Table(
            show_header=True, header_style="bold red", expand=True, width=140
        )
        error_table.add_column("#", style="dim", width=2, justify="right")
        error_table.add_column("Tool", style="cyan", width=8)
        error_table.add_column("Source", style="yellow", width=12)
        error_table.add_column("Reference", style="blue", width=18)
        error_table.add_column(
            "Error Description", style="white", min_width=80, no_wrap=False
        )

        for i, error in enumerate(all_errors, 1):
            error_table.add_row(
                str(i),
                error["tool_type"],
                error["source"],
                error["reference"],
                error["message"],
            )

        console.print(error_table)

    # Display warnings table
    if all_warnings:
        console.print(
            f"\n⚠️  [bold yellow]{len(all_warnings)} warnings found[/bold yellow]"
        )
        console.print(
            "\n[bold yellow]⚠️  WARNINGS FOUND[/bold yellow]", justify="center"
        )

        warning_table = Table(
            show_header=True, header_style="bold yellow", expand=True, width=140
        )
        warning_table.add_column("#", style="dim", width=2, justify="right")
        warning_table.add_column("Tool", style="cyan", width=8)
        warning_table.add_column("Source", style="yellow", width=12)
        warning_table.add_column("Reference", style="blue", width=18)
        warning_table.add_column(
            "Warning Description", style="white", min_width=80, no_wrap=False
        )

        for i, warning in enumerate(all_warnings, 1):
            warning_table.add_row(
                str(i),
                warning["tool_type"],
                warning["source"],
                warning["reference"],
                warning["message"],
            )

        console.print(warning_table)

    # Display suggestions table
    if show_suggestions and result.suggestions:
        suggestion_count = len(result.suggestions)
        console.print(
            f"\n💡 [bold cyan]{suggestion_count} suggestions available[/bold cyan]"
        )
        console.print(
            "\n[bold cyan]💡 IMPROVEMENT SUGGESTIONS[/bold cyan]", justify="center"
        )

        suggestion_table = Table(show_header=True, header_style="bold cyan")
        suggestion_table.add_column("#", style="dim", width=6, justify="right")
        suggestion_table.add_column("Priority", style="magenta", width=14)
        suggestion_table.add_column("Suggestion", style="white")

        for i, suggestion in enumerate(result.suggestions, 1):
            priority = _get_suggestion_priority(suggestion)
            suggestion_table.add_row(str(i), priority, suggestion)

        console.print(suggestion_table)


def _get_tool_type(message: str, layer_name: str) -> str:
    """Determine tool type from message and layer.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        The display label for the originating tool family.
    """
    if "[MIRI-" in message or "[FILE-" in message or "[STRUCT-" in message:
        return "MIRI"
    elif "[PEP" in message:
        return "Standard"
    elif any(
        tool in message.lower()
        for tool in [
            "bandit",
            "safety",
            "mypy",
            "flake8",
            "black",
            "isort",
            "twine",
            "check-wheel",
            "pyroma",
        ]
    ):
        return "Third-party"
    elif layer_name == "Standard WHL":
        return "Standard"
    elif layer_name == "MIRI Compliance":
        return "MIRI"
    else:
        return "Third-party"


# A finding that names a rule carries its id in brackets. The marker
# selects which pattern applies; the pattern extracts the id.
_MIRI_RULE: Final[re.Pattern[str]] = re.compile(r"\[MIRI-[A-Z]+-\d+\]")
_BRACKETED_RULE: Final[re.Pattern[str]] = re.compile(r"\[([A-Z]+-\d+)\]")
_PEP_RULE: Final[re.Pattern[str]] = re.compile(r"\[PEP(\d+)")

MIRI_MARKER: Final[str] = "[MIRI-"
FILE_MARKER: Final[str] = "[FILE-"
STRUCT_MARKER: Final[str] = "[STRUCT-"
PEP_MARKER: Final[str] = "[PEP"

BRACKETS: Final[str] = "[]"


@dataclass(frozen=True)
class ToolSource:
    """A tool that names itself in a finding message.

    The six of these were listed twice — once in `_get_source` mapping
    a word to a display name, once in `_get_reference` mapping the same
    word to a URL. Two chains over one vocabulary, so a tool could be
    renamed in one and not the other.

    Attributes:
        marker: The word to look for, matched against lowercased text.
        name: What the finding reports as its source.
        reference: Where the tool's documentation lives.
    """

    marker: str
    name: str
    reference: str


@dataclass(frozen=True)
class LayerSource:
    """A validation layer that reports under a name of its own.

    Attributes:
        name: What findings from this layer report as their source.
        reference: Where the layer's rules are documented.
    """

    name: str
    reference: str


TOOLS: Final[tuple[ToolSource, ...]] = (
    ToolSource("bandit", "bandit", "bandit.readthedocs.io"),
    ToolSource("safety", "safety", "pyup.io/safety"),
    ToolSource("mypy", "mypy", "mypy.readthedocs.io"),
    ToolSource("check-wheel", "check-wheel-contents", "peps.python.org/pep-0427"),
    ToolSource("twine", "twine check", "twine.readthedocs.io"),
    ToolSource("pyroma", "pyroma", "github.com/regebro/pyroma"),
)

LAYERS: Final[dict[str, LayerSource]] = {
    "Standard WHL": LayerSource("WHL Standard", "peps.python.org/pep-0427"),
    "Changelog": LayerSource("MIRI Changelog", "miri-standard.org/changelog"),
}

# Where a finding points when it names a rule, a PEP, or nothing.
MIRI_RULES_REFERENCE: Final[str] = "miri-standard.org/rules"
PEP_INDEX_REFERENCE: Final[str] = "peps.python.org"
PEP_REFERENCE_PREFIX: Final[str] = "peps.python.org/pep-"
DEFAULT_REFERENCE: Final[str] = "miri-standard.org"

# PEP numbers are written to four digits: PEP 427 is pep-0427.
PEP_NUMBER_WIDTH: Final[int] = 4

# The markers that mean a finding names a MIRI rule.
RULE_MARKERS: Final[tuple[str, ...]] = (MIRI_MARKER, FILE_MARKER, STRUCT_MARKER)


def _tool_in(message: str) -> ToolSource | None:
    """The tool a finding message names, if it names one.

    Args:
        message: The finding message text.

    Returns:
        The tool, or None when no tool names itself.
    """
    lowered = message.lower()
    for tool in TOOLS:
        if tool.marker in lowered:
            return tool
    return None


def _rule_id_in(message: str) -> str:
    """The rule id a finding message declares, if it declares one.

    Args:
        message: The finding message text.

    Returns:
        The rule id as it should be shown, or "" when the message
        carries no recognisable one.
    """
    if MIRI_MARKER in message:
        match = _MIRI_RULE.search(message)
        if match:
            return match.group(0).strip(BRACKETS)

    if FILE_MARKER in message or STRUCT_MARKER in message:
        match = _BRACKETED_RULE.search(message)
        if match:
            return f"MIRI {match.group(1)}"

    if PEP_MARKER in message:
        match = _PEP_RULE.search(message)
        if match:
            return f"PEP {match.group(1)}"

    return ""


def _get_source(message: str, layer_name: str) -> str:
    """Extract source tool/rule from message.

    The chain this replaces returned a rule id only from inside
    `if match:`, with nothing after it — so a message carrying a marker
    whose pattern did not match fell off the end and returned None,
    despite the declared `str`. `"[MIRI-x]"` and `"[PEP] no digits"`
    both did exactly that.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        The rule id, the tool name, or the layer's own name.
    """
    rule_id = _rule_id_in(message)
    if rule_id:
        return rule_id

    tool = _tool_in(message)
    if tool is not None:
        return tool.name

    layer = LAYERS.get(layer_name)
    if layer is not None:
        return layer.name

    return layer_name


def _get_reference(message: str, layer_name: str) -> str:
    """Get reference URL for the issue.

    An eleven-arm if/elif chain at nesting depth 10, restating the
    marker, tool and layer vocabularies that `_get_source` matches on —
    a third copy of one closed set.

    Args:
        message: The finding message text.
        layer_name: The validation layer that produced the finding.

    Returns:
        A documentation URL for the finding's rule or tool.
    """
    if any(marker in message for marker in RULE_MARKERS):
        return MIRI_RULES_REFERENCE

    if PEP_MARKER in message:
        match = _PEP_RULE.search(message)
        if not match:
            return PEP_INDEX_REFERENCE
        return f"{PEP_REFERENCE_PREFIX}{match.group(1).zfill(PEP_NUMBER_WIDTH)}"

    tool = _tool_in(message)
    if tool is not None:
        return tool.reference

    layer = LAYERS.get(layer_name)
    if layer is not None:
        return layer.reference

    return DEFAULT_REFERENCE


def _get_suggestion_priority(suggestion: str) -> str:
    """Determine priority level for suggestion.

    Args:
        suggestion: The suggestion text to classify.

    Returns:
        The priority label (CRITICAL/HIGH/MEDIUM/LOW).
    """
    if any(
        word in suggestion.lower()
        for word in ["critical", "missing", "required", "error"]
    ):
        return "CRITICAL"
    elif any(
        word in suggestion.lower() for word in ["important", "recommended", "should"]
    ):
        return "HIGH"
    elif any(word in suggestion.lower() for word in ["consider", "improve", "enhance"]):
        return "MEDIUM"
    else:
        return "LOW"


def save_json_results(payload: LintPayload, output_path: Path) -> None:
    """Save the enveloped lint payload to a JSON file.

    Args:
        payload: The lint payload to write.
        output_path: Destination file path.
    """
    import json

    with output_path.open("w") as f:
        json.dump(build_success_envelope(payload), f, indent=2, ensure_ascii=False)


def _result_to_csv(payload: LintPayload) -> str:
    """Render the lint payload as CSV text.

    Args:
        payload: The lint payload to render.

    Returns:
        The CSV document (header + one summary row).
    """
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Score", "Status", "Errors", "Warnings", "Suggestions"])
    writer.writerow(
        [
            f"{payload.score:.1f}",
            "PASS" if payload.is_valid else "FAIL",
            payload.total_errors,
            payload.total_warnings,
            len(payload.suggestions),
        ]
    )
    return buffer.getvalue()


def save_csv_results(payload: LintPayload, output_path: Path) -> None:
    """Save the lint payload to a CSV file.

    Args:
        payload: The lint payload to write.
        output_path: Destination file path.
    """
    with output_path.open("w", newline="") as f:
        f.write(_result_to_csv(payload))


def determine_success(result: LinterReport, fail_on: str) -> bool:
    """Determine if validation should be considered successful.

    Args:
        result: The full linter report.
        fail_on: Minimum severity that fails the run (a FailLevel value).

    Returns:
        True when no findings at or above the threshold exist.
    """
    level = FailLevel(fail_on)
    if level is FailLevel.ERROR:
        return len(result.errors) == 0
    if level is FailLevel.WARNING:
        return len(result.errors) == 0 and len(result.warnings) == 0
    return result.is_valid
