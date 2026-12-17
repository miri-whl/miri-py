"""
Unit tests for MigrationBuilder class.
"""

from miri_py.features.generate.engine.builders.migration_builder import (
    ChangeSets,
    MigrationBuilder,
)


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
            from_version="1.0.0", to_version="1.1.0", changes=changes
        )

        assert "$schema" in result
        assert "from_version" in result
        assert "to_version" in result
        assert result["from_version"] == "1.0.0"
        assert result["to_version"] == "1.1.0"
        assert result["breaking_changes"] == []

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
                "new_features": [
                    {
                        "type": "added_function",
                        "name": "new_function",
                        "description": "New function added",
                    }
                ],
                "deprecations": [],
            }
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="2.0.0", changes=changes
        )

        assert len(result["breaking_changes"]) == 1
        assert len(result["new_features"]) == 1
        assert result["breaking_changes"][0]["type"] == "removed_function"
        assert result["migration_type"] == "major"

    def test_build_migration_guide_complex(self):
        """Test migration guide with complex changes."""
        changes = ChangeSets.model_validate(
            {
                "breaking_changes": [
                    {
                        "type": "changed_signature",
                        "name": "process_data",
                        "description": "Function signature changed",
                    },
                    {
                        "type": "removed_class",
                        "name": "OldProcessor",
                        "description": "Class was removed and replaced",
                    },
                ],
                "new_features": [
                    {
                        "type": "added_class",
                        "name": "NewProcessor",
                        "description": "New processor class",
                    }
                ],
                "deprecations": [
                    {
                        "type": "deprecated_method",
                        "name": "legacy_method",
                        "description": "Method is deprecated",
                    }
                ],
            }
        )

        result = self.builder.build_migration_guide(
            from_version="1.5.0", to_version="2.0.0", changes=changes
        )

        assert len(result["breaking_changes"]) == 2
        assert len(result["new_features"]) == 1
        assert len(result["deprecations"]) == 1

        # Check summary
        summary = result["summary"]
        assert summary["breaking_changes"] == 2
        assert summary["new_features"] == 1
        assert summary["deprecations"] == 1

    def test_build_migration_guide_with_metadata(self):
        """Test migration guide with additional metadata."""
        # The shape here is `migration-guide-v1.json`'s, not invented.
        # It used to be `{"type", "name", "description"}` for a breaking
        # change — none of which that schema defines — and `dependencies`
        # as a flat list where the schema says an object of three arrays.
        # The dict-typed fields accepted both, so this test built a
        # schema-invalid document and passed.
        changes = ChangeSets.model_validate(
            {
                "breaking_changes": [
                    {
                        "id": "authenticate_signature",
                        "severity": "high",
                        "component": "authenticate",
                        "change": "Authentication method changed",
                        "old_code": "authenticate(user, password)",
                        "new_code": "authenticate(credentials)",
                    }
                ],
                "new_features": [],
                "deprecations": [],
                "compatibility": {
                    "python_versions": ["3.8+"],
                    "dependencies": {"updated": ["requests>=2.28.0"]},
                },
            }
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="1.1.0", changes=changes
        )

        assert "compatibility" in result
        assert result["compatibility"]["python_versions"] == ["3.8+"]
        assert result["compatibility"]["dependencies"] == {
            "updated": ["requests>=2.28.0"]
        }

    def test_build_migration_guide_empty_inputs(self):
        """Test migration guide with empty inputs."""
        changes = ChangeSets.model_validate({})

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="1.0.1", changes=changes
        )

        assert result["breaking_changes"] == []
        assert result["new_features"] == []
        assert result["deprecations"] == []
        assert "summary" in result

    def test_build_migration_guide_schema_validation(self):
        """Test that migration guide includes proper schema reference."""
        changes = ChangeSets.model_validate(
            {"breaking_changes": [], "new_features": [], "deprecations": []}
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="1.1.0", changes=changes
        )

        assert "$schema" in result
        assert "migration-guide" in result["$schema"]
        assert result["$schema"].startswith("https://miri-whl.github.io/schemas/")

    def test_build_migration_guide_summary_generation(self):
        """Test that migration guide generates appropriate summary."""
        changes = ChangeSets.model_validate(
            {
                "breaking_changes": [
                    {"type": "removed_function", "name": "func1"},
                    {"type": "changed_signature", "name": "func2"},
                ],
                "new_features": [{"type": "added_function", "name": "func3"}],
                "deprecations": [{"type": "deprecated_method", "name": "old_method"}],
            }
        )

        result = self.builder.build_migration_guide(
            from_version="1.0.0", to_version="2.0.0", changes=changes
        )

        summary = result["summary"]
        assert summary["breaking_changes"] == 2
        assert summary["new_features"] == 1
        assert summary["deprecations"] == 1
        # No synthetic estimates: the summary carries only derived counts.
        assert "estimated_migration_time" not in summary

    def test_determine_migration_type(self):
        """Test migration type determination."""
        changes = ChangeSets.model_validate({})

        # Test major version change
        result = self.builder.build_migration_guide("1.0.0", "2.0.0", changes)
        assert result["migration_type"] == "major"

        # Test minor version change
        result = self.builder.build_migration_guide("1.0.0", "1.1.0", changes)
        assert result["migration_type"] == "minor"

        # Test patch version change
        result = self.builder.build_migration_guide("1.0.0", "1.0.1", changes)
        assert result["migration_type"] == "patch"
