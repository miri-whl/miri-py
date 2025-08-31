"""
Schema loader and validator for MIRI Standard

Loads and validates JSON schemas for MIRI metadata files.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import jsonschema  # type: ignore

    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False


class SchemaLoader:
    """Load and validate JSON schemas for MIRI metadata."""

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

        self._schema_cache: Dict[str, Dict[str, Any]] = {}

    def load_schema(self, schema_name: str) -> Optional[Dict[str, Any]]:
        """Load a JSON schema by name.

        Args:
            schema_name: Name of schema file (e.g., 'sdk-manifest-v1.json')

        Returns:
            Loaded schema or None if not found
        """
        if schema_name in self._schema_cache:
            return self._schema_cache[schema_name]

        schema_path = self.schemas_dir / schema_name
        if not schema_path.exists():
            return None

        try:
            with open(schema_path) as f:
                schema_data = json.load(f)

            # Ensure we have a dictionary
            if not isinstance(schema_data, dict):
                print(f"Schema {schema_name} is not a valid JSON object")
                return None

            self._schema_cache[schema_name] = schema_data
            return schema_data

        except Exception as e:
            print(f"Error loading schema {schema_name}: {e}")
            return None

    def validate_data(self, data: Dict[str, Any], schema_name: str) -> List[str]:
        """Validate data against a schema.

        Args:
            data: Data to validate
            schema_name: Name of schema to validate against

        Returns:
            List of validation errors (empty if valid)
        """
        if not HAS_JSONSCHEMA:
            return ["jsonschema package not available for validation"]

        schema = self.load_schema(schema_name)
        if not schema:
            return [f"Schema {schema_name} not found"]

        try:
            jsonschema.validate(data, schema)
            return []  # No errors

        except jsonschema.ValidationError as e:
            return [str(e)]
        except Exception as e:
            return [f"Validation error: {e}"]

    def validate_file(self, file_path: Path, schema_name: str) -> List[str]:
        """Validate a JSON file against a schema.

        Args:
            file_path: Path to JSON file to validate
            schema_name: Name of schema to validate against

        Returns:
            List of validation errors (empty if valid)
        """
        try:
            with open(file_path) as f:
                data = json.load(f)

            return self.validate_data(data, schema_name)

        except json.JSONDecodeError as e:
            return [f"Invalid JSON: {e}"]
        except Exception as e:
            return [f"Error reading file: {e}"]
