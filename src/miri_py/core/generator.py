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
from typing import Any, Dict, Optional

from ..builders.lifecycle_builder import LifecycleBuilder
from ..builders.manifest_builder import ManifestBuilder
from ..builders.patterns_builder import PatternsBuilder
from ..parsers.ast_parser import MiriASTParser
from ..parsers.docstring_parser import DocstringParser
from ..parsers.example_extractor import ExampleExtractor
from .models import PackageInfo


class MetadataGenerator:
    """Generate agent metadata from source code."""

    def __init__(
        self, project_path: Path, output_dir: Optional[Path] = None, force: bool = False
    ) -> None:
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
            self.output_dir = self._determine_metadata_directory()

        # Initialize parsers and builders
        self.ast_parser = MiriASTParser()
        self.docstring_parser = DocstringParser()
        self.example_extractor = ExampleExtractor()
        self.manifest_builder = ManifestBuilder()
        self.patterns_builder = PatternsBuilder()
        self.lifecycle_builder = LifecycleBuilder()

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

        # Generate lifecycle metadata (required by the MIRI Standard)
        try:
            self.generate_lifecycle()
            results["lifecycle.json"] = True
        except Exception as e:
            print(f"Failed to generate lifecycle metadata: {e}")
            results["lifecycle.json"] = False

        # Generate README for agents
        try:
            self.generate_agent_readme()
            results["README.md"] = True
        except Exception as e:
            print(f"Failed to generate agent README: {e}")
            results["README.md"] = False

        return results

    def generate_lifecycle(self) -> None:
        """Generate agent-metadata/lifecycle.json (lifecycle-v1).

        Identity, advisory sources, update check, and support status per the
        Lifecycle and Security Metadata specification, with open-source
        defaults derived from pyproject.toml. The document is schema-validated
        by the builder before it is written.
        """
        package_info = self._get_package_info()
        document = self.lifecycle_builder.build(
            package_name=package_info.name,
            version=package_info.version,
            source_repository=package_info.repository,
        )
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / "lifecycle.json"
        with open(output_path, "w") as f:
            json.dump(document, f, indent=2)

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

    def _determine_metadata_directory(self) -> Path:
        """Determine the appropriate directory for MIRI metadata.

        For source projects: Use package/miri-metadata (backward compatibility)
        For wheel generation: Should go in .dist-info directory (TODO: implement)
        For installed packages: Look in .dist-info directory

        Returns:
            Path where MIRI metadata should be written
        """
        # For now, maintain backward compatibility with package/miri-metadata
        # TODO: Enhance this when wheel building integration is added

        # Check if we're in a build context (could be enhanced later)
        build_dir = self.project_path / "build"
        dist_dir = self.project_path / "dist"

        if build_dir.exists() or dist_dir.exists():
            # We're likely in a build context - could use .dist-info
            # For now, keep existing behavior but add comment for future enhancement
            pass

        # Check if this is an installed package with .dist-info
        if self.package_dir and self.package_dir.parent.name == "site-packages":
            # This is an installed package - look for .dist-info directory
            site_packages = self.package_dir.parent
            package_name = self.package_dir.name

            # Find corresponding .dist-info directory
            dist_info_dirs = list(site_packages.glob(f"{package_name}-*.dist-info"))
            if not dist_info_dirs:
                # Try with underscores replaced with hyphens
                alt_name = package_name.replace("_", "-")
                dist_info_dirs = list(site_packages.glob(f"{alt_name}-*.dist-info"))

            if dist_info_dirs:
                # Use the .dist-info directory for installed packages
                return dist_info_dirs[0]

        # Default: use package/miri-metadata (source development)
        return self.package_dir / "miri-metadata"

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
        return "tests/" in str(file_path) or "/test/" in str(file_path)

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

    def generate_agent_readme(self) -> None:
        """Generate README.md for agent integration in miri-metadata directory."""
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)

        readme_path = self.output_dir / "README.md"

        if readme_path.exists() and not self.force:
            print(f"Agent README already exists: {readme_path}")
            return

        print("Generating agent README...")

        # Get package information
        package_name = self.project_path.name

        # Load existing metadata files to describe them
        manifest_path = self.output_dir / "sdk-manifest.json"
        patterns_path = self.output_dir / "usage-patterns.json"
        examples_path = self.output_dir / "examples-index.json"

        # Read package info from manifest if available
        package_info = {"name": package_name, "version": "unknown", "description": ""}
        if manifest_path.exists():
            try:
                import json

                with open(manifest_path) as f:
                    manifest_data = json.load(f)
                    package_info = manifest_data.get("package_info", package_info)
            except Exception:
                pass

        # Count available content
        num_patterns = 0
        num_examples = 0
        num_functions = 0
        num_classes = 0

        if patterns_path.exists():
            try:
                import json

                with open(patterns_path) as f:
                    patterns_data = json.load(f)
                    num_patterns = len(patterns_data.get("patterns", []))
            except Exception:
                pass

        if examples_path.exists():
            try:
                import json

                with open(examples_path) as f:
                    examples_data = json.load(f)
                    num_examples = len(examples_data.get("examples", []))
            except Exception:
                pass

        if manifest_path.exists():
            try:
                import json

                with open(manifest_path) as f:
                    manifest_data = json.load(f)
                    api_index = manifest_data.get("api_index", {})

                    # Count functions and classes from the actual MIRI format
                    for _name, item in api_index.items():
                        if isinstance(item, dict):
                            item_type = item.get("type", "")
                            if item_type == "function":
                                num_functions += 1
                            elif item_type == "class":
                                num_classes += 1

                    # Also get package info from manifest if available
                    if (
                        package_info.get("version") == "unknown"
                        and "sdk_version" in manifest_data
                    ):
                        package_info["version"] = manifest_data.get(
                            "sdk_version", "unknown"
                        )
            except Exception:
                pass

        # Generate the README content with proper line breaks
        package_name = package_info["name"]
        package_version = package_info["version"]
        package_desc = package_info.get(
            "description", "Python package with MIRI metadata support"
        )

        readme_content = f"""# {package_name} - MIRI Agent Integration Guide

## 🤖 **For AI Agents and Autonomous Systems**

This directory contains **MIRI Standard** metadata for the `{package_name}` package,
designed specifically for AI agents to understand and integrate this Python package
autonomously.

**Package Version**: {package_version}
**Description**: {package_desc}

---

## 🎯 **Quick Start Prompt for Agents**

```
I need to use the Python package '{package_info["name"]}' in my implementation.

Please:
1. Read the MIRI metadata files in this directory
2. Start with sdk-manifest.json to understand the {num_functions} functions and
   {num_classes} classes available
3. Review the {num_patterns} usage patterns in usage-patterns.json for working
   code examples
4. Check the {num_examples} examples in examples-index.json for detailed tutorials
5. Implement the functionality following the documented patterns

My specific requirement: [DESCRIBE YOUR TASK HERE]
```

---

## 📋 **Available Metadata Files**

This directory contains the following MIRI metadata files:

### 🔧 **Core API Documentation**
- **[`sdk-manifest.json`](./sdk-manifest.json)** - Complete API reference
  - {num_functions} documented functions with signatures and parameters
  - {num_classes} documented classes with methods and properties
  - Type annotations and return value descriptions
  - Error handling and exception information

### ⚡ **Usage Examples**
- **[`usage-patterns.json`](./usage-patterns.json)** - Executable code patterns
  - {num_patterns} working code examples you can copy and adapt
  - Patterns organized by complexity level (beginner → advanced)
  - Real-world usage scenarios with expected outputs

### 📚 **Learning Resources**
- **[`examples-index.json`](./examples-index.json)** - Tutorial catalog
  - {num_examples} available examples and tutorials
  - Examples organized by difficulty and concepts covered
  - Step-by-step guides for complex implementations

---

## 🚀 **Agent Implementation Workflow**

### **Step 1: Understand the Package API**
```python
# Load the SDK manifest to understand available functionality
import json
from pathlib import Path

def load_package_api(package_name):
    try:
        package = __import__(package_name)
        base_path = Path(package.__file__).parent
        manifest_path = base_path / 'miri-metadata' / 'sdk-manifest.json'

        if manifest_path.exists():
            with open(manifest_path) as f:
                return json.load(f)
    except Exception as e:
        print(f"Could not load MIRI metadata: {{e}}")
    return None

# Usage
api_info = load_package_api('{package_info["name"]}')
if api_info:
    print(f"Package has {{len(api_info['api_index']['functions'])}} functions")
    print(f"Most used functions: {{api_info['quick_reference']['most_used']}}")
```

### **Step 2: Find Relevant Code Patterns**
```python
def find_pattern_for_task(task_description, patterns_file='usage-patterns.json'):
    with open(patterns_file) as f:
        patterns_data = json.load(f)

    # Find patterns matching your task
    relevant_patterns = []
    for pattern in patterns_data.get('patterns', []):
        if task_description.lower() in pattern.get('description', '').lower():
            relevant_patterns.append(pattern)
        elif any(tag in task_description.lower() for tag in pattern.get('tags', [])):
            relevant_patterns.append(pattern)

    return relevant_patterns

# Usage
patterns = find_pattern_for_task("basic usage")
for pattern in patterns:
    print(f"Pattern: {{pattern['name']}}")
    print(f"Code: {{pattern['code']}}")
```

### **Step 3: Implement Following the Patterns**
```python
# Use the code from patterns as your starting point
# The patterns contain working, tested code you can adapt

import {package_info["name"]}

# Example implementation based on patterns
def implement_functionality():
    # Copy relevant pattern code here
    # Adapt parameters for your specific use case
    # Follow error handling shown in patterns
    pass
```

---

## 📖 **File Format Specifications**

### **SDK Manifest Structure**
The `sdk-manifest.json` follows this structure:
```json
{{
  "schema_version": "1.0",
  "package_info": {{
    "name": "{package_info["name"]}",
    "version": "{package_info["version"]}",
    "description": "Package description"
  }},
  "api_index": {{
    "functions": [/* {num_functions} documented functions */],
    "classes": [/* {num_classes} documented classes */],
    "constants": [/* Available constants */]
  }},
  "quick_reference": {{
    "most_used": [/* Most commonly used functions */],
    "entry_points": [/* Main entry functions */],
    "common_patterns": [/* Typical usage patterns */]
  }},
  "error_handling": {{
    "exceptions": [/* List of exceptions this package can raise */]
  }}
}}
```

### **Usage Patterns Structure**
The `usage-patterns.json` contains:
```json
{{
  "schema_version": "1.0",
  "patterns": [
    {{
      "name": "Pattern name",
      "description": "What this pattern does",
      "code": "# Working Python code you can execute",
      "complexity": "beginner|intermediate|advanced",
      "tags": ["quickstart", "basic", "example"],
      "expected_output": "What you should see when running this code"
    }}
  ]
}}
```

### **Examples Index Structure**
The `examples-index.json` catalogs:
```json
{{
  "schema_version": "1.0",
  "examples": [
    {{
      "name": "Tutorial name",
      "path": "examples/tutorial.py",
      "description": "What you'll learn",
      "difficulty": "beginner|intermediate|advanced",
      "concepts": ["list", "of", "concepts"],
      "estimated_time": "Time to complete"
    }}
  ]
}}
```

---

## 🔍 **Agent Usage Examples**

### **Example 1: Basic Function Call**
```python
# 1. Load API information
api_info = load_package_api('{package_info["name"]}')

# 2. Find the function you need
target_function = None
for func in api_info['api_index']['functions']:
    if 'your_keyword' in func['description'].lower():
        target_function = func
        break

# 3. Use the function according to its signature
if target_function:
    print(f"Function: {{target_function['name']}}")
    print(f"Signature: {{target_function['signature']}}")
    # Implement based on signature and description
```

### **Example 2: Error Handling**
```python
# Always check error_handling section for exceptions
import {package_info["name"]}

try:
    # Your implementation here
    result = {package_info["name"]}.some_function()
except Exception as e:
    # Handle according to documented exceptions
    error_info = api_info['error_handling']['exceptions']
    for exc in error_info:
        if exc['name'] in str(type(e)):
            print(f"Handling {{exc['name']}}: {{exc['handling']}}")
```

---

## ✅ **Success Checklist for Agents**

Your implementation is successful when:

- [ ] You can load and parse all MIRI metadata files
- [ ] Your code follows patterns from `usage-patterns.json`
- [ ] You handle exceptions listed in `sdk-manifest.json`
- [ ] Your implementation matches function signatures in the API documentation
- [ ] Your output matches expected results from the patterns
- [ ] You've tested edge cases mentioned in the error handling section

---

## 🆘 **Troubleshooting for Agents**

### **Common Issues**

1. **Cannot find MIRI metadata**
   ```python
   # Check if package has MIRI metadata
   import package_name
   metadata_path = Path(package_name.__file__).parent / 'miri-metadata'
   if not metadata_path.exists():
       print("This package doesn't have MIRI metadata - use standard discovery")
   ```

2. **Function signature mismatch**
   - Always check the `signature` field in `sdk-manifest.json`
   - Verify parameter types and return types
   - Check for optional parameters with default values

3. **Unexpected exceptions**
   - Review `error_handling.exceptions` in the manifest
   - Implement try-catch blocks for documented exceptions
   - Check parameter validation requirements

4. **Pattern code not working**
   - Verify you have the correct package version
   - Check if you've imported all required modules
   - Ensure you're using the exact pattern code first, then adapt

---

## 📊 **Package Statistics**

- **API Surface**: {num_functions} functions, {num_classes} classes
- **Documentation**: Complete API reference with type annotations
- **Examples**: {num_patterns} usage patterns, {num_examples} tutorials
- **Error Handling**: Comprehensive exception documentation
- **Schema Version**: 1.0 (current MIRI standard)

---

## 🔗 **Additional Resources**

- **Package Homepage**: [Add if available in package_info]
- **MIRI Standard**: [https://github.com/miri-standard/miri-standard](https://github.com/miri-standard/miri-standard)
- **MIRI-py Tools**: [https://github.com/miri-standard/miri-py](https://github.com/miri-standard/miri-py)

---

**Generated by MIRI-py**: This file was automatically generated from the package
source code using MIRI metadata generation tools. The metadata is designed specifically
for AI agents and autonomous systems to understand and integrate this Python package
effectively.

*Last updated: Generated with package analysis*
"""

        # Write the README file
        with open(readme_path, "w", encoding="utf-8") as f:
            f.write(readme_content)

        print(f"✓ Agent README generated: {readme_path}")
