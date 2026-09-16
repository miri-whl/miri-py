"""
Unit tests for builder modules.
"""

from miri_py.builders.manifest_builder import ManifestBuilder
from miri_py.builders.migration_builder import ChangeSets, MigrationBuilder
from miri_py.builders.patterns_builder import PatternsBuilder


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
            "description": "Test package",
        }
        api_index = {
            "TestClass": {
                "type": "class",
                "methods": {"__init__": {}, "test_method": {}},
            }
        }

        result = self.builder.build_manifest(
            package_info=package_info, api_index=api_index
        )

        assert "api_index" in result
        assert "quick_reference" in result
        # Without source evidence the error_handling and configuration
        # sections are omitted entirely rather than fabricated.
        assert "error_handling" not in result
        assert "configuration" not in result

    def test_infer_package_name_from_api(self):
        """Test inferring package name from API index."""
        from miri_py.core.api_index import parse_api_index

        api_index = parse_api_index(
            {"TestClass": {"type": "class", "file": "test_package/module.py"}}
        )

        result = self.builder._infer_package_name(api_index)

        assert result == "test_package"

    def test_infer_package_name_no_files(self):
        """Test inferring package name when no files in API index."""
        from miri_py.core.api_index import parse_api_index

        api_index = parse_api_index({"TestClass": {"type": "class"}})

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
                "id": "basic_usage",
                "name": "basic_usage",
                "description": "Basic usage pattern",
                "code": "import package\npackage.function()",
                "category": "getting-started",
                "complexity": "beginner",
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
        changes = ChangeSets.model_validate(
            {"breaking_changes": [], "new_features": [], "deprecations": []}
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="2.0.0", changes=changes
        )

        assert "from_version" in result
        assert result["from_version"] == "1.0.0"
        assert "to_version" in result
        assert result["to_version"] == "2.0.0"

    def test_build_migration_guide_with_changes(self):
        """Test migration guide with breaking changes."""
        changes = ChangeSets.model_validate(
            {
                "breaking_changes": [
                    {
                        "type": "removed_function",
                        "name": "old_function",
                        "description": "Function was removed",
                    }
                ],
                "new_features": [],
                "deprecations": [],
            }
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="2.0.0", changes=changes
        )

        assert len(result["breaking_changes"]) == 1
