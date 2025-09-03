"""
Metadata generator for MIRI Standard

Generates agent-friendly metadata from source code including:
- SDK manifest with API signatures
- Usage patterns from examples and tests
- Migration guides for version changes
- API relationship graphs
"""

import ast
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..builders.manifest_builder import ManifestBuilder
from ..builders.patterns_builder import PatternsBuilder
from ..parsers.ast_parser import MiriASTParser
from ..parsers.docstring_parser import DocstringParser
from ..parsers.example_extractor import ExampleExtractor
from .models import PackageInfo
from .types import APIClassInfo, APIFunctionInfo, APIIndex, ExamplePattern


class MetadataGenerator:
    """Generate agent metadata from source code."""

    def __init__(
        self, project_path: Path, output_dir: Optional[Path] = None, force: bool = False
    ):
        """Initialize metadata generator.

        Args:
            project_path: Path to project directory
            output_dir: Custom output directory for metadata
            force: Overwrite existing metadata files
        """
        self.project_path = project_path
        self.force = force

        # Find package directory
        self.package_dir = self._find_package_directory()
        if not self.package_dir:
            raise ValueError("Could not find package directory")

        # Set output directory
        if output_dir:
            self.output_dir = output_dir
        else:
            self.output_dir = self.package_dir / "agent-metadata"

        # Initialize parsers and builders
        self.ast_parser = MiriASTParser()
        self.docstring_parser = DocstringParser()
        self.example_extractor = ExampleExtractor()
        self.manifest_builder = ManifestBuilder()
        self.patterns_builder = PatternsBuilder()

    def generate_all_metadata(
        self,
        from_tests: bool = False,
        include_api_graph: bool = False,
        include_complexity: bool = True,
    ) -> Dict[str, bool]:
        """Generate all metadata files.

        Args:
            from_tests: Extract patterns from test files
            include_api_graph: Generate API relationship graph
            include_complexity: Include complexity analysis

        Returns:
            Dict mapping file types to success status
        """
        results = {}

        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Generate SDK manifest
        try:
            self.generate_sdk_manifest(include_complexity=include_complexity)
            results["sdk-manifest.json"] = True
        except Exception as e:
            print(f"Failed to generate SDK manifest: {e}")
            results["sdk-manifest.json"] = False

        # Generate usage patterns
        try:
            self.generate_usage_patterns(
                from_tests=from_tests, include_complexity=include_complexity
            )
            results["usage-patterns.json"] = True
        except Exception as e:
            print(f"Failed to generate usage patterns: {e}")
            results["usage-patterns.json"] = False

        # Generate examples index
        try:
            self.generate_examples_index()
            results["examples-index.json"] = True
        except Exception as e:
            print(f"Failed to generate examples index: {e}")
            results["examples-index.json"] = False

        # Generate API graph if requested
        if include_api_graph:
            try:
                self.generate_api_graph()
                results["api-graph.json"] = True
            except Exception as e:
                print(f"Failed to generate API graph: {e}")
                results["api-graph.json"] = False

        return results

    def generate_sdk_manifest(self, include_complexity: bool = True) -> None:
        """Generate SDK manifest from source code.

        Args:
            include_complexity: Include complexity analysis
        """
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        manifest_path = self.output_dir / "sdk-manifest.json"

        if manifest_path.exists() and not self.force:
            print(f"SDK manifest already exists: {manifest_path}")
            return

        print("Analyzing source code for SDK manifest...")

        # Get package info
        package_info = self._get_package_info()

        # Analyze source files
        api_index = {}
        if not self.package_dir:
            raise ValueError("Package directory not found")
        source_files = list(self.package_dir.rglob("*.py"))

        for source_file in source_files:
            if self._should_skip_file(source_file):
                continue

            try:
                file_analysis = self.ast_parser.analyze_file(source_file)

                # Extract classes and functions
                for class_name, class_info in file_analysis.get("classes", {}).items():
                    api_index[class_name] = self._build_class_entry(
                        class_info, source_file, include_complexity
                    )

                for func_name, func_info in file_analysis.get("functions", {}).items():
                    if not func_name.startswith("_"):  # Skip private functions
                        api_index[func_name] = self._build_function_entry(
                            func_info, source_file, include_complexity
                        )

            except Exception as e:
                print(f"Warning: Could not analyze {source_file}: {e}")

        # Build manifest
        manifest = self.manifest_builder.build_manifest(
            package_info=package_info.model_dump(),
            api_index=api_index,
            include_complexity=include_complexity,
        )

        # Write manifest
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        print(f"✓ SDK manifest generated: {manifest_path}")

    def generate_usage_patterns(
        self, from_tests: bool = False, include_complexity: bool = True
    ) -> None:
        """Generate usage patterns from examples and optionally tests.

        Args:
            from_tests: Extract patterns from test files
            include_complexity: Include complexity analysis
        """
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        patterns_path = self.output_dir / "usage-patterns.json"

        if patterns_path.exists() and not self.force:
            print(f"Usage patterns already exist: {patterns_path}")
            return

        print("Extracting usage patterns...")

        patterns = []

        # Extract from examples
        if not self.package_dir:
            raise ValueError("Package directory not found")
        examples_dir = self.package_dir / "examples"
        if examples_dir.exists():
            example_patterns = self.example_extractor.extract_from_directory(
                examples_dir, include_complexity
            )
            patterns.extend(example_patterns)

        # Extract from tests if requested
        if from_tests:
            tests_dir = self.project_path / "tests"
            if tests_dir.exists():
                test_patterns = self.example_extractor.extract_from_tests(
                    tests_dir, include_complexity
                )
                patterns.extend(test_patterns)

        # Build usage patterns document
        usage_patterns = self.patterns_builder.build_patterns(
            patterns=patterns, include_complexity=include_complexity
        )

        # Write patterns
        with open(patterns_path, "w") as f:
            json.dump(usage_patterns, f, indent=2)

        print(f"✓ Usage patterns generated: {patterns_path}")

    def generate_examples_index(self) -> None:
        """Generate examples index for package distribution."""
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        index_path = self.output_dir / "examples-index.json"

        if index_path.exists() and not self.force:
            print(f"Examples index already exists: {index_path}")
            return

        print("Generating examples index...")

        if not self.package_dir:
            raise ValueError("Package directory not found")
        examples_dir = self.package_dir / "examples"

        examples_index: Dict[str, Any] = {
            "$schema": "https://miri-standard.org/schemas/examples-index-v1.json",
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "examples": [],
        }

        if not examples_dir.exists():
            print("No examples directory found")
            # Still create an empty index file
            with open(index_path, "w") as f:
                json.dump(examples_index, f, indent=2)
            print(f"✓ Empty examples index generated: {index_path}")
            return

        # Scan example files
        for example_file in examples_dir.rglob("*.py"):
            if example_file.name == "__init__.py":
                continue

            rel_path = example_file.relative_to(examples_dir)
            example_id = str(rel_path.with_suffix(""))

            # Extract metadata from file
            metadata = self._extract_example_metadata(example_file)

            examples_index["examples"].append(
                {
                    "id": example_id,
                    "file": f"examples/{rel_path}",
                    "description": metadata.get("description", "No description"),
                    "complexity": metadata.get("complexity", "unknown"),
                    "tags": metadata.get("tags", []),
                    "estimated_time": metadata.get("estimated_time", "unknown"),
                }
            )

        # Write index
        with open(index_path, "w") as f:
            json.dump(examples_index, f, indent=2)

        print(f"✓ Examples index generated: {index_path}")

    def generate_api_graph(self) -> None:
        """Generate API relationship graph."""
        graph_path = self.output_dir / "api-graph.json"

        if graph_path.exists() and not self.force:
            print(f"API graph already exists: {graph_path}")
            return

        print("Generating API relationship graph...")

        # This is a simplified implementation
        # In a full implementation, this would analyze imports, inheritance, etc.
        api_graph = {
            "version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "nodes": {},
            "edges": [],
            "workflows": [],
        }

        # Write graph
        with open(graph_path, "w") as f:
            json.dump(api_graph, f, indent=2)

        print(f"✓ API graph generated: {graph_path}")

    def _find_package_directory(self) -> Optional[Path]:
        """Find the main package directory."""
        # Check src/ layout
        src_dir = self.project_path / "src"
        if src_dir.exists():
            package_dirs = [
                d
                for d in src_dir.iterdir()
                if d.is_dir() and not d.name.startswith(".")
            ]
            if len(package_dirs) == 1:
                return package_dirs[0]

        # Check flat layout
        package_dirs = [
            d
            for d in self.project_path.iterdir()
            if d.is_dir()
            and not d.name.startswith(".")
            and d.name not in {"tests", "docs", "examples", "scripts", "build", "dist"}
        ]

        if len(package_dirs) == 1:
            return package_dirs[0]

        return None

    def _get_package_info(self) -> PackageInfo:
        """Get package information from pyproject.toml."""
        pyproject_path = self.project_path / "pyproject.toml"

        # Default package info
        name = self.package_dir.name if self.package_dir else "unknown"
        version = "0.1.0"  # Default semantic version
        description = None

        if pyproject_path.exists():
            try:
                # Try to parse TOML
                try:
                    import tomllib

                    with open(pyproject_path, "rb") as f:
                        data = tomllib.load(f)
                except ImportError:
                    try:
                        import tomli

                        with open(pyproject_path, "rb") as f:
                            data = tomli.load(f)
                    except ImportError:
                        return PackageInfo(
                            name=name,
                            version=version,
                            description=description,
                            author=None,
                            license=None,
                            homepage=None,
                            repository=None,
                            python_requires=None,
                        )

                if "project" in data:
                    project_data = data["project"]
                    name = project_data.get("name", name)
                    version = project_data.get("version", version)
                    description = project_data.get("description", description)

            except Exception as e:
                print(f"Warning: Could not parse pyproject.toml: {e}")

        return PackageInfo(
            name=name,
            version=version,
            description=description,
            author=None,
            license=None,
            homepage=None,
            repository=None,
            python_requires=None,
        )

    def _should_skip_file(self, file_path: Path) -> bool:
        """Check if file should be skipped during analysis."""
        # Skip cache directories and git
        if (
            "__pycache__" in str(file_path)
            or ".git" in str(file_path)
            or ".pytest_cache" in str(file_path)
        ):
            return True

        # Skip test files (but be more precise about patterns)
        file_name = file_path.name
        if (
            file_name.startswith("test_")
            or file_name.endswith("_test.py")
            or file_name == "conftest.py"
        ):
            return True

        # Skip if in a test directory
        if "tests/" in str(file_path) or "/test/" in str(file_path):
            return True

        return False

    def _build_class_entry(
        self, class_info: Dict[str, Any], source_file: Path, include_complexity: bool
    ) -> Dict[str, Any]:
        """Build API index entry for a class."""
        entry: Dict[str, Any] = {
            "type": "class",
            "purpose": (
                class_info.get("docstring", "").split("\n")[0]
                if class_info.get("docstring")
                else ""
            ),
            "file": (
                str(source_file.relative_to(self.package_dir))
                if self.package_dir
                else str(source_file)
            ),
            "methods": {},
        }

        if include_complexity:
            entry["complexity"] = self._analyze_complexity(class_info)

        # Add methods
        for method_name, method_info in class_info.get("methods", {}).items():
            if not method_name.startswith("_") or method_name in [
                "__init__",
                "__call__",
            ]:
                entry["methods"][method_name] = {
                    "purpose": (
                        method_info.get("docstring", "").split("\n")[0]
                        if method_info.get("docstring")
                        else ""
                    ),
                    "parameters": method_info.get("parameters", []),
                    "returns": method_info.get("return_type", "Any"),
                }

        return entry

    def _build_function_entry(
        self, func_info: Dict[str, Any], source_file: Path, include_complexity: bool
    ) -> Dict[str, Any]:
        """Build API index entry for a function."""
        entry: Dict[str, Any] = {
            "type": "function",
            "purpose": (
                func_info.get("docstring", "").split("\n")[0]
                if func_info.get("docstring")
                else ""
            ),
            "file": (
                str(source_file.relative_to(self.package_dir))
                if self.package_dir
                else str(source_file)
            ),
            "parameters": func_info.get("parameters", []),
            "returns": func_info.get("return_type", "Any"),
        }

        if include_complexity:
            entry["complexity"] = self._analyze_complexity(func_info)

        return entry

    def _analyze_complexity(self, item_info: Dict[str, Any]) -> str:
        """Analyze complexity of a code item."""
        # Simple heuristic based on number of parameters and methods
        if item_info.get("type") == "class":
            method_count = len(item_info.get("methods", {}))
            if method_count > 10:
                return "advanced"
            elif method_count > 5:
                return "intermediate"
            else:
                return "beginner"
        else:
            param_count = len(item_info.get("parameters", []))
            if param_count > 5:
                return "advanced"
            elif param_count > 2:
                return "intermediate"
            else:
                return "beginner"

    def _extract_example_metadata(self, example_file: Path) -> Dict[str, Any]:
        """Extract metadata from example file docstring."""
        try:
            content = example_file.read_text()

            # Parse AST to get docstring
            tree = ast.parse(content)
            docstring = ast.get_docstring(tree)

            if not docstring:
                return {}

            # Parse metadata from docstring
            metadata: Dict[str, Any] = {}
            lines = docstring.split("\n")

            for line in lines:
                line = line.strip()
                if line.startswith("Complexity:"):
                    metadata["complexity"] = line.split(":", 1)[1].strip().lower()
                elif line.startswith("Tags:"):
                    tags_str = line.split(":", 1)[1].strip()
                    metadata["tags"] = [t.strip() for t in tags_str.split(",")]
                elif line.startswith("Estimated time:"):
                    metadata["estimated_time"] = line.split(":", 1)[1].strip()

            # Use first line as description if no specific description found
            if "description" not in metadata and lines:
                metadata["description"] = lines[0].strip()

            return metadata

        except Exception as e:
            print(f"Warning: Could not extract metadata from {example_file}: {e}")
            return {}
