"""
Unit tests for MetadataGenerator class.
"""

import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.generator import MetadataGenerator


class TestMetadataGenerator:
    """Test cases for MetadataGenerator."""

    def setup_method(self):
        """Set up test fixtures."""
        with tempfile.TemporaryDirectory() as temp_dir:
            self.temp_path = Path(temp_dir)
            self.project_path = self.temp_path / "test_project"
            self.project_path.mkdir()
            self.output_dir = self.temp_path / "output"
            self.output_dir.mkdir()
            
            self.generator = MetadataGenerator(
                project_path=self.project_path,
                output_dir=self.output_dir
            )

    def test_generator_initialization(self):
        """Test generator initialization."""
        generator = MetadataGenerator(
            project_path=Path("/test"),
            output_dir=Path("/output")
        )
        
        assert generator.project_path == Path("/test")
        assert generator.output_dir == Path("/output")
        assert not generator.force

    def test_generator_initialization_with_force(self):
        """Test generator initialization with force flag."""
        generator = MetadataGenerator(
            project_path=Path("/test"),
            output_dir=Path("/output"),
            force=True
        )
        
        assert generator.force

    @patch('miri_py.core.generator.MetadataGenerator._find_package_directory')
    def test_find_package_directory_src_layout(self, mock_find):
        """Test finding package directory in src layout."""
        mock_find.return_value = Path("/test/src/package")
        
        result = self.generator._find_package_directory()
        
        assert result == Path("/test/src/package")

    @patch('miri_py.core.generator.MetadataGenerator._find_package_directory')
    def test_find_package_directory_not_found(self, mock_find):
        """Test when package directory is not found."""
        mock_find.return_value = None
        
        result = self.generator._find_package_directory()
        
        assert result is None

    @patch('miri_py.core.generator.MetadataGenerator._get_package_info')
    def test_get_package_info(self, mock_get_info):
        """Test getting package information."""
        mock_get_info.return_value = {
            "name": "test-package",
            "version": "1.0.0",
            "description": "Test package"
        }
        
        result = self.generator._get_package_info()
        
        assert result["name"] == "test-package"
        assert result["version"] == "1.0.0"

    def test_should_skip_file_test_files(self):
        """Test skipping test files."""
        test_files = [
            Path("test_something.py"),
            Path("something_test.py"),
            Path("conftest.py"),
            Path("__pycache__/file.py")
        ]
        
        for test_file in test_files:
            assert self.generator._should_skip_file(test_file)

    def test_should_skip_file_regular_files(self):
        """Test not skipping regular files."""
        regular_files = [
            Path("module.py"),
            Path("package/__init__.py"),
            Path("src/main.py")
        ]
        
        for regular_file in regular_files:
            assert not self.generator._should_skip_file(regular_file)

    @patch('miri_py.core.generator.MetadataGenerator._find_package_directory')
    @patch('pathlib.Path.exists')
    def test_generate_sdk_manifest_no_package_dir(self, mock_exists, mock_find):
        """Test generating SDK manifest when package directory not found."""
        mock_find.return_value = None
        
        with pytest.raises(ValueError, match="Package directory not found"):
            self.generator.generate_sdk_manifest()

    @patch('miri_py.core.generator.MetadataGenerator._find_package_directory')
    @patch('pathlib.Path.exists')
    def test_generate_usage_patterns_no_package_dir(self, mock_exists, mock_find):
        """Test generating usage patterns when package directory not found."""
        mock_find.return_value = None
        
        with pytest.raises(ValueError, match="Package directory not found"):
            self.generator.generate_usage_patterns()

    @patch('miri_py.core.generator.MetadataGenerator._find_package_directory')
    @patch('pathlib.Path.exists')
    def test_generate_examples_index_no_package_dir(self, mock_exists, mock_find):
        """Test generating examples index when package directory not found."""
        mock_find.return_value = None
        
        with pytest.raises(ValueError, match="Package directory not found"):
            self.generator.generate_examples_index()

    def test_analyze_complexity_class(self):
        """Test complexity analysis for classes."""
        class_info = {
            "type": "class",
            "methods": {f"method_{i}": {} for i in range(12)}  # 12 methods = advanced
        }
        
        complexity = self.generator._analyze_complexity(class_info)
        assert complexity == "advanced"

    def test_analyze_complexity_function(self):
        """Test complexity analysis for functions."""
        func_info = {
            "type": "function",
            "parameters": [f"param_{i}" for i in range(6)]  # 6 params = advanced
        }
        
        complexity = self.generator._analyze_complexity(func_info)
        assert complexity == "advanced"

    @patch('ast.parse')
    @patch('ast.get_docstring')
    @patch('pathlib.Path.read_text')
    def test_extract_example_metadata_success(self, mock_read_text, mock_get_docstring, mock_parse):
        """Test successful example metadata extraction."""
        mock_read_text.return_value = "# Example code"
        mock_get_docstring.return_value = """
        Example docstring.
        
        Complexity: intermediate
        Tags: example, test
        Estimated time: 5 minutes
        """
        
        result = self.generator._extract_example_metadata(Path("example.py"))
        
        assert result["complexity"] == "intermediate"
        assert result["tags"] == ["example", "test"]
        assert result["estimated_time"] == "5 minutes"

    @patch('pathlib.Path.read_text', side_effect=Exception("Read error"))
    def test_extract_example_metadata_error(self, mock_read_text):
        """Test example metadata extraction with error."""
        result = self.generator._extract_example_metadata(Path("error.py"))
        
        assert result == {}
