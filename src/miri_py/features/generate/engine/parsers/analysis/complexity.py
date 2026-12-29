"""Measuring how complex a parsed module or function is.

`ComplexityVisitor` walks a tree counting branches; the two functions
below turn those counts into the numbers the metadata records. Like
the import classifiers, neither read any parser state.
"""

from __future__ import annotations

import ast
from typing import Final

from ......constants.metadata import (
    COMPLEXITY_COMPLEX,
    COMPLEXITY_MODERATE,
    COMPLEXITY_SIMPLE,
)
from ......core.models import CodeComplexity, SourceComplexityCounts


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

    def counts(self, lines_of_code: int) -> SourceComplexityCounts:
        """What the walk counted, under the names the metadata publishes.

        Args:
            lines_of_code: The file's length, which a tree doesn't hold.

        Returns:
            The counts.
        """
        return SourceComplexityCounts(
            cyclomatic_complexity=self.complexity,
            lines_of_code=lines_of_code,
            functions_count=self.functions_count,
            classes_count=self.classes_count,
            max_nesting_depth=self.max_depth,
            cognitive_complexity=self.cognitive_complexity,
        )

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


# A file is simple, then moderate, then complex, judged on both its
# cyclomatic complexity and its length — a file passes a band only when
# it is under both bounds. The four numbers were bare in the chain.
COMPLEXITY_BANDS: Final[tuple[tuple[int, int, str], ...]] = (
    (5, 50, COMPLEXITY_SIMPLE),
    (10, 200, COMPLEXITY_MODERATE),
)

# The score weighs branching more heavily than length.
MAX_COMPLEXITY_SCORE: Final[float] = 100.0
CYCLOMATIC_WEIGHT: Final[int] = 2
LINE_DIVISOR: Final[int] = 10


def _complexity_level(cyclomatic: int, lines_of_code: int) -> str:
    """Which band a file falls in.

    Args:
        cyclomatic: Its cyclomatic complexity.
        lines_of_code: How long it is.

    Returns:
        The band's name; the last band is open-ended.
    """
    for max_cyclomatic, max_lines, level in COMPLEXITY_BANDS:
        if cyclomatic <= max_cyclomatic and lines_of_code <= max_lines:
            return level
    return COMPLEXITY_COMPLEX


def calculate_complexity(tree: ast.AST, content: str) -> CodeComplexity:
    """Calculate code complexity metrics."""
    complexity_visitor = ComplexityVisitor()
    complexity_visitor.visit(tree)

    # Calculate complexity metrics
    lines_of_code = len(content.splitlines())
    cyclomatic = complexity_visitor.complexity

    level = _complexity_level(cyclomatic, lines_of_code)
    score = min(
        MAX_COMPLEXITY_SCORE,
        (cyclomatic * CYCLOMATIC_WEIGHT) + (lines_of_code / LINE_DIVISOR),
    )

    return CodeComplexity(
        level=level,
        score=score,
        metrics=complexity_visitor.counts(lines_of_code),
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
