"""
Unit tests for builder modules.
"""

from miri_py.features.generate.engine.builders.manifest_builder import ManifestBuilder
from miri_py.features.generate.engine.builders.migration_builder import (
    ChangeSets,
    MigrationBuilder,
)
from miri_py.features.generate.engine.builders.patterns_builder import PatternsBuilder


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

    def test_module_of_maps_a_package_relative_file(self):
        """The import line names the module the class was analyzed in.

        `_infer_package_name` guessed the package from `file.split`[0]
        and shipped `from _version.py import WheelContext` — a lie the
        standard now fails at MIRI-PY-007 T1. The import name arrives
        from the generator's resolved package directory instead, and
        this helper turns the analyzed file into the dotted module.
        """
        module = self.builder._module_of("pkg", "linter/context.py")
        assert module == "pkg.linter.context"

    def test_module_of_strips_init_and_refuses_non_python(self):
        """A package __init__ maps to the package; data files map to nothing."""
        assert self.builder._module_of("pkg", "sub/__init__.py") == "pkg.sub"
        assert self.builder._module_of("pkg", "__init__.py") == "pkg"
        assert self.builder._module_of("pkg", "data.json") == ""

    def test_quick_reference_claims_are_true_of_the_index(self):
        """primary_classes and key_methods name api_index keys; imports
        are rooted at the given name; no import name, no imports —
        absence over invention."""
        from miri_py.features.generate.engine.api_index import parse_api_index

        api_index = parse_api_index(
            {
                "Client": {
                    "type": "class",
                    "file": "core.py",
                    "methods": {"fetch": {}, "close": {}},
                },
                "build_thing": {"type": "function", "file": "core.py"},
            }
        )
        reference = self.builder._build_quick_reference(api_index, "pkg", "")
        assert reference.primary_classes == ["Client"]
        assert reference.key_methods == ["build_thing"]
        assert reference.common_imports == ["from pkg.core import Client"]

        anonymous = self.builder._build_quick_reference(api_index, "", "")
        assert anonymous.common_imports == []

    def test_workflow_is_lifted_from_the_quickstart_or_absent(self):
        """typical_workflow is real quickstart statements, never
        boilerplate; no quickstart means no workflow."""
        from miri_py.features.generate.engine.builders.manifest_builder import (
            _workflow_from_quickstart,
        )

        source = (
            "import pkg\n"
            "def main():\n"
            "    client = pkg.Client()\n"
            "    result = client.fetch()\n"
            "    return 0\n"
        )
        lines = _workflow_from_quickstart(source)
        assert lines == [
            "import pkg",
            "client = pkg.Client()",
            "result = client.fetch()",
        ]
        assert _workflow_from_quickstart("") == []
        assert _workflow_from_quickstart("def broken(:") == []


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
