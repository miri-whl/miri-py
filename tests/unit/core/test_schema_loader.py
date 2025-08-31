"""
Unit tests for SchemaLoader class.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, mock_open

import pytest

from miri_py.core.schema_loader import SchemaLoader


class TestSchemaLoader:
    """Test cases for SchemaLoader."""

    def setup_method(self):
        """Set up test fixtures."""
        self.schema_loader = SchemaLoader()

    def test_schema_loader_initialization_default(self):
        """Test schema loader initialization with default schemas directory."""
        loader = SchemaLoader()
        assert loader.schemas_dir is not None
        assert "schemas" in str(loader.schemas_dir)

    def test_schema_loader_initialization_custom_dir(self):
        """Test schema loader initialization with custom schemas directory."""
        custom_dir = Path("/custom/schemas")
        loader = SchemaLoader(schemas_dir=custom_dir)
        assert loader.schemas_dir == custom_dir

    @patch("pathlib.Path.exists")
    def test_load_schema_file_not_found(self, mock_exists):
        """Test loading schema when file doesn't exist."""
        mock_exists.return_value = False
        
        result = self.schema_loader.load_schema("nonexistent.json")
        
        assert result is None

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='{"type": "object"}')
    def test_load_schema_success(self, mock_file, mock_exists):
        """Test successful schema loading."""
        mock_exists.return_value = True
        
        result = self.schema_loader.load_schema("test-schema.json")
        
        assert result == {"type": "object"}
        assert "test-schema.json" in self.schema_loader._schema_cache

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='{"type": "object"}')
    def test_load_schema_caching(self, mock_file, mock_exists):
        """Test that schemas are cached after first load."""
        mock_exists.return_value = True
        
        # Load schema twice
        result1 = self.schema_loader.load_schema("test-schema.json")
        result2 = self.schema_loader.load_schema("test-schema.json")
        
        assert result1 == result2
        # File should only be opened once due to caching
        assert mock_file.call_count == 1

    @patch("pathlib.Path.exists")
    @patch("builtins.open", side_effect=Exception("File read error"))
    def test_load_schema_file_error(self, mock_file, mock_exists):
        """Test schema loading when file read fails."""
        mock_exists.return_value = True
        
        result = self.schema_loader.load_schema("error-schema.json")
        
        assert result is None

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='invalid json')
    def test_load_schema_invalid_json(self, mock_file, mock_exists):
        """Test schema loading with invalid JSON."""
        mock_exists.return_value = True
        
        result = self.schema_loader.load_schema("invalid.json")
        
        assert result is None

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='"not an object"')
    def test_load_schema_not_dict(self, mock_file, mock_exists):
        """Test schema loading when JSON is not a dictionary."""
        mock_exists.return_value = True
        
        result = self.schema_loader.load_schema("string-schema.json")
        
        assert result is None

    def test_validate_data_no_jsonschema(self):
        """Test data validation when jsonschema is not available."""
        # Mock HAS_JSONSCHEMA to False
        with patch('miri_py.core.schema_loader.HAS_JSONSCHEMA', False):
            loader = SchemaLoader()
            errors = loader.validate_data({"test": "data"}, "test-schema.json")
            
            assert "jsonschema package not available" in errors[0]

    @patch('miri_py.core.schema_loader.HAS_JSONSCHEMA', True)
    @patch.object(SchemaLoader, 'load_schema')
    def test_validate_data_schema_not_found(self, mock_load_schema):
        """Test data validation when schema cannot be loaded."""
        mock_load_schema.return_value = None
        
        errors = self.schema_loader.validate_data({"test": "data"}, "missing-schema.json")
        
        assert "Schema missing-schema.json not found" in errors[0]

    @patch('miri_py.core.schema_loader.HAS_JSONSCHEMA', True)
    @patch('miri_py.core.schema_loader.jsonschema')
    @patch.object(SchemaLoader, 'load_schema')
    def test_validate_data_success(self, mock_load_schema, mock_jsonschema):
        """Test successful data validation."""
        mock_load_schema.return_value = {"type": "object"}
        mock_jsonschema.validate.return_value = None  # No validation errors
        
        errors = self.schema_loader.validate_data({"test": "data"}, "test-schema.json")
        
        assert len(errors) == 0

    @patch('miri_py.core.schema_loader.HAS_JSONSCHEMA', True)
    @patch('miri_py.core.schema_loader.jsonschema')
    @patch.object(SchemaLoader, 'load_schema')
    def test_validate_data_validation_error(self, mock_load_schema, mock_jsonschema):
        """Test data validation with validation errors."""
        mock_load_schema.return_value = {"type": "object"}
        
        # Create a proper ValidationError mock
        validation_error = Exception("Invalid data")
        mock_jsonschema.validate.side_effect = validation_error
        mock_jsonschema.ValidationError = Exception
        
        errors = self.schema_loader.validate_data({"test": "data"}, "test-schema.json")
        
        assert len(errors) == 1
        assert "Invalid data" in errors[0]

    @patch('miri_py.core.schema_loader.HAS_JSONSCHEMA', True)
    @patch('miri_py.core.schema_loader.jsonschema')
    @patch.object(SchemaLoader, 'load_schema')
    def test_validate_data_general_error(self, mock_load_schema, mock_jsonschema):
        """Test data validation with general error."""
        mock_load_schema.return_value = {"type": "object"}
        mock_jsonschema.validate.side_effect = Exception("General error")
        mock_jsonschema.ValidationError = type("ValidationError", (Exception,), {})
        
        errors = self.schema_loader.validate_data({"test": "data"}, "test-schema.json")
        
        assert len(errors) == 1
        assert "Validation error: General error" in errors[0]

    @patch("pathlib.Path.exists")
    def test_validate_file_not_found(self, mock_exists):
        """Test file validation when file doesn't exist."""
        mock_exists.return_value = False
        
        errors = self.schema_loader.validate_file(Path("missing.json"), "test-schema.json")
        
        assert "Error reading file:" in errors[0] and "missing.json" in errors[0]

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='{"valid": "json"}')
    @patch.object(SchemaLoader, 'validate_data')
    def test_validate_file_success(self, mock_validate_data, mock_file, mock_exists):
        """Test successful file validation."""
        mock_exists.return_value = True
        mock_validate_data.return_value = []  # No errors
        
        errors = self.schema_loader.validate_file(Path("test.json"), "test-schema.json")
        
        assert len(errors) == 0
        mock_validate_data.assert_called_once_with({"valid": "json"}, "test-schema.json")

    @patch("pathlib.Path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data='invalid json')
    def test_validate_file_invalid_json(self, mock_file, mock_exists):
        """Test file validation with invalid JSON."""
        mock_exists.return_value = True
        
        errors = self.schema_loader.validate_file(Path("invalid.json"), "test-schema.json")
        
        assert len(errors) == 1
        assert "Invalid JSON" in errors[0]

    @patch("pathlib.Path.exists")
    @patch("builtins.open", side_effect=Exception("File read error"))
    def test_validate_file_read_error(self, mock_file, mock_exists):
        """Test file validation when file read fails."""
        mock_exists.return_value = True
        
        errors = self.schema_loader.validate_file(Path("error.json"), "test-schema.json")
        
        assert len(errors) == 1
        assert "Error reading file" in errors[0]
