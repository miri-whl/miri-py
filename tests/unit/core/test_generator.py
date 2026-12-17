"""
Unit tests for MetadataGenerator class.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from miri_py.features.generate.engine.generation import (
    AnalyzedDefinition,
    read_package_info,
)
from miri_py.features.generate.engine.generator import MetadataGenerator


class TestMetadataGenerator:
    """Test cases for MetadataGenerator."""

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_generator_initialization(self, mock_find_package):
        """Test generator initialization."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=Path("/output")
        )

        assert generator.project_path == Path("/test")

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_find_package_directory_src_layout(self, mock_find, tmp_path):
        """Test finding package directory in src layout."""
        mock_find.return_value = Path("/test/src/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        assert generator.package_dir == Path("/test/src/package")

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_should_skip_file_test_files(self, mock_find_package, tmp_path):
        """Test skipping test files."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        test_files = [
            Path("test_something.py"),
            Path("something_test.py"),
            Path("conftest.py"),
            Path("__pycache__/file.py"),
        ]

        for test_file in test_files:
            assert generator.sources.is_non_source(test_file)

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_should_skip_file_regular_files(self, mock_find_package, tmp_path):
        """Test not skipping regular files."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        regular_files = [
            Path("module.py"),
            Path("package/__init__.py"),
            Path("src/main.py"),
        ]

        for regular_file in regular_files:
            assert not generator.sources.is_non_source(regular_file)

    def test_get_package_info(self, tmp_path):
        """Package identity comes from the project's own pyproject.

        This test used to patch the method it was testing and then assert
        the double returned what it had been told — it passed whatever
        the reader did. Now that reading identity is a function of two
        paths rather than a method on the generator, it can be called
        against a real project instead.
        """
        project = tmp_path / "demo"
        (project / "demopkg").mkdir(parents=True)
        (project / "demopkg" / "__init__.py").write_text("")
        (project / "pyproject.toml").write_text(
            '[project]\nname = "test-package"\nversion = "1.0.0"\n'
            'description = "Test package"\n'
        )

        result = read_package_info(project / "demopkg", project)

        assert result.name == "test-package"
        assert result.version == "1.0.0"
        assert result.description == "Test package"

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_analyze_complexity_class(self, mock_find_package, tmp_path):
        """Test complexity analysis for classes."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        from miri_py.features.generate.engine.api_index import ApiComponentType

        class_info = {
            "methods": {f"method_{i}": {} for i in range(12)},  # 12 methods = advanced
        }

        complexity = generator.entries.complexity_of(
            AnalyzedDefinition.of(class_info), ApiComponentType.CLASS
        )
        assert complexity == "advanced"

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_analyze_complexity_function(self, mock_find_package, tmp_path):
        """Test complexity analysis for functions."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        from miri_py.features.generate.engine.api_index import ApiComponentType

        # Real parameter entries, not bare strings. The old signature
        # took `dict[str, Any]`, so six strings passed for six
        # parameters; `AnalyzedDefinition` types them and they no longer
        # do. Six of them still means "advanced".
        func_info = {
            "parameters": [
                {"name": f"param_{i}", "kind": "positional", "position": i}
                for i in range(6)
            ],
        }

        complexity = generator.entries.complexity_of(
            AnalyzedDefinition.of(func_info), ApiComponentType.FUNCTION
        )
        assert complexity == "advanced"

    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    def test_generate_all_no_package_dir(self, mock_find_package):
        """Test generate_all when package directory not found."""
        mock_find_package.return_value = None

        with pytest.raises(ValueError, match="Could not find package directory"):
            MetadataGenerator(project_path=Path("/test"))

    @patch("pathlib.Path.mkdir")
    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator.generate_sdk_manifest"
    )
    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator.generate_usage_patterns"
    )
    def test_generate_all_success(
        self,
        mock_patterns,
        mock_manifest,
        mock_find_package,
        mock_mkdir,
        tmp_path,
    ):
        """Test successful generate_all."""
        mock_find_package.return_value = Path("/fake/package")
        mock_manifest.return_value = {"name": "test"}
        mock_patterns.return_value = {"patterns": []}

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )
        result = generator.generate_all_metadata()

        assert isinstance(result, dict)  # Method returns dict with results
        mock_manifest.assert_called_once()
        mock_patterns.assert_called_once()

    @patch("pathlib.Path.mkdir")
    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator._find_package_directory"
    )
    @patch(
        "miri_py.features.generate.engine.generator.MetadataGenerator.generate_sdk_manifest"
    )
    def test_generate_all_with_error(
        self, mock_manifest, mock_find_package, mock_mkdir, tmp_path
    ):
        """Test generate_all with error."""
        mock_find_package.return_value = Path("/fake/package")
        mock_manifest.side_effect = Exception("Generation failed")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        # The method catches exceptions and continues, returning results
        result = generator.generate_all_metadata()
        assert isinstance(result, dict)
        # Should still call the method that fails
        mock_manifest.assert_called_once()


