"""
Unit tests for ManifestBuilder class.
"""

import pytest

from miri_py.builders.manifest_builder import ManifestBuilder


class TestManifestBuilder:
    """Test cases for ManifestBuilder."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = ManifestBuilder()

    def test_manifest_builder_initialization(self):
        """Test manifest builder initialization."""
        assert self.builder is not None

    def test_build_manifest_basic(self):
        """Test basic manifest building."""
        package_info = {
            "name": "test-package",
            "version": "1.0.0",
            "description": "Test package"
        }
        
        api_index = {
            "test_function": {
                "name": "test_function",
                "type": "function",
                "parameters": [],
                "returns": "str"
            }
        }
        
        result = self.builder.build_manifest(
            package_info=package_info,
            api_index=api_index
        )
        
        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result
        assert "quick_reference" in result

    def test_build_manifest_with_complexity(self):
        """Test manifest building with complexity analysis."""
        package_info = {
            "name": "complex-package",
            "version": "2.0.0"
        }
        
        api_index = {
            "complex_function": {
                "name": "complex_function",
                "type": "function",
                "parameters": [
                    {"name": "param1", "type": "str"},
                    {"name": "param2", "type": "int"}
                ],
                "returns": "Dict[str, Any]"
            }
        }
        
        result = self.builder.build_manifest(
            package_info=package_info,
            api_index=api_index,
            include_complexity=True
        )
        
        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result

    def test_build_manifest_empty_api_index(self):
        """Test manifest building with empty API index."""
        package_info = {
            "name": "empty-package",
            "version": "1.0.0"
        }
        
        api_index = {}
        
        result = self.builder.build_manifest(
            package_info=package_info,
            api_index=api_index
        )
        
        assert isinstance(result, dict)
        assert "$schema" in result
        assert "api_index" in result
