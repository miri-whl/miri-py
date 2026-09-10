"""CLI command for validating rule definition files against JSON schema.

This command validates rule definition JSON files to ensure they conform
to the MIRI Linter rule set schema.
"""

import sys
from pathlib import Path
from typing import Final

import rich_click as click
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.panel import Panel

from miri_py.linter.rules.schema_validator import RuleSchemaValidator

from ..linter.rules.location import builtin_definitions_dir
from .main import MIRIContext
from .output import ErrorCode, emit_error, emit_success, json_output_option


class RuleFileResult(BaseModel):
    """One rule definition file, checked against the rule-set schema."""

    model_config = ConfigDict(frozen=True)

    path: str = Field(default="")
    valid: bool = Field(default=False)
    errors: list[str] = Field(default_factory=list)


class ValidateRulesPayload(BaseModel):
    """Machine payload for `miri validate-rules`."""

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="validate-rules")
    rules_path: str = Field(default="")
    schema_version: str = Field(default="")
    files: list[RuleFileResult] = Field(default_factory=list)
    valid_count: int = Field(default=0)
    invalid_count: int = Field(default=0)


# How many errors a file's report lists before summarising.
MAX_SHOWN_ERRORS: Final[int] = 3


@click.command("validate-rules")
@click.argument(
    "rules_path",
    type=click.Path(exists=True, path_type=Path),
    required=False,
    metavar="[RULES_PATH]",
)
@click.option("--schema-version", is_flag=True, help="Show the schema version and exit")
@click.option("--quiet", "-q", is_flag=True, help="Suppress output except for errors")
@click.option(
    "--verbose", "-v", is_flag=True, help="Show detailed validation information"
)
@json_output_option
@click.pass_context
def validate_rules(
    ctx: click.Context,
    rules_path: Path | None,
    schema_version: bool,
    quiet: bool,
    verbose: bool,
) -> None:
    """Validate rule definition files against JSON schema.

    Validates rule definition JSON files to ensure they conform to the
    MIRI Linter rule set schema. This helps catch errors early and ensures
    consistency across rule definitions.

    RULES_PATH can be:
    - A directory containing rule JSON files (validates all recursively)
    - A single JSON rule file
    - Omitted to validate built-in rules

    Examples:

        # Validate built-in rules
        miri validate-rules

        # Validate custom rules directory
        miri validate-rules /path/to/custom/rules

        # Validate single rule file
        miri validate-rules my-rule.json

        # Show schema version
        miri validate-rules --schema-version

    Note: this validates the LEGACY rule engine's definitions. The MIRI
    Standard checks live in the vendored canonical mirror and are verified
    at every load; prefer `miri score`.
    """
    console = MIRIContext.of(ctx).console
    machine = MIRIContext.of(ctx).json_output
    quiet = quiet or machine

    # Handle schema version request
    if schema_version:
        validator = RuleSchemaValidator()
        if not validator.is_available():
            if machine:
                emit_error(
                    ErrorCode.VALIDATION_ERROR,
                    "schema validation is unavailable; jsonschema is not installed",
                    command="validate-rules",
                )
            console.print("❌ Schema validation not available")
            console.print("Install jsonschema: pip install jsonschema")
            sys.exit(1)
        version = validator.get_schema_version() or ""
        if machine:
            emit_success(ValidateRulesPayload(schema_version=version))
            return
        console.print(f"📋 Rule Set Schema Version: {version or 'Unknown'}")
        return

    # Rich's Console has `quiet`; it has no `verbose`. The assignment
    # that stood here created a dynamic attribute nothing ever read, so
    # it did nothing — the flag reaches its only consumer as the
    # `verbose` parameter passed to `_display_validation_results`.
    if quiet:
        console.quiet = True

    # Default to built-in rules if no path specified
    if rules_path is None:
        rules_path = builtin_definitions_dir()

    if not quiet:
        console.print(
            Panel(
                f"🔍 Validating Rule Definitions\n\n"
                f"📁 Path: {rules_path}\n"
                f"📋 Schema: rule-set-v1.json",
                title="MIRI Rule Validation",
                border_style="blue",
            )
        )

    # Initialize validator
    validator = RuleSchemaValidator()

    if not validator.is_available():
        if machine:
            emit_error(
                ErrorCode.VALIDATION_ERROR,
                "schema validation is unavailable; jsonschema is not installed",
                command="validate-rules",
            )
        console.print("❌ Schema validation not available", style="red")
        console.print("Install jsonschema: pip install jsonschema")
        sys.exit(1)

    if machine:
        _emit_machine_report(validator, rules_path)
        return

    # Validate rules
    if rules_path.is_file():
        # Single file validation
        is_valid, errors = validator.validate_rule_file(rules_path)

        if is_valid:
            if not quiet:
                console.print("✅ Rule file is valid!", style="green")
        else:
            console.print(f"❌ Validation failed for {rules_path.name}:", style="red")
            for error in errors:
                console.print(f"  • {error}", style="red")
            sys.exit(1)

    else:
        # Directory validation
        results = validator.validate_rule_directory(rules_path)

        if not results:
            console.print("⚠️  No rule files found to validate", style="yellow")
            return

        # Count results
        valid_files = []
        invalid_files = []

        for file_path, (is_valid, errors) in results.items():
            relative_path = Path(file_path).relative_to(rules_path)

            if is_valid:
                valid_files.append(str(relative_path))
            else:
                invalid_files.append((str(relative_path), errors))

        # Display results
        if not quiet:
            _display_validation_results(console, valid_files, invalid_files, verbose)

        # Exit with error if any files failed
        if invalid_files:
            if quiet:
                console.print(f"❌ {len(invalid_files)} rule files failed validation")
            sys.exit(1)
        else:
            if quiet:
                console.print(f"✅ All {len(valid_files)} rule files are valid")


