"""
Unit tests for enhanced SchemaLoader class.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from miri_py.core.models import ValidationResult
from miri_py.features.validate.engine.schema_loader import (
    JsonSchemaDocument,
    SchemaLoader,
)


class TestSchemaLoader:
    """Test cases for SchemaLoader."""

    def setup_method(self):
        """Set up test fixtures."""
        # Create a temporary directory for test schemas
        self.temp_dir = tempfile.mkdtemp()
        self.schema_loader = SchemaLoader(Path(self.temp_dir))

    def test_schema_loader_initialization_default(self):
        """Test SchemaLoader initialization with default schema directory."""
        loader = SchemaLoader()

        # Should use default schemas directory
        expected_path = (
            Path(__file__).parent.parent.parent.parent / "src" / "miri_py" / "schemas"
        )
        assert loader.schemas_dir == expected_path

    def test_schema_loader_initialization_custom_dir(self):
        """Test SchemaLoader initialization with custom schema directory."""
        custom_dir = Path("/custom/schemas")
        loader = SchemaLoader(custom_dir)

        assert loader.schemas_dir == custom_dir

    def test_get_available_schemas(self):
        """Test getting available schemas."""
        # Create some test schema files
        schema_dir = Path(self.temp_dir)
        (schema_dir / "test1.json").write_text('{"type": "object"}')
        (schema_dir / "test2.json").write_text('{"type": "string"}')
        (schema_dir / "not-json.txt").write_text("not a json file")

        schemas = self.schema_loader.get_available_schemas()

        assert "test1.json" in schemas
        assert "test2.json" in schemas
        assert "not-json.txt" not in schemas

    def test_resolve_schema_name(self):
        """Test schema name resolution."""
        assert (
            self.schema_loader.resolve_schema_name("manifest") == "sdk-manifest-v1.json"
        )
        assert (
            self.schema_loader.resolve_schema_name("patterns")
            == "usage-patterns-v1.json"
        )
        assert self.schema_loader.resolve_schema_name("custom.json") == "custom.json"

    def test_load_schema_success(self):
        """Test successful schema loading."""
        schema_content = {"type": "object", "properties": {"name": {"type": "string"}}}
        schema_path = Path(self.temp_dir) / "test-schema.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        result = self.schema_loader.load_schema("test-schema.json")

        assert result == schema_content

    def test_load_schema_file_not_found(self):
        """Test schema loading when file doesn't exist."""
        result = self.schema_loader.load_schema("missing-schema.json")

        assert result is None

    def test_load_schema_caching(self):
        """Test that schemas are cached after first load."""
        schema_content = {"type": "object"}
        schema_path = Path(self.temp_dir) / "cached-schema.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        # Load schema twice
        result1 = self.schema_loader.load_schema("cached-schema.json")
        result2 = self.schema_loader.load_schema("cached-schema.json")

        assert result1 == result2
        assert "cached-schema.json" in self.schema_loader._schema_cache

    def test_validate_data_no_jsonschema(self):
        """Test data validation when jsonschema is not available."""
        with patch(
            "miri_py.features.validate.engine.schema_loader.HAS_JSONSCHEMA", False
        ):
            loader = SchemaLoader()
            result = loader.validate_data({"test": "data"}, "test-schema.json")

            assert isinstance(result, ValidationResult)
            assert not result.is_compliant
            assert "jsonschema package not available" in result.errors[0]

    @patch.object(SchemaLoader, "get_validator")
    def test_validate_data_schema_not_found(self, mock_get_validator):
        """Test data validation when schema cannot be loaded."""
        mock_get_validator.return_value = None

        result = self.schema_loader.validate_data(
            {"test": "data"}, "missing-schema.json"
        )

        assert isinstance(result, ValidationResult)
        assert not result.is_compliant
        assert "missing-schema.json not found" in result.errors[0]

    @patch("miri_py.features.validate.engine.schema_loader.HAS_JSONSCHEMA", True)
    def test_validate_data_success(self):
        """Test successful data validation."""
        # Create a simple schema
        schema_content = {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        }
        schema_path = Path(self.temp_dir) / "test-schema.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        # Valid data
        data = {"name": "test"}
        result = self.schema_loader.validate_data(data, "test-schema.json")

        assert isinstance(result, ValidationResult)
        assert result.is_compliant
        assert len(result.errors) == 0

    @patch("miri_py.features.validate.engine.schema_loader.HAS_JSONSCHEMA", True)
    def test_validate_data_validation_error(self):
        """Test data validation with validation errors."""
        # Create a simple schema
        schema_content = {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        }
        schema_path = Path(self.temp_dir) / "test-schema.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        # Invalid data (missing required field)
        data = {"other": "value"}
        result = self.schema_loader.validate_data(data, "test-schema.json")

        assert isinstance(result, ValidationResult)
        assert not result.is_compliant
        assert len(result.errors) > 0

    def test_validate_file_not_found(self):
        """Test file validation when file doesn't exist."""
        missing_file = Path(self.temp_dir) / "missing.json"

        result = self.schema_loader.validate_file(missing_file, "test-schema.json")

        assert isinstance(result, ValidationResult)
        assert not result.is_compliant
        assert (
            "File not found" in result.errors[0] or "missing.json" in result.errors[0]
        )

    @patch("miri_py.features.validate.engine.schema_loader.HAS_JSONSCHEMA", True)
    def test_validate_file_success(self):
        """Test successful file validation."""
        # Create schema and data files
        schema_content = {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        }
        schema_path = Path(self.temp_dir) / "test-schema.json"
        data_path = Path(self.temp_dir) / "test-data.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        with open(data_path, "w") as f:
            json.dump({"name": "test"}, f)

        result = self.schema_loader.validate_file(data_path, "test-schema.json")

        assert isinstance(result, ValidationResult)
        assert result.is_compliant
        assert len(result.errors) == 0

    def test_validate_file_invalid_json(self):
        """Test file validation with invalid JSON."""
        invalid_json_file = Path(self.temp_dir) / "invalid.json"

        with open(invalid_json_file, "w") as f:
            f.write('{"invalid": json}')  # Invalid JSON

        result = self.schema_loader.validate_file(invalid_json_file, "test-schema.json")

        assert isinstance(result, ValidationResult)
        assert not result.is_compliant
        assert len(result.errors) > 0

    def test_get_schema_info(self):
        """Test getting schema information."""
        schema_content = {
            "$id": "https://example.com/schema-v1.json",
            "title": "Test Schema",
            "description": "A test schema",
            "type": "object",
            "required": ["name", "version"],
            "properties": {"name": {"type": "string"}, "version": {"type": "string"}},
        }
        schema_path = Path(self.temp_dir) / "test-schema.json"

        with open(schema_path, "w") as f:
            json.dump(schema_content, f)

        info = self.schema_loader.get_schema_info("test-schema.json")

        assert info is not None
        assert info.title == "Test Schema"
        assert info.description == "A test schema"
        assert "name" in info.required_fields
        assert "version" in info.required_fields
        assert "name" in info.properties
        assert "version" in info.properties

    def test_list_schemas(self):
        """Test listing all available schemas."""
        # Create multiple schema files
        schemas = [
            {"title": "Schema 1", "description": "First schema"},
            {"title": "Schema 2", "description": "Second schema"},
        ]

        for i, schema in enumerate(schemas):
            schema_path = Path(self.temp_dir) / f"schema{i+1}.json"
            with open(schema_path, "w") as f:
                json.dump(schema, f)

        schema_list = self.schema_loader.list_schemas()

        assert len(schema_list) == 2
        assert any(s.title == "Schema 1" for s in schema_list)
        assert any(s.title == "Schema 2" for s in schema_list)
        # `filename` used to be bolted on by mutating the returned
        # dict; it is a declared field now.
        assert {s.filename for s in schema_list} == {
            "schema1.json",
            "schema2.json",
        }


class TestASchemaOfAnotherShape:
    """A schema is written by hand, so any key may hold anything."""

    def test_a_collection_of_another_type_reads_as_empty(self) -> None:
        """`required` must be a list and `properties` an object."""
        info = JsonSchemaDocument.of({"required": "name", "properties": []}).summary()

        assert info.required_fields == ()
        assert info.properties == ()

    def test_names_and_titles_are_read_as_text(self) -> None:
        """A number is summarised by its text, and a null title is a missing one."""
        info = JsonSchemaDocument.of({"title": 3, "required": [1, None]}).summary()

        assert info.title == "3"
        assert info.required_fields == ("1", "None")
        assert JsonSchemaDocument.of({"title": None}).summary().title == "Unknown"

    def test_a_schema_that_is_not_an_object_does_not_load(self, tmp_path: Path) -> None:
        """The loader answers None instead of passing the list on.

        Args:
            tmp_path: Where the schema file goes.
        """
        (tmp_path / "list.json").write_text("[]")

        assert SchemaLoader(tmp_path).load_schema("list.json") is None
