"""How complex each function is, counted as Ruff's C901 counts it.

A function starts at 1. Each `if`, `elif`, `for`, `while` and `except` adds 1,
and so do a `case`, the `else` of a `try`, and a function inside it. The number
is how many paths lead through the code, which is about how many tests it takes.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final, TypeAlias

#: The complexity Ruff allows when a repo sets no limit of its own.
DEFAULT_THRESHOLD: Final[int] = 10
_SEPARATOR: Final[str] = "/"

FunctionNode: TypeAlias = ast.FunctionDef | ast.AsyncFunctionDef
_Loop: TypeAlias = ast.For | ast.AsyncFor | ast.While
_Try: TypeAlias = ast.Try | ast.TryStar


@dataclass(frozen=True)
class FunctionSize:
    """One function's measures.

    Attributes:
        name: Its name, after the names of the classes and functions around it.
        line: The line of its `def`, from 1.
        length: How many lines it spans.
        complexity: Its complexity.
    """

    name: str
    line: int
    length: int
    complexity: int

    def is_above(self, limit: int) -> bool:
        """Whether the function is too complex for a repo.

        Args:
            limit: The highest complexity the repo accepts.

        Returns:
            True when it is above that.
        """
        return self.complexity > limit


def functions(module: ast.Module) -> tuple[FunctionSize, ...]:
    """Measure every function in a file.

    Args:
        module: The parsed file.

    Returns:
        The functions, methods and nested functions, in the order written.
    """
    return tuple(_functions(module.body, ""))


def _functions(body: Sequence[ast.AST], outer: str) -> Iterator[FunctionSize]:
    """Measure the functions under some nodes.

    Args:
        body: The nodes.
        outer: The names around them, each ending with the separator.

    Yields:
        Each function, then those inside it.
    """
    for node in body:
        inside = outer
        if isinstance(node, FunctionNode | ast.ClassDef):
            inside = f"{outer}{node.name}{_SEPARATOR}"
        if isinstance(node, FunctionNode):
            end = node.end_lineno or node.lineno
            yield FunctionSize(
                name=f"{outer}{node.name}",
                line=node.lineno,
                length=end - node.lineno + 1,
                complexity=complexity(node),
            )
        yield from _functions(tuple(ast.iter_child_nodes(node)), inside)


def complexity(node: FunctionNode) -> int:
    """Count one function's paths.

    Args:
        node: The function.

    Returns:
        Its complexity, 1 for code that never branches.
    """
    return 1 + _paths(node.body)


def _paths(body: Sequence[ast.stmt]) -> int:
    """Count what a block adds to its function's complexity.

    Args:
        body: The block.

    Returns:
        The sum over its statements.
    """
    return sum(map(_added, body))


def _added(node: ast.stmt) -> int:
    """Count what one statement adds.

    Args:
        node: The statement.

    Returns:
        1 for each branch it opens, and what the blocks inside it add.
    """
    if isinstance(node, FunctionNode):
        return complexity(node)
    if isinstance(node, ast.If | _Loop):
        # An `elif` is an `if` alone in the `else` block, so it counts itself.
        return 1 + _paths(node.body) + _paths(node.orelse)
    if isinstance(node, _Try):
        handlers = sum(1 + _paths(one.body) for one in node.handlers)
        blocks = _paths(node.body) + _paths(node.orelse) + _paths(node.finalbody)
        return bool(node.orelse) + handlers + blocks
    if isinstance(node, ast.Match):
        inside = sum(1 + _paths(case.body) for case in node.cases)
        return inside - _takes_the_rest(node.cases[-1])
    if isinstance(node, ast.With | ast.AsyncWith | ast.ClassDef):
        return _paths(node.body)
    return 0


def _takes_the_rest(case: ast.match_case) -> bool:
    """Whether a `case` matches anything, as an `else` does.

    Args:
        case: The last case of a `match`.

    Returns:
        True for `case _:` and `case name:` without a guard.
    """
    pattern = case.pattern
    if isinstance(pattern, ast.MatchOr):
        pattern = pattern.patterns[-1]
    is_name = isinstance(pattern, ast.MatchAs) and pattern.pattern is None
    return case.guard is None and is_name
