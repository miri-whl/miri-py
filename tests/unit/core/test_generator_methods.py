"""
Unit tests for MetadataGenerator individual generation methods.

Tests the actual implementation of generate_sdk_manifest, generate_usage_patterns,
and generate_examples_index methods that were recently fixed.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from miri_py.core.generator import MetadataGenerator


class TestMetadataGeneratorMethods:
    """Test cases for individual MetadataGenerator methods."""

    def setup_method(self):
        """Set up test fixtures."""
        # Create a temporary directory for testing
        self.temp_dir = Path(tempfile.mkdtemp())
        self.project_path = self.temp_dir / "test_project"
        self.project_path.mkdir()

        # Create a fake package structure
        self.package_dir = self.project_path / "src" / "test_package"
        self.package_dir.mkdir(parents=True)

        # Create some Python files
        (self.package_dir / "__init__.py").write_text('"""Test package."""')
        (self.package_dir / "module.py").write_text(
            '''
"""Test module."""

class TestClass:
    """A test class."""

    def test_method(self, param: str) -> str:
        """A test method."""
        return param

def test_function(x: int) -> int:
    """A test function."""
    return x * 2
'''
        )

        # Create pyproject.toml for package info
        (self.project_path / "pyproject.toml").write_text(
            """
[project]
name = "test-package"
version = "1.0.0"
description = "A test package"
"""
        )

    def teardown_method(self):
        """Clean up test fixtures."""
        import shutil

        shutil.rmtree(self.temp_dir)

    def test_generate_sdk_manifest_creates_directory(self):
        """Test that generate_sdk_manifest creates the output directory."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            # Output directory should not exist initially
            assert not output_dir.exists()

            # Generate SDK manifest
            generator.generate_sdk_manifest(include_complexity=False)

            # Output directory should now exist
            assert output_dir.exists()

            # Manifest file should exist
            manifest_path = output_dir / "sdk-manifest.json"
            assert manifest_path.exists()

    def test_generate_sdk_manifest_content(self):
        """Test the content of generated SDK manifest."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            generator.generate_sdk_manifest(include_complexity=False)

            # Read and validate manifest content
            manifest_path = output_dir / "sdk-manifest.json"
            with open(manifest_path) as f:
                manifest = json.load(f)

            # Check required fields
            assert "$schema" in manifest
            assert "sdk_version" in manifest
            assert "generated_at" in manifest
            assert "miri_version" in manifest
            assert "api_index" in manifest

            # Check that our test class and function are in the API index
            api_index = manifest["api_index"]
            assert "TestClass" in api_index
            assert "test_function" in api_index

            # Validate class structure
            test_class = api_index["TestClass"]
            assert test_class["type"] == "class"
            assert "methods" in test_class
            assert "test_method" in test_class["methods"]

    def test_generate_sdk_manifest_force_overwrite(self):
        """Test that force=True overwrites existing manifest."""
        output_dir = self.temp_dir / "output"
        output_dir.mkdir()
        manifest_path = output_dir / "sdk-manifest.json"

        # Create existing manifest
        manifest_path.write_text('{"old": "manifest"}')
        old_content = manifest_path.read_text()

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            generator.generate_sdk_manifest(include_complexity=False)

            # Content should be different (overwritten)
            new_content = manifest_path.read_text()
            assert new_content != old_content

            # Should be valid JSON with expected structure
            manifest = json.loads(new_content)
            assert "$schema" in manifest

    def test_generate_sdk_manifest_no_force_no_overwrite(self):
        """Test that force=False does not overwrite existing manifest."""
        output_dir = self.temp_dir / "output"
        output_dir.mkdir()
        manifest_path = output_dir / "sdk-manifest.json"

        # Create existing manifest
        original_content = '{"old": "manifest"}'
        manifest_path.write_text(original_content)

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path,
                output_dir=output_dir,
                force=False,  # Don't overwrite
            )

            generator.generate_sdk_manifest(include_complexity=False)

            # Content should be unchanged
            assert manifest_path.read_text() == original_content

    def test_generate_usage_patterns_creates_directory(self):
        """Test that generate_usage_patterns creates the output directory."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            # Output directory should not exist initially
            assert not output_dir.exists()

            # Generate usage patterns
            generator.generate_usage_patterns(include_complexity=False)

            # Output directory should now exist
            assert output_dir.exists()

            # Patterns file should exist
            patterns_path = output_dir / "usage-patterns.json"
            assert patterns_path.exists()

    def test_generate_usage_patterns_content(self):
        """Test the content of generated usage patterns."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            generator.generate_usage_patterns(include_complexity=False)

            # Read and validate patterns content
            patterns_path = output_dir / "usage-patterns.json"
            with open(patterns_path) as f:
                patterns = json.load(f)

            # Check required fields
            assert "$schema" in patterns
            assert "version" in patterns
            assert "generated_at" in patterns
            assert "patterns" in patterns
            assert "categories" in patterns

            # Patterns should be a list (might be empty if no examples)
            assert isinstance(patterns["patterns"], list)

            # Categories derive only from the patterns' own category
            # labels — no default categories are invented for empty input.
            categories = patterns["categories"]
            declared = {p.get("category", "general") for p in patterns["patterns"]}
            assert set(categories) == (declared if patterns["patterns"] else set())

    def test_generate_examples_index_creates_directory(self):
        """Test that generate_examples_index creates the output directory."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            # Output directory should not exist initially
            assert not output_dir.exists()

            # Generate examples index (will handle missing examples directory gracefully)
            generator.generate_examples_index()

            # Output directory should now exist
            assert output_dir.exists()

            # Examples index file should exist
            index_path = output_dir / "examples-index.json"
            assert index_path.exists()

    def test_generate_examples_index_no_examples_directory(self):
        """Test generate_examples_index when no examples directory exists."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            generator.generate_examples_index()

            # Read and validate index content
            index_path = output_dir / "examples-index.json"
            with open(index_path) as f:
                index = json.load(f)

            # Should have basic structure even without examples
            assert "$schema" in index
            assert "version" in index
            assert "generated_at" in index
            assert "examples" in index

            # Examples should be empty list
            assert index["examples"] == []

    def test_generate_examples_index_with_examples_directory(self):
        """Test generate_examples_index with examples directory."""
        output_dir = self.temp_dir / "output"

        # Create examples directory with a sample file
        examples_dir = self.package_dir / "examples"
        examples_dir.mkdir()
        (examples_dir / "basic_usage.py").write_text(
            '''
"""Basic usage example."""

from test_package import TestClass

def main():
    """Example usage."""
    obj = TestClass()
    result = obj.test_method("hello")
    print(result)

if __name__ == "__main__":
    main()
'''
        )

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            generator.generate_examples_index()

            # Read and validate index content
            index_path = output_dir / "examples-index.json"
            with open(index_path) as f:
                index = json.load(f)

            # Should have examples from the directory
            assert len(index["examples"]) > 0

    def test_generate_all_methods_work_together(self):
        """Test that all generation methods work together."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            # Generate all metadata
            result = generator.generate_all_metadata(include_complexity=False)

            # Check that all methods succeeded (or failed gracefully)
            assert isinstance(result, dict)
            assert "sdk-manifest.json" in result
            assert "usage-patterns.json" in result
            assert "examples-index.json" in result

            # All files should exist
            assert (output_dir / "sdk-manifest.json").exists()
            assert (output_dir / "usage-patterns.json").exists()
            assert (output_dir / "examples-index.json").exists()

            # All files should contain valid JSON
            for filename in [
                "sdk-manifest.json",
                "usage-patterns.json",
                "examples-index.json",
            ]:
                with open(output_dir / filename) as f:
                    data = json.load(f)  # Should not raise exception
                    assert isinstance(data, dict)
                    assert "$schema" in data or "version" in data  # Basic validation

    @patch("builtins.print")
    def test_error_handling_in_generation_methods(self, mock_print):
        """Test error handling in generation methods."""
        output_dir = self.temp_dir / "output"

        with patch.object(MetadataGenerator, "_find_package_directory") as mock_find:
            mock_find.return_value = self.package_dir

            generator = MetadataGenerator(
                project_path=self.project_path, output_dir=output_dir, force=True
            )

            # Mock a file operation to fail
            with patch("builtins.open", side_effect=PermissionError("Access denied")):
                # This should not raise an exception but should print an error
                result = generator.generate_all_metadata()

                # All operations should fail but return False
                assert result["sdk-manifest.json"] == False
                assert result["usage-patterns.json"] == False
                assert result["examples-index.json"] == False
