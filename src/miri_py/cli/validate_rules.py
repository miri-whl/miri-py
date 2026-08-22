"""CLI command for validating rule definition files against JSON schema.

This command validates rule definition JSON files to ensure they conform
to the MIRI Linter rule set schema.
"""

import sys
from pathlib import Path

import rich_click as click
from rich.console import Console
from rich.panel import Panel

from miri_py.linter.rules.schema_validator import RuleSchemaValidator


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
    console = getattr(ctx.obj, "console", None) or Console()

    # Handle schema version request
    if schema_version:
        validator = RuleSchemaValidator()
        if validator.is_available():
            version = validator.get_schema_version()
            console.print(f"📋 Rule Set Schema Version: {version or 'Unknown'}")
        else:
            console.print("❌ Schema validation not available")
            console.print("Install jsonschema: pip install jsonschema")
            sys.exit(1)
        return

    # Set up console output level
    if quiet:
        console.quiet = True
    elif verbose:
        console.verbose = True

    # Default to built-in rules if no path specified
    if rules_path is None:
        rules_path = Path(__file__).parent.parent / "linter" / "rules" / "definitions"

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
        console.print("❌ Schema validation not available", style="red")
        console.print("Install jsonschema: pip install jsonschema")
        sys.exit(1)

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
    console: Console, valid_files: list, invalid_files: list, verbose: bool
) -> None:
    """Display validation results in a formatted table.

    Args:
        console: Rich console for output
        valid_files: List of valid file paths
        invalid_files: List of (file_path, errors) tuples for invalid files
        verbose: Whether to show detailed error information
    """
    total_files = len(valid_files) + len(invalid_files)

    # Summary statistics
    console.print("\n📊 Validation Summary:")
    console.print(f"  • Total files: {total_files}")
    console.print(f"  • Valid: {len(valid_files)}", style="green")
    console.print(
        f"  • Invalid: {len(invalid_files)}", style="red" if invalid_files else "green"
    )

    # Show invalid files with errors
    if invalid_files:
        console.print("\n❌ Files with validation errors:")

        for file_path, errors in invalid_files:
            console.print(f"\n  📄 {file_path}", style="red bold")

            if verbose:
                for error in errors:
                    console.print(f"    • {error}", style="red")
            else:
                # Show first few errors
                for error in errors[:3]:
                    console.print(f"    • {error}", style="red")
                if len(errors) > 3:
                    console.print(
                        f"    • ... and {len(errors) - 3} more errors", style="red dim"
                    )

    # Show valid files in verbose mode
    if verbose and valid_files:
        console.print("\n✅ Valid files:")
        for file_path in valid_files:
            console.print(f"  • {file_path}", style="green")

    # Final status
    if invalid_files:
        console.print(
            f"\n❌ Validation failed for {len(invalid_files)} files", style="red bold"
        )
    else:
        console.print("\n✅ All rule files are valid!", style="green bold")
