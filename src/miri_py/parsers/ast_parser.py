"""
AST parser for MIRI Standard

Comprehensive Python source code analysis using AST to extract API signatures,
class hierarchies, function signatures, import dependencies, and code complexity metrics.
"""

import ast
from pathlib import Path
from typing import Any

from .analysis import (
    ImportRecord,
    analyze_async_function,
    analyze_class,
    analyze_function,
    analyze_import,
    calculate_complexity,
    categorize_import,
    describe_value,
    dotted_name,
    type_annotation,
)


class MiriASTParser:
    """Comprehensive Python source code analysis for MIRI metadata extraction.

    Provides detailed analysis of Python code including:
    - API signature extraction with complete type information
    - Class hierarchy and inheritance analysis
    - Import dependency mapping and resolution
    - Decorator and annotation processing
    - Code complexity metrics and structure analysis
    """

    def __init__(
        self, include_private: bool = False, analyze_complexity: bool = True
    ) -> None:
        """Initialize AST parser with analysis options.

        Args:
            include_private: Whether to include private methods/functions (starting with _)
            analyze_complexity: Whether to calculate code complexity metrics
        """
        self.include_private = include_private
        self.analyze_complexity = analyze_complexity
        self._current_file: Path | None = None
        self._current_module: str | None = None

    def analyze_file(self, file_path: Path) -> dict[str, Any]:
        """Analyze a Python file using comprehensive AST analysis.

        Args:
            file_path: Path to Python file

        Returns:
            Comprehensive analysis results including classes, functions, imports,
            complexity metrics, and structural information
        """
        self._current_file = file_path
        self._current_module = self._get_module_name(file_path)

        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()

            tree = ast.parse(content, filename=str(file_path))

            # Initialize comprehensive analysis structure
            analysis: dict[str, Any] = {
                "file_info": {
                    "path": str(file_path),
                    "module": self._current_module,
                    "lines_of_code": len(content.splitlines()),
                    "encoding": "utf-8",
                },
                "module_docstring": ast.get_docstring(tree),
                "classes": {},
                "functions": {},
                "imports": {
                    "standard_library": [],
                    "third_party": [],
                    "local": [],
                    "relative": [],
                },
                "constants": {},
                "global_variables": {},
                "decorators_used": set(),
                "complexity": None,
                "api_surface": {
                    "public_classes": [],
                    "public_functions": [],
                    "exported_names": [],
                },
            }

            # Analyze top-level nodes in order
            for node in tree.body:
                self._analyze_top_level_node(node, analysis)

            # Post-process analysis
            analysis["decorators_used"] = list(analysis["decorators_used"])

            # Calculate complexity metrics if enabled
            if self.analyze_complexity:
                analysis["complexity"] = calculate_complexity(tree, content)

            # Determine API surface
            self._determine_api_surface(analysis)

            return analysis

        except SyntaxError as e:
            return {
                "error": f"Syntax error in {file_path}: {e}",
                "error_type": "SyntaxError",
                "line": getattr(e, "lineno", None),
                "column": getattr(e, "offset", None),
            }
        except Exception as e:
            return {
                "error": f"Analysis error in {file_path}: {e}",
                "error_type": type(e).__name__,
            }
        finally:
            self._current_file = None
            self._current_module = None

    def analyze_directory(
        self, directory_path: Path, pattern: str = "*.py"
    ) -> dict[str, Any]:
        """Analyze all Python files in a directory.

        Args:
            directory_path: Path to directory to analyze
            pattern: File pattern to match (default: "*.py")

        Returns:
            Combined analysis results for all files
        """
        results = {
            "directory": str(directory_path),
            "files": {},
            "summary": {
                "total_files": 0,
                "total_classes": 0,
                "total_functions": 0,
                "total_lines": 0,
            },
        }

        for file_path in directory_path.rglob(pattern):
            if file_path.is_file():
                analysis = self.analyze_file(file_path)
                relative_path = str(file_path.relative_to(directory_path))
                results["files"][relative_path] = analysis

                # Update summary
                results["summary"]["total_files"] += 1
                if "classes" in analysis:
                    results["summary"]["total_classes"] += len(analysis["classes"])
                if "functions" in analysis:
                    results["summary"]["total_functions"] += len(analysis["functions"])
                if "file_info" in analysis:
                    results["summary"]["total_lines"] += analysis["file_info"].get(
                        "lines_of_code", 0
                    )

        return results

    def _get_module_name(self, file_path: Path) -> str:
        """Extract module name from file path."""
        if file_path.name == "__init__.py":
            return file_path.parent.name
        return file_path.stem

    def _analyze_top_level_node(self, node: ast.AST, analysis: dict[str, Any]) -> None:
        """Analyze a top-level AST node and update analysis."""
        if isinstance(node, ast.ClassDef):
            if self.include_private or not node.name.startswith("_"):
                class_info = analyze_class(node)
                analysis["classes"][node.name] = class_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(dotted_name(decorator))

        elif isinstance(node, ast.FunctionDef):
            if self.include_private or not node.name.startswith("_"):
                func_info = analyze_function(node)
                analysis["functions"][node.name] = func_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(dotted_name(decorator))

        elif isinstance(node, ast.AsyncFunctionDef):
            if self.include_private or not node.name.startswith("_"):
                func_info = analyze_async_function(node)
                analysis["functions"][node.name] = func_info
                # Track decorators
                for decorator in node.decorator_list:
                    analysis["decorators_used"].add(dotted_name(decorator))

        elif isinstance(node, ast.Import | ast.ImportFrom):
            import_info = analyze_import(node)
            # `import_info` is the stored output format; the record is
            # the validated slice the classification reads.
            import_category = categorize_import(
                ImportRecord.model_validate(import_info), self._current_module
            )
            analysis["imports"][import_category].append(import_info)

        elif isinstance(node, ast.Assign):
            self._analyze_assignment(node, analysis)

        elif isinstance(node, ast.AnnAssign):
            self._analyze_annotated_assignment(node, analysis)

    def _analyze_assignment(self, node: ast.Assign, analysis: dict[str, Any]) -> None:
        """Analyze a variable assignment."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                name = target.id
                value_info = describe_value(node.value)

                # Determine if it's a constant (uppercase name)
                if name.isupper():
                    analysis["constants"][name] = value_info
                else:
                    analysis["global_variables"][name] = value_info

    def _analyze_annotated_assignment(
        self, node: ast.AnnAssign, analysis: dict[str, Any]
    ) -> None:
        """Analyze an annotated variable assignment."""
        if isinstance(node.target, ast.Name):
            name = node.target.id
            value_info = {
                "type_annotation": type_annotation(node.annotation),
                "value": describe_value(node.value) if node.value else None,
            }

            # Determine if it's a constant (uppercase name)
            if name.isupper():
                analysis["constants"][name] = value_info
            else:
                analysis["global_variables"][name] = value_info

    def _determine_api_surface(self, analysis: dict[str, Any]) -> None:
        """Determine the public API surface of the module."""
        # Public classes (not starting with _)
        for class_name in analysis["classes"]:
            if not class_name.startswith("_"):
                analysis["api_surface"]["public_classes"].append(class_name)

        # Public functions (not starting with _)
        for func_name in analysis["functions"]:
            if not func_name.startswith("_"):
                analysis["api_surface"]["public_functions"].append(func_name)

        # Check for __all__ definition
        if "__all__" in analysis["global_variables"]:
            all_var = analysis["global_variables"]["__all__"]
            if all_var.get("type") == "List":
                # Would need more sophisticated analysis to extract __all__ contents
                analysis["api_surface"]["has_all_definition"] = True

    # Add essential helper methods
