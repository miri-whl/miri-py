"""
AST parser for MIRI Standard

Comprehensive Python source code analysis using AST to extract API signatures,
class hierarchies, function signatures, import dependencies, and code complexity metrics.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

from miri_framework.mcp.bases import nested_classes
from miri_framework.mcp.imports import AliasTable, import_aliases

from .analysis import (
    AnnotatedVariable,
    DirectoryAnalysis,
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
            # Read before the definitions, so a class's bases and
            # decorators are recorded under the names they were
            # imported as. The framework owns this reading; the
            # consumer half has used it since 0.10.1 and this half did
            # not, which is how the two disagreed (reported as X2).
            aliases = import_aliases(tree)
            for node in tree.body:
                self._analyze_top_level_node(node, analysis, decorators, aliases)
            # Nested classes, through the SAME reader the consumer
            # half uses. This walked `tree.body` while the consumer
            # walked nested classes too, so the two halves disagreed
            # about what counts as a class: a manifest left
            # `Outer.Inner` out of `api_index` while `resolve` found
            # it, and a consumer asking about it was told the index
            # does not claim it. That is the X2 defect again, one
            # shared fact read by two rules, so the fix is to share
            # the reader rather than to copy the walk.
            for qualified, nested in self._nested_classes(tree):
                if not self._is_included(nested.name):
                    continue
                decorators.update(dotted_name(d) for d in nested.decorator_list)
                analysis.classes[qualified] = analyze_class(nested, aliases)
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
    ) -> DirectoryAnalysis:
        """Analyze all Python files in a directory.

        Args:
            directory_path: Path to directory to analyze
            pattern: File pattern to match (default: "*.py")

        Returns:
            Combined analysis results for all files
        """
        results = DirectoryAnalysis(directory=str(directory_path))

        for file_path in directory_path.rglob(pattern):
            if file_path.is_file():
                results.record(
                    str(file_path.relative_to(directory_path)),
                    self.analyze_file(file_path),
                )

        return results

    def _get_module_name(self, file_path: Path) -> str:
        """Extract module name from file path."""
        if file_path.name == "__init__.py":
            return file_path.parent.name
        return file_path.stem

    def _analyze_top_level_node(
        self,
        node: ast.AST,
        analysis: FileAnalysis,
        decorators: set[str],
        aliases: AliasTable | None = None,
    ) -> None:
        """Record one top-level definition, import or assignment.

        Args:
            node: The node to analyze.
            analysis: The analysis being filled in.
            decorators: Every decorator name seen so far, added to here.
            aliases: Local name to the name it was imported under, so
                a base or decorator is recorded under the name the
                table knows rather than the local spelling.
        """
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            # The class branch and the function branch were the same
            # `_is_included` guard and the same `decorators.update`,
            # differing only in which analyzer they called.
            if not self._is_included(node.name):
                return
            decorators.update(dotted_name(d) for d in node.decorator_list)
            if isinstance(node, ast.ClassDef):
                analysis.classes[node.name] = analyze_class(node, aliases)
                return
            analysis.functions[node.name] = analyze_function(node)
            return

        if isinstance(node, ast.Import | ast.ImportFrom):
            record = ImportRecord.of(node)
            analysis.imports.record(
                categorize_import(record, self._current_module or ""), record
            )
            return

        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    analysis.record_variable(target.id, describe_value(node.value))
            return

        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            analysis.record_variable(
                node.target.id,
                AnnotatedVariable(
                    type_annotation=type_annotation(node.annotation),
                    value=describe_value(node.value) if node.value else None,
                ),
            )

    def _nested_classes(self, tree: ast.Module) -> Iterator[tuple[str, ast.ClassDef]]:
        """Every class defined inside another, qualified by its owner.

        Delegates to the framework reader rather than repeating the
        walk, which is the only thing that keeps the two halves from
        drifting apart again.

        Args:
            tree: The parsed module.

        Yields:
            (qualified name, class) pairs, outermost first.
        """
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                yield from nested_classes(node)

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
