"""Small questions asked while scanning a tree for examples.

Module-level helpers of `example_extractor`, moved out when flattening
its loops pushed that file back over the 700-line cap.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Final

# The name in `if __name__ == "__main__"`, which makes a module a script
# rather than a library.
MAIN_GUARD_NAME: Final[str] = "__name__"

# How a test file is recognised. A heuristic, not a rule.
TEST_NAME_MARKER: Final[str] = "test"
TESTS_PATH_MARKER: Final[str] = "tests"
COMMENT_MARKER: Final[str] = "#"

FENCE: Final[str] = "```"

PYTHON_FENCE: Final[str] = "```python"

CONTINUATION_INDENT: Final[str] = "    "

HEADING_MARKER: Final[str] = "#"


def _closes_the_example(line: str) -> bool:
    """Whether a line ends the comment block above it.

    Args:
        line: One line of the file, unstripped.

    Returns:
        True for a non-comment line that carries content and is not
        indented — code again, rather than part of the example.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith(COMMENT_MARKER):
        return False
    return not line.startswith(CONTINUATION_INDENT)


def _comment_source(line: str) -> str:
    """The example source one line contributes.

    Args:
        line: One line of the file, unstripped.

    Returns:
        The text after the comment marker, or the stripped line when it
        is not a comment. "" when the line contributes nothing.
    """
    stripped = line.strip()
    if stripped.startswith(COMMENT_MARKER):
        return line.split(COMMENT_MARKER, 1)[1].strip()
    return stripped


def _fenced_block_position(content: str, code_block: str) -> int | None:
    """Where a fenced block sits in a markdown document.

    Args:
        content: The document.
        code_block: The block's contents.

    Returns:
        Its offset, trying the python-tagged fence first, or None when
        the block is not found.
    """
    for fence in (PYTHON_FENCE, FENCE):
        position = content.find(f"{fence}\n{code_block}\n{FENCE}")
        if position != -1:
            return position
    return None


def _runs_something(node: ast.AST) -> bool:
    """Whether one statement does work rather than just declaring.

    The `getattr(node.test, "id", None)` this replaces asked an AST node
    for an attribute only `ast.Name` has, which is what `isinstance`
    is for.

    Args:
        node: A node of the parsed example.

    Returns:
        True for an expression, an assignment, a call, or the
        `if __name__ == "__main__"` guard.
    """
    if isinstance(node, ast.Expr | ast.Assign | ast.AnnAssign | ast.Call):
        return True
    return (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == MAIN_GUARD_NAME
    )


def _looks_like_a_test(path: Path) -> bool:
    """Whether a source file is probably a test.

    A heuristic, and named as one: it matches any file whose name
    contains "test" or that sits anywhere under a path containing
    "tests".

    Args:
        path: The source file.

    Returns:
        True when it looks like a test.
    """
    return TEST_NAME_MARKER in path.name or TESTS_PATH_MARKER in str(path)