class TestHonestGeneration:
    """The generated README and API graph report only real facts."""

    def _make_project(self, tmp_path):
        """A minimal src-layout project with one class hierarchy."""
        pkg = tmp_path / "src" / "demo_pkg"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text('"""Demo."""\n')
        (pkg / "api.py").write_text(
            '"""API module."""\n\n\n'
            "class Base:\n"
            '    """Base."""\n\n\n'
            "class Client(Base):\n"
            '    """Client."""\n\n'
            "    def clone(self) -> 'Base':\n"
            '        """Clone."""\n'
            "        return Base()\n\n\n"
            "def make_client() -> 'Client':\n"
            '    """Factory."""\n'
            "    return Client()\n"
        )
        (tmp_path / "pyproject.toml").write_text(
            '[project]\nname = "demo-pkg"\nversion = "1.0.0"\n'
        )
        return tmp_path

    def test_api_graph_has_real_nodes_and_edges(self, tmp_path):
        """generate_api_graph derives nodes/edges from the source."""
        import json

        project = self._make_project(tmp_path)
        output = tmp_path / "out"
        generator = MetadataGenerator(project_path=project, output_dir=output)
        generator.generate_api_graph()

        graph = json.loads((output / "api-graph.json").read_text())
        assert graph["nodes"]["Client"] == {"type": "class"}
        assert graph["nodes"]["make_client"] == {"type": "function"}
        assert {
            "from": "Client",
            "to": "Base",
            "relationship": "extends",
        } in graph["edges"]

    def test_agent_readme_documents_only_real_structures(self, tmp_path):
        """The README names the real layout and makes no invented claims."""
        project = self._make_project(tmp_path)
        output = tmp_path / "out"
        generator = MetadataGenerator(project_path=project, output_dir=output)
        generator.generate_sdk_manifest()
        generator.generate_agent_readme()

        readme = (output / "README.md").read_text()
        assert "agent-metadata" in readme
        assert "miri-metadata" not in readme
        # Real quick_reference keys, not the fictional ones.
        assert "primary_classes" in readme
        assert "most_used" not in readme
        # No unconditional capability claims, no embedded agent prompt.
        assert "Complete API reference" not in readme
        assert "Comprehensive" not in readme
        assert "Quick Start Prompt" not in readme

    def test_agent_readme_inventories_only_existing_files(self, tmp_path):
        """Files absent from disk do not appear in the README inventory."""
        project = self._make_project(tmp_path)
        output = tmp_path / "out"
        generator = MetadataGenerator(project_path=project, output_dir=output)
        generator.generate_sdk_manifest()
        generator.generate_agent_readme()

        readme = (output / "README.md").read_text()
        assert "`sdk-manifest.json`" in readme
        assert "`usage-patterns.json`" not in readme
        assert "`migration-guide.json`" not in readme
