"""
Unit tests for builder modules.
"""

from unittest.mock import Mock, patch

import pytest

from miri_py.builders.manifest_builder import ManifestBuilder
from miri_py.builders.patterns_builder import PatternsBuilder
from miri_py.builders.migration_builder import MigrationBuilder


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
            "TestClass": {
                "type": "class",
                "methods": {"__init__": {}, "test_method": {}}
            }
        }
        
        result = self.builder.build_manifest(
            package_info=package_info,
            api_index=api_index
        )
        
        assert "package_info" in result
        assert result["package_info"]["name"] == "test-package"
        assert "api_surface" in result

    def test_infer_package_name_from_api(self):
        """Test inferring package name from API index."""
        api_index = {
            "TestClass": {
                "file": "test_package/module.py"
            }
        }
        
        result = self.builder._infer_package_name(api_index)
        
        assert result == "test_package"

    def test_infer_package_name_no_files(self):
        """Test inferring package name when no files in API index."""
        api_index = {
            "TestClass": {}
        }
        
        result = self.builder._infer_package_name(api_index)
        
        assert result is None


class TestPatternsBuilder:
    """Test cases for PatternsBuilder."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = PatternsBuilder()

    def test_patterns_builder_initialization(self):
        """Test patterns builder initialization."""
        assert self.builder is not None

    def test_build_patterns_basic(self):
        """Test basic patterns building."""
        patterns = [
            {
                "name": "basic_usage",
                "description": "Basic usage pattern",
                "code": "import package\npackage.function()"
            }
        ]
        
        result = self.builder.build_patterns(patterns=patterns)
        
        assert "patterns" in result
        assert len(result["patterns"]) == 1
        assert result["patterns"][0]["name"] == "basic_usage"

    def test_build_patterns_empty(self):
        """Test building patterns with empty input."""
        result = self.builder.build_patterns(patterns=[])
        
        assert "patterns" in result
        assert len(result["patterns"]) == 0


class TestMigrationBuilder:
    """Test cases for MigrationBuilder."""

    def setup_method(self):
        """Set up test fixtures."""
        self.builder = MigrationBuilder()

    def test_migration_builder_initialization(self):
        """Test migration builder initialization."""
        assert self.builder is not None

    def test_build_migration_guide_basic(self):
        """Test basic migration guide building."""
        package_info = {
            "name": "test-package",
            "version": "2.0.0"
        }
        
        result = self.builder.build_migration_guide(
            package_info=package_info,
            breaking_changes=[],
            migration_steps=[]
        )
        
        assert "package_info" in result
        assert result["package_info"]["name"] == "test-package"
        assert "migration_guide" in result

    def test_build_migration_guide_with_changes(self):
        """Test migration guide with breaking changes."""
        package_info = {"name": "test-package", "version": "2.0.0"}
        breaking_changes = [
            {
                "type": "removed_function",
                "name": "old_function",
                "description": "Function was removed"
            }
        ]
        migration_steps = [
            {
                "step": 1,
                "description": "Replace old_function with new_function",
                "before": "old_function()",
                "after": "new_function()"
            }
        ]
        
        result = self.builder.build_migration_guide(
            package_info=package_info,
            breaking_changes=breaking_changes,
            migration_steps=migration_steps
        )
        
        assert len(result["migration_guide"]["breaking_changes"]) == 1
        assert len(result["migration_guide"]["migration_steps"]) == 1
