"""Measuring how complex a parsed module or function is.

`ComplexityVisitor` walks a tree counting branches; the two functions
below turn those counts into the numbers the metadata records. Like
the import classifiers, neither read any parser state.
"""

from __future__ import annotations

import ast

from ...core.models import CodeComplexity


class ComplexityVisitor(ast.NodeVisitor):
    """AST visitor to calculate code complexity metrics."""

    def __init__(self) -> None:
        """Initialize complexity visitor."""
        self.complexity = 1  # Base complexity
        self.cognitive_complexity = 0
        self.functions_count = 0
        self.classes_count = 0
        self.max_depth = 0
        self._current_depth = 0

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Visit function definition."""
        self.functions_count += 1
        self._visit_function_like(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Visit async function definition."""
        self.functions_count += 1
        self._visit_function_like(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Visit class definition."""
        self.classes_count += 1
        self.generic_visit(node)

    def _visit_function_like(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        """Visit function-like nodes and calculate complexity."""
        # Increase depth for function body
        self._current_depth += 1
        self.max_depth = max(self.max_depth, self._current_depth)

        # Visit function body
        for child in node.body:
            self.visit(child)

        # Decrease depth when leaving function
        self._current_depth -= 1

    # The four visitors below share a body by necessity, not by accident:
    # ast.NodeVisitor dispatches on the method NAME, so consolidating
    # them would remove the dispatch. Declared here so a future
    # duplicate sweep recognises them as a deliberate family rather than
    # a copy-paste to clean up.
    def visit_If(self, node: ast.If) -> None:
        """Visit if statement."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_While(self, node: ast.While) -> None:
        """Visit while loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_For(self, node: ast.For) -> None:
        """Visit for loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        """Visit async for loop."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self._visit_control_flow(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        """Visit exception handler."""
        self.complexity += 1
        self.cognitive_complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """Visit boolean operation (and/or)."""
        # Each additional condition adds complexity
        self.complexity += len(node.values) - 1
        self.generic_visit(node)

    def _visit_control_flow(self, node: ast.AST) -> None:
        """Visit control flow node with depth tracking."""
        self._current_depth += 1
        self.max_depth = max(self.max_depth, self._current_depth)

        self.generic_visit(node)

        self._current_depth -= 1


def calculate_complexity(tree: ast.AST, content: str) -> CodeComplexity:
    """Calculate code complexity metrics."""
    complexity_visitor = ComplexityVisitor()
    complexity_visitor.visit(tree)

    # Calculate complexity metrics
    lines_of_code = len(content.splitlines())
    cyclomatic = complexity_visitor.complexity

    # Determine complexity level based on metrics
    if cyclomatic <= 5 and lines_of_code <= 50:
        level = "simple"
    elif cyclomatic <= 10 and lines_of_code <= 200:
        level = "moderate"
    else:
        level = "complex"

    # Calculate a complexity score (0-100)
    score = min(100.0, (cyclomatic * 2) + (lines_of_code / 10))

    return CodeComplexity(
        level=level,
        score=score,
        metrics={
            "cyclomatic_complexity": cyclomatic,
            "lines_of_code": lines_of_code,
            "functions_count": complexity_visitor.functions_count,
            "classes_count": complexity_visitor.classes_count,
            "max_nesting_depth": complexity_visitor.max_depth,
            "cognitive_complexity": complexity_visitor.cognitive_complexity,
        },
    )


def calculate_function_complexity(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> int:
    """Calculate cyclomatic complexity of a function."""
    complexity = 1  # Base complexity

    for child in ast.walk(node):
        if isinstance(
            child,
            ast.If
            | ast.While
            | ast.For
            | ast.AsyncFor
            | ast.ExceptHandler
            | ast.And
            | ast.Or,
        ):
            complexity += 1

    return complexity
