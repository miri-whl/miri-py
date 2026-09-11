"""Walking a source tree, once, for the audit scripts.

Four audits repeat the same preamble seven times between them: rglob for
`*.py`, skip `__pycache__`, parse, swallow the parse failure. That is two
to three levels of nesting before any audit logic starts — and
`find_bypasses` reached five nested `for` loops (root, file, class,
method, node) for what is one question about one node.

Generators, so a caller writes one `for` over the thing it actually cares
about. Erasing names before comparing is what makes an owner's
`self.names` match a call site's `archive.names`, so that helper lives
here too rather than being written per audit.

`rg` on this machine is a shim that exits quietly, which is why every
audit is AST rather than grep — a tool that returns nothing when it fails
is worse than no tool.
"""

from __future__ import annotations

import ast
import pathlib
from collections.abc import Iterator
from typing import Final, NamedTuple

# `archive/` holds code that no longer runs and is not measured by any
# audit — counting it would report debt this project does not carry.
# See archive/README.md.
SKIP_DIRECTORIES: Final[frozenset[str]] = frozenset(
    {"__pycache__", "agent-metadata", "archive"}
)


class Method(NamedTuple):
    """One method, with everything an audit needs to report it.

    Attributes:
        path: The file it lives in.
        class_name: Its enclosing class.
        node: The function definition.
        source: The file's full text, for `ast.get_source_segment`.
    """

    path: pathlib.Path
    class_name: str
    node: ast.FunctionDef
    source: str

    @property
    def qualified(self) -> str:
        """The method's dotted name.

        Returns:
            `Class.method`.
        """
        return f"{self.class_name}.{self.node.name}"

    @property
    def location(self) -> str:
        """Where to find it.

        Returns:
            `path:line`.
        """
        return f"{self.path}:{self.node.lineno}"

    def body(self) -> list[ast.stmt]:
        """The method's statements, docstring excluded.

        Returns:
            The statements that do something.
        """
        return [
            statement
            for statement in self.node.body
            if not (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Constant)
            )
        ]


def modules(roots: list[pathlib.Path]) -> Iterator[tuple[pathlib.Path, ast.Module]]:
    """Every parseable module under the given roots.

    Args:
        roots: Directories to walk.

    Yields:
        (path, parsed module). Unparseable and generated files are
        skipped silently — an audit reports on code, and a file it cannot
        read is not a finding about that code.
    """
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if SKIP_DIRECTORIES & set(path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8")
                yield path, ast.parse(text)
            except (OSError, SyntaxError, ValueError):
                continue


def methods(roots: list[pathlib.Path]) -> Iterator[Method]:
    """Every method of every class under the given roots.

    Flattens what was four nested loops into one.

    Args:
        roots: Directories to walk.

    Yields:
        Each method, with its class and file.
    """
    for path, tree in modules(roots):
        source = path.read_text(encoding="utf-8")
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for member in node.body:
                if isinstance(member, ast.FunctionDef):
                    yield Method(path, node.name, member, source)


def shape(node: ast.AST) -> str:
    """Structural fingerprint of an expression, object names erased.

    Attribute names, callee names and literals are kept; the object an
    attribute hangs off is not, so an owner's `self.names` and a call
    site's `archive.names` agree. Literals are kept deliberately: a copy
    differing only in a fallback value is a divergence to report, not a
    match to ignore. Callee names are kept because erasing them made
    `list(x)` and `sorted(x)` identical, which is a difference in
    determinism reported as a duplicate.

    Args:
        node: The expression.

    Returns:
        The fingerprint.
    """
    parts: list[str] = []

    def visit(current: ast.AST) -> None:
        if isinstance(current, ast.Call) and isinstance(current.func, ast.Name):
            # Keep the callee's name. Erasing it made `list(x.rglob(...))`
            # and `sorted(x.rglob(...))` fingerprint identically, which
            # reported a deterministic-ordering difference as a duplicate
            # — a false positive from the tool, not a finding.
            parts.append(f"{current.func.id}(")
            for argument in current.args:
                visit(argument)
            for keyword in current.keywords:
                parts.append(f"{keyword.arg}=")
                visit(keyword.value)
            return
        if isinstance(current, ast.Attribute):
            parts.append(f".{current.attr}")
            visit(current.value)
            return
        if isinstance(current, ast.Name):
            parts.append("<name>")
            return
        if isinstance(current, ast.Constant):
            parts.append(f"={current.value!r}")
            return
        parts.append(type(current).__name__)
        for child in ast.iter_child_nodes(current):
            visit(child)

    visit(node)
    return "|".join(parts)


def size(node: ast.AST) -> int:
    """How many nodes an expression holds.

    Args:
        node: The expression.

    Returns:
        The node count, used to reject expressions too small to be
        distinctive.
    """
    return sum(1 for _ in ast.walk(node))
