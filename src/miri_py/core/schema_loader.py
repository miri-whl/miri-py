"""
Schema loader and validator for MIRI Standard

Loads and validates JSON schemas for MIRI metadata files with enhanced
error reporting, version management, and integration with Pydantic models.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import jsonschema  # type: ignore
    from jsonschema import Draft7Validator

    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

from ..constants.errors import (
    ERROR_FILE_NOT_FOUND,
    ERROR_INVALID_JSON,
    ERROR_SCHEMA_VALIDATION,
)
from ..constants.metadata import (
    MIRI_API_GRAPH_FILE,
    MIRI_MANIFEST_FILE,
    MIRI_MIGRATION_FILE,
    MIRI_PATTERNS_FILE,
)
from .models import ValidationResult
from .types import JSONDict, StringList


class SchemaLoader:
    """Load and validate JSON schemas for MIRI metadata.

    Provides comprehensive schema loading, validation, and error reporting
    with support for schema versioning and detailed validation messages.
    """

    # Schema name mappings for convenience
    SCHEMA_MAPPINGS = {
        "manifest": "sdk-manifest-v1.json",
        "patterns": "usage-patterns-v1.json",
        "migration": "migration-guide-v1.json",
        "api-graph": "api-graph-v1.json",
        MIRI_MANIFEST_FILE: "sdk-manifest-v1.json",
        MIRI_PATTERNS_FILE: "usage-patterns-v1.json",
        MIRI_MIGRATION_FILE: "migration-guide-v1.json",
        MIRI_API_GRAPH_FILE: "api-graph-v1.json",
    }

    def __init__(self, schemas_dir: Optional[Path] = None) -> None:
        """Initialize schema loader.

        Args:
            schemas_dir: Directory containing schema files
        """
        if schemas_dir:
            self.schemas_dir = schemas_dir
        else:
            # Default to bundled schemas
            self.schemas_dir = Path(__file__).parent.parent / "schemas"

        self._schema_cache: Dict[str, JSONDict] = {}
        self._validator_cache: Dict[str, Draft7Validator] = {}
        self._available_schemas: Optional[Set[str]] = None

    def get_available_schemas(self) -> Set[str]:
        """Get list of available schema files.

        Returns:
            Set of available schema file names
        """
        if self._available_schemas is None:
            self._available_schemas = set()
            if self.schemas_dir.exists():
                for schema_file in self.schemas_dir.glob("*.json"):
                    self._available_schemas.add(schema_file.name)

        return self._available_schemas

    def resolve_schema_name(self, schema_name: str) -> str:
        """Resolve schema name using mappings.

        Args:
            schema_name: Schema name or alias

        Returns:
            Actual schema file name
        """
        return self.SCHEMA_MAPPINGS.get(schema_name, schema_name)

    def load_schema(self, schema_name: str) -> Optional[JSONDict]:
        """Load a JSON schema by name.

        Args:
            schema_name: Name of schema file or alias (e.g., 'manifest' or 'sdk-manifest-v1.json')

        Returns:
            Loaded schema or None if not found
        """
        # Resolve schema name using mappings
        resolved_name = self.resolve_schema_name(schema_name)

        if resolved_name in self._schema_cache:
            return self._schema_cache[resolved_name]

        schema_path = self.schemas_dir / resolved_name
        if not schema_path.exists():
            return None

        try:
            with open(schema_path, encoding="utf-8") as f:
                schema_data = json.load(f)

            # Ensure we have a dictionary
            if not isinstance(schema_data, dict):
                print(f"Schema {resolved_name} is not a valid JSON object")
                return None

            self._schema_cache[resolved_name] = schema_data
            return schema_data

        except json.JSONDecodeError as e:
            print(f"Invalid JSON in schema {resolved_name}: {e}")
            return None
        except Exception as e:
            print(f"Error loading schema {resolved_name}: {e}")
            return None

    def get_validator(self, schema_name: str) -> Optional[Draft7Validator]:
        """Get a validator for a schema.

        Args:
            schema_name: Name of schema file or alias

        Returns:
            Validator instance or None if schema not found
        """
        if not HAS_JSONSCHEMA:
            return None

        resolved_name = self.resolve_schema_name(schema_name)

        if resolved_name in self._validator_cache:
            return self._validator_cache[resolved_name]

        schema = self.load_schema(schema_name)
        if not schema:
            return None

        try:
            validator = Draft7Validator(schema)
            self._validator_cache[resolved_name] = validator
            return validator
        except Exception as e:
            print(f"Error creating validator for {resolved_name}: {e}")
            return None

    def validate_data(self, data: JSONDict, schema_name: str) -> ValidationResult:
        """Validate data against a schema.

        Args:
            data: Data to validate
            schema_name: Name of schema to validate against

        Returns:
            ValidationResult with detailed validation information
        """
        if not HAS_JSONSCHEMA:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=["jsonschema package not available for validation"],
                warnings=[],
                suggestions=["Install jsonschema: pip install jsonschema"],
            )

        validator = self.get_validator(schema_name)
        if not validator:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Schema {schema_name} not found or invalid"],
                warnings=[],
                suggestions=[
                    f"Available schemas: {', '.join(self.get_available_schemas())}"
                ],
            )

        errors = []
        warnings = []
        suggestions = []

        try:
            # Collect all validation errors
            for error in validator.iter_errors(data):
                error_path = (
                    " -> ".join(str(p) for p in error.absolute_path)
                    if error.absolute_path
                    else "root"
                )
                error_msg = f"At '{error_path}': {error.message}"

                # Categorize errors vs warnings based on severity
                if error.validator in ["required", "type", "format"]:
                    errors.append(error_msg)
                else:
                    warnings.append(error_msg)

                # Add suggestions based on error type
                if error.validator == "required":
                    suggestions.append(f"Add required field: {error.validator_value}")
                elif error.validator == "type":
                    suggestions.append(f"Expected type: {error.validator_value}")
                elif error.validator == "format":
                    suggestions.append(f"Use format: {error.validator_value}")

            is_compliant = len(errors) == 0
            compliance_level = (
                "full"
                if is_compliant and len(warnings) == 0
                else "partial" if is_compliant else "none"
            )

            return ValidationResult(
                is_compliant=is_compliant,
                compliance_level=compliance_level,
                errors=errors,
                warnings=warnings,
                suggestions=suggestions,
                metadata={
                    "schema": schema_name,
                    "total_issues": len(errors) + len(warnings),
                },
            )

        except Exception as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Validation error: {e}"],
                warnings=[],
                suggestions=["Check data format and schema compatibility"],
            )

    def validate_file(self, file_path: Path, schema_name: str) -> ValidationResult:
        """Validate a JSON file against a schema.

        Args:
            file_path: Path to JSON file to validate
            schema_name: Name of schema to validate against

        Returns:
            ValidationResult with detailed validation information
        """
        if not file_path.exists():
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[ERROR_FILE_NOT_FOUND.format(path=file_path)],
                warnings=[],
                suggestions=[f"Create the file: {file_path}"],
            )

        try:
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)

            result = self.validate_data(data, schema_name)
            result.metadata["file_path"] = str(file_path)
            return result

        except json.JSONDecodeError as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[ERROR_INVALID_JSON.format(path=file_path, error=str(e))],
                warnings=[],
                suggestions=[
                    "Fix JSON syntax errors",
                    "Use a JSON validator to check format",
                ],
            )
        except Exception as e:
            return ValidationResult(
                is_compliant=False,
                compliance_level="none",
                errors=[f"Error reading file {file_path}: {e}"],
                warnings=[],
                suggestions=["Check file permissions and format"],
            )

    def get_schema_info(self, schema_name: str) -> Optional[JSONDict]:
        """Get information about a schema.

        Args:
            schema_name: Name of schema file or alias

        Returns:
            Dictionary with schema metadata or None if not found
        """
        schema = self.load_schema(schema_name)
        if not schema:
            return None

        return {
            "title": schema.get("title", "Unknown"),
            "description": schema.get("description", "No description"),
            "version": (
                schema.get("$id", "").split("/")[-1] if "$id" in schema else "unknown"
            ),
            "required_fields": schema.get("required", []),
            "properties": list(schema.get("properties", {}).keys()),
        }

    def list_schemas(self) -> List[JSONDict]:
        """List all available schemas with their information.

        Returns:
            List of schema information dictionaries
        """
        schemas = []
        for schema_file in self.get_available_schemas():
            info = self.get_schema_info(schema_file)
            if info:
                info["filename"] = schema_file
                schemas.append(info)

        return schemas
