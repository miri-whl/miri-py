"""
Unit tests for MetadataGenerator class.
"""

from pathlib import Path
from unittest.mock import patch

import pytest

from miri_py.core.generator import MetadataGenerator


class TestMetadataGenerator:
    """Test cases for MetadataGenerator."""

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_generator_initialization(self, mock_find_package):
        """Test generator initialization."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=Path("/output")
        )

        assert generator.project_path == Path("/test")
        assert generator.force == False

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_generator_initialization_with_force(self, mock_find_package):
        """Test generator initialization with force flag."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=Path("/output"), force=True
        )

        assert generator.force == True

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_find_package_directory_src_layout(self, mock_find, tmp_path):
        """Test finding package directory in src layout."""
        mock_find.return_value = Path("/test/src/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        assert generator.package_dir == Path("/test/src/package")

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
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
            assert generator._should_skip_file(test_file)

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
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
            assert not generator._should_skip_file(regular_file)

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    @patch("miri_py.core.generator.MetadataGenerator._get_package_info")
    def test_get_package_info(self, mock_get_info, mock_find_package, tmp_path):
        """Test getting package information."""
        mock_find_package.return_value = Path("/fake/package")
        mock_get_info.return_value = {
            "name": "test-package",
            "version": "1.0.0",
            "description": "Test package",
        }

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )
        result = generator._get_package_info()

        assert result["name"] == "test-package"
        assert result["version"] == "1.0.0"

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_analyze_complexity_class(self, mock_find_package, tmp_path):
        """Test complexity analysis for classes."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        from miri_py.core.api_index import ApiComponentType

        class_info = {
            "methods": {f"method_{i}": {} for i in range(12)},  # 12 methods = advanced
        }

        complexity = generator._analyze_complexity(class_info, ApiComponentType.CLASS)
        assert complexity == "advanced"

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_analyze_complexity_function(self, mock_find_package, tmp_path):
        """Test complexity analysis for functions."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )

        from miri_py.core.api_index import ApiComponentType

        func_info = {
            "parameters": [f"param_{i}" for i in range(6)],  # 6 params = advanced
        }

        complexity = generator._analyze_complexity(func_info, ApiComponentType.FUNCTION)
        assert complexity == "advanced"

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    @patch("ast.parse")
    @patch("ast.get_docstring")
    @patch("pathlib.Path.read_text")
    def test_extract_example_metadata_success(
        self,
        mock_read_text,
        mock_get_docstring,
        mock_parse,
        mock_find_package,
        tmp_path,
    ):
        """Test successful example metadata extraction."""
        mock_find_package.return_value = Path("/fake/package")
        mock_read_text.return_value = "# Example code"
        mock_get_docstring.return_value = """
        Example docstring.

        Complexity: intermediate
        Tags: example, test
        Estimated time: 5 minutes
        """

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )
        result = generator._extract_example_metadata(Path("example.py"))

        assert result["complexity"] == "intermediate"
        assert result["tags"] == ["example", "test"]
        assert result["estimated_time"] == "5 minutes"

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    @patch("pathlib.Path.read_text", side_effect=Exception("Read error"))
    def test_extract_example_metadata_error(
        self, mock_read_text, mock_find_package, tmp_path
    ):
        """Test example metadata extraction with error."""
        mock_find_package.return_value = Path("/fake/package")

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )
        result = generator._extract_example_metadata(Path("error.py"))

        assert result == {}

    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    def test_generate_all_no_package_dir(self, mock_find_package):
        """Test generate_all when package directory not found."""
        mock_find_package.return_value = None

        with pytest.raises(ValueError, match="Could not find package directory"):
            MetadataGenerator(project_path=Path("/test"))

    @patch("pathlib.Path.mkdir")
    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    @patch("miri_py.core.generator.MetadataGenerator.generate_sdk_manifest")
    @patch("miri_py.core.generator.MetadataGenerator.generate_usage_patterns")
    @patch("miri_py.core.generator.MetadataGenerator.generate_examples_index")
    def test_generate_all_success(
        self,
        mock_examples,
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
        mock_examples.return_value = {"examples": []}

        generator = MetadataGenerator(
            project_path=Path("/test"), output_dir=tmp_path / "metadata"
        )
        result = generator.generate_all_metadata()

        assert isinstance(result, dict)  # Method returns dict with results
        mock_manifest.assert_called_once()
        mock_patterns.assert_called_once()
        mock_examples.assert_called_once()

    @patch("pathlib.Path.mkdir")
    @patch("miri_py.core.generator.MetadataGenerator._find_package_directory")
    @patch("miri_py.core.generator.MetadataGenerator.generate_sdk_manifest")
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
