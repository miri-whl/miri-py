"""JSON Schema validation for rule definition files.

This module provides utilities to validate rule definition JSON files
against the official MIRI Linter rule set schema.
"""

import json
import logging
from pathlib import Path
from typing import Any

try:
    import jsonschema
    from jsonschema import Draft202012Validator

    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False

from miri_py.core.models import AppConfig

from ...constants.files import ProjectDirectory
from ...core.schema_loader import JsonSchemaDocument
from .location import builtin_definitions_dir


class RuleSchemaValidator:
    """Validates rule definition files against JSON schema."""

    def __init__(self, config: AppConfig | None = None) -> None:
        """Initialize the schema validator.

        Args:
            config: Application configuration
        """
        self.config = config or AppConfig()
        self.logger = logging.getLogger(__name__)

        # Load the schema
        self.schema_path = (
            Path(__file__).parent / ProjectDirectory.SCHEMAS / "rule-set-v1.json"
        )
        self.schema: dict[str, Any] | None = None
        self.validator: Draft202012Validator | None = None

        if JSONSCHEMA_AVAILABLE:
            self._load_schema()
        else:
            self.logger.warning(
                "jsonschema library not available. Rule validation will be skipped. "
                "Install with: pip install jsonschema"
            )

    def _load_schema(self) -> None:
        """Load the JSON schema from file."""
        try:
            if not self.schema_path.exists():
                self.logger.error(f"Schema file not found: {self.schema_path}")
                return

            with open(self.schema_path, encoding="utf-8") as f:
                schema: dict[str, Any] = json.load(f)

            # Bound to the attribute only once it is known to be a
            # document; the attribute is `dict | None`, and reading it
            # back here handed `None` to both jsonschema calls as far as
            # a type checker could tell.
            self.schema = schema
            self.validator = Draft202012Validator(schema)

            try:
                Draft202012Validator.check_schema(schema)
                self.logger.debug("Rule set schema loaded and validated successfully")
            except jsonschema.SchemaError as e:
                self.logger.error(f"Invalid schema: {e}")
                self.validator = None

        except Exception as e:
            self.logger.error(f"Failed to load schema: {e}")
            self.schema = None
            self.validator = None

    def validate_rule_file(self, rule_file_path: Path) -> tuple[bool, list[str]]:
        """Validate a rule definition file against the schema.

        Args:
            rule_file_path: Path to the rule definition JSON file

        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        if not JSONSCHEMA_AVAILABLE:
            return True, ["jsonschema library not available - validation skipped"]

        if not self.validator:
            return False, ["Schema validator not initialized"]

        try:
            # Load the rule file
            with open(rule_file_path, encoding="utf-8") as f:
                rule_data = json.load(f)

            # Validate against schema
            errors = []
            for error in self.validator.iter_errors(rule_data):
                error_path = " -> ".join(str(p) for p in error.absolute_path)
                error_msg = f"Path '{error_path}': {error.message}"
                errors.append(error_msg)

            is_valid = len(errors) == 0

            if is_valid:
                self.logger.debug(f"Rule file validation passed: {rule_file_path}")
            else:
                self.logger.warning(f"Rule file validation failed: {rule_file_path}")
                for error in errors:
                    self.logger.warning(f"  - {error}")

            return is_valid, errors

        except json.JSONDecodeError as e:
            error_msg = f"Invalid JSON: {e}"
            self.logger.error(f"JSON parsing failed for {rule_file_path}: {error_msg}")
            return False, [error_msg]

        except FileNotFoundError:
            error_msg = f"Rule file not found: {rule_file_path}"
            self.logger.error(error_msg)
            return False, [error_msg]

        except Exception as e:
            error_msg = f"Validation error: {e}"
            self.logger.error(
                f"Unexpected error validating {rule_file_path}: {error_msg}"
            )
            return False, [error_msg]

    def validate_rule_directory(
        self, rules_dir: Path
    ) -> dict[str, tuple[bool, list[str]]]:
        """Validate all rule files in a directory.

        Args:
            rules_dir: Directory containing rule definition files

        Returns:
            Dictionary mapping file paths to (is_valid, errors) tuples
        """
        results: dict[str, tuple[bool, list[str]]] = {}

        if not rules_dir.exists():
            self.logger.warning(f"Rules directory not found: {rules_dir}")
            return results

        # Find all JSON files recursively
        json_files = list(rules_dir.rglob("*.json"))

        if not json_files:
            self.logger.info(f"No JSON rule files found in {rules_dir}")
            return results

        self.logger.info(f"Validating {len(json_files)} rule files in {rules_dir}")

        for json_file in json_files:
            # Skip schema files
            if "schemas" in json_file.parts:
                continue

            is_valid, errors = self.validate_rule_file(json_file)
            results[str(json_file)] = (is_valid, errors)

        # Summary
        valid_count = sum(1 for is_valid, _ in results.values() if is_valid)
        total_count = len(results)

        if total_count > 0:
            self.logger.info(
                f"Validation complete: {valid_count}/{total_count} files passed"
            )

        return results

    def get_schema_version(self) -> str | None:
        """Get the version of the loaded schema.

        Returns:
            Schema version string or None if not available
        """
        if not self.schema:
            return None
        # `self.schema.get("version")` returned `JsonValue`, so a schema
        # declaring a number there handed a non-string back through a
        # `str | None` annotation and every caller's `or ""`.
        return JsonSchemaDocument.of(self.schema).declared_version() or None

    def is_available(self) -> bool:
        """Check if schema validation is available.

        Returns:
            True if jsonschema is available and schema is loaded
        """
        return JSONSCHEMA_AVAILABLE and self.validator is not None


def validate_rule_files_cli(rules_dir: Path | None = None) -> int:
    """CLI function to validate rule files.

    Args:
        rules_dir: Directory to validate, defaults to built-in rules

    Returns:
        Exit code (0 for success, 1 for validation errors)
    """
    if rules_dir is None:
        rules_dir = builtin_definitions_dir()

    validator = RuleSchemaValidator()

    if not validator.is_available():
        print("❌ Schema validation not available")
        print("Install jsonschema: pip install jsonschema")
        return 1

    print(f"🔍 Validating rule files in: {rules_dir}")
    print(f"📋 Using schema version: {validator.get_schema_version()}")
    print()

    results = validator.validate_rule_directory(rules_dir)

    if not results:
        print("⚠️  No rule files found to validate")
        return 0

    # Display results
    valid_files = []
    invalid_files = []

    for file_path, (is_valid, errors) in results.items():
        relative_path = Path(file_path).relative_to(rules_dir)

        if is_valid:
            valid_files.append(str(relative_path))
            print(f"✅ {relative_path}")
        else:
            invalid_files.append(str(relative_path))
            print(f"❌ {relative_path}")
            for error in errors:
                print(f"   {error}")
            print()

    # Summary
    total = len(results)
    valid_count = len(valid_files)
    invalid_count = len(invalid_files)

    print(f"📊 Summary: {valid_count}/{total} files passed validation")

    if invalid_count > 0:
        print(f"❌ {invalid_count} files have validation errors")
        return 1
    else:
        print("✅ All rule files are valid!")
        return 0


if __name__ == "__main__":
    import sys

    rules_path = None
    if len(sys.argv) > 1:
        rules_path = Path(sys.argv[1])

    exit_code = validate_rule_files_cli(rules_path)
    sys.exit(exit_code)