def _display_validation_results(
    console: Console,
    valid_files: list[str],
    invalid_files: list[tuple[str, list[str]]],
    verbose: bool,
) -> None:
    """Display validation results in a formatted table.

    Args:
        console: Rich console for output
        valid_files: List of valid file paths
        invalid_files: List of (file_path, errors) tuples for invalid files
        verbose: Whether to show detailed error information
    """
    console.print("\n📊 Validation Summary:")
    console.print(f"  • Total files: {len(valid_files) + len(invalid_files)}")
    console.print(f"  • Valid: {len(valid_files)}", style="green")
    console.print(
        f"  • Invalid: {len(invalid_files)}", style="red" if invalid_files else "green"
    )

    if invalid_files:
        console.print("\n❌ Files with validation errors:")
        for file_path, errors in invalid_files:
            console.print(f"\n  📄 {file_path}", style="red bold")
            _print_errors(console, errors, verbose=verbose)

    if verbose and valid_files:
        console.print("\n✅ Valid files:")
        for file_path in valid_files:
            console.print(f"  • {file_path}", style="green")

    if invalid_files:
        console.print(
            f"\n❌ Validation failed for {len(invalid_files)} files", style="red bold"
        )
    else:
        console.print("\n✅ All rule files are valid!", style="green bold")


def _print_errors(console: Console, errors: list[str], *, verbose: bool) -> None:
    """Print one file's errors, trimmed unless asked for all of them.

    The trim was written as a bare `[:3]` and a bare `- 3` while the
    guard beside them read `MAX_SHOWN_ERRORS` — three spellings of one
    number, two of which would not follow if the constant changed.

    Args:
        console: Rich console for output.
        errors: What the file's validation reported.
        verbose: Whether to show every error.
    """
    shown = errors if verbose else errors[:MAX_SHOWN_ERRORS]
    for error in shown:
        console.print(f"    • {error}", style="red")

    hidden = len(errors) - len(shown)
    if hidden:
        console.print(f"    • ... and {hidden} more errors", style="red dim")


def _emit_machine_report(validator: RuleSchemaValidator, rules_path: Path) -> None:
    """Emit the validation result as one JSON document.

    Args:
        validator: The bound schema validator.
        rules_path: A rule file, or a directory of them.

    Note:
        Files are reported in sorted path order so two runs over the same
        tree emit the same array in the same sequence, rather than
        whatever order the directory read happened to yield
        (MIRI-CLI-012).
    """
    if rules_path.is_file():
        valid, errors = validator.validate_rule_file(rules_path)
        results = [
            RuleFileResult(path=str(rules_path), valid=valid, errors=list(errors))
        ]
    else:
        raw = validator.validate_rule_directory(rules_path)
        results = [
            RuleFileResult(path=str(path), valid=valid, errors=list(errors))
            for path, (valid, errors) in sorted(raw.items())
        ]

    invalid = [entry for entry in results if not entry.valid]
    if invalid:
        emit_error(
            ErrorCode.VALIDATION_ERROR,
            f"{len(invalid)} rule definition file(s) do not match the schema",
            command="validate-rules",
            details={"invalid": [entry.path for entry in invalid]},
        )
    emit_success(
        ValidateRulesPayload(
            rules_path=str(rules_path),
            schema_version=validator.get_schema_version() or "",
            files=results,
            valid_count=len(results) - len(invalid),
            invalid_count=len(invalid),
        )
    )
