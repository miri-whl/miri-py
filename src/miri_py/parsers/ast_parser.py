"""
AST parser for MIRI Standard

Comprehensive Python source code analysis using AST to extract API signatures,
class hierarchies, function signatures, import dependencies, and code complexity metrics.
"""

import ast
from pathlib import Path
from typing import Any

from .analysis import (
    AnnotatedVariable,
    FailedAnalysis,
    FileAnalysis,
    FileInfo,
    ImportRecord,
    SequenceValue,
    analyze_class,
    analyze_function,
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

    def analyze_file(self, file_path: Path) -> FileAnalysis | FailedAnalysis:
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

            analysis = FileAnalysis(
                file_info=FileInfo(
                    path=str(file_path),
                    module=self._current_module,
                    lines_of_code=len(content.splitlines()),
                ),
                module_docstring=ast.get_docstring(tree),
            )

            # Decorators are collected as a set to dedupe, then ordered
            # for output; a set is not JSON-serialisable and the field is
            # published.
            decorators: set[str] = set()
            for node in tree.body:
                self._analyze_top_level_node(node, analysis, decorators)
            analysis.decorators_used = sorted(decorators)

            if self.analyze_complexity:
                analysis.complexity = calculate_complexity(tree, content)

            self._determine_api_surface(analysis)

            return analysis

        except SyntaxError as error:
            return FailedAnalysis(
                error=f"Syntax error in {file_path}: {error}",
                error_type="SyntaxError",
                path=str(file_path),
                line=error.lineno or 0,
                column=error.offset or 0,
            )
        except Exception as error:
            return FailedAnalysis(
                error=f"Analysis error in {file_path}: {error}",
                error_type=type(error).__name__,
                path=str(file_path),
            )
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

                results["summary"]["total_files"] += 1
                # A failure and a success used to be told apart by probing
                # for keys, so a file that would not parse counted as a
                # module with no classes and no functions.
                if isinstance(analysis, FileAnalysis):
                    results["summary"]["total_classes"] += len(analysis.classes)
                    results["summary"]["total_functions"] += len(analysis.functions)
                    results["summary"]["total_lines"] += (
                        analysis.file_info.lines_of_code
                    )

        return results

    def _get_module_name(self, file_path: Path) -> str:
        """Extract module name from file path."""
        if file_path.name == "__init__.py":
            return file_path.parent.name
        return file_path.stem

    def _analyze_top_level_node(
        self, node: ast.AST, analysis: FileAnalysis, decorators: set[str]
    ) -> None:
        """Record one top-level definition, import or assignment.

        Args:
            node: The node to analyze.
            analysis: The analysis being filled in.
            decorators: Every decorator name seen so far, added to here.
        """
        if isinstance(node, ast.ClassDef):
            if self._is_included(node.name):
                analysis.classes[node.name] = analyze_class(node)
                decorators.update(dotted_name(d) for d in node.decorator_list)

        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            # One branch, not two. They differed only in which analyzer
            # they called, and those two analyzers set different fields.
            if self._is_included(node.name):
                analysis.functions[node.name] = analyze_function(node)
                decorators.update(dotted_name(d) for d in node.decorator_list)

        elif isinstance(node, ast.Import | ast.ImportFrom):
            record = ImportRecord.of(node)
            analysis.imports.record(
                categorize_import(record, self._current_module), record
            )

        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    analysis.record_variable(target.id, describe_value(node.value))

        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            analysis.record_variable(
                node.target.id,
                AnnotatedVariable(
                    type_annotation=type_annotation(node.annotation),
                    value=describe_value(node.value) if node.value else None,
                ),
            )

    def _is_included(self, name: str) -> bool:
        """Whether a definition's name passes the private-name filter.

        Args:
            name: The definition's name.

        Returns:
            True when private names are included, or the name is public.
        """
        return self.include_private or not name.startswith("_")

    def _determine_api_surface(self, analysis: FileAnalysis) -> None:
        """Record which names the module offers callers.

        Args:
            analysis: The analysis to fill in.
        """
        analysis.api_surface.public_classes = analysis.public_classes()
        analysis.api_surface.public_functions = analysis.public_functions()

        declared = analysis.global_variables.get("__all__")
        if isinstance(declared, SequenceValue) and declared.type == "List":
            # Reading the members would need constant folding; recording
            # that the module declares one is what the surface uses.
            analysis.api_surface.has_all_definition = True

    # Add essential helper methods
