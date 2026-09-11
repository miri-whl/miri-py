#!/usr/bin/env python3
"""Find duplicated logic, and owner methods nobody routes through.

The playbook's two highest-ranked findings are copies that already
diverge, and owner methods being bypassed by hand-written equivalents.
Both are the same query: *where does this body appear more than once?*

AST-structural rather than textual. Two blocks match when their shapes
match after names are erased — so a copy that renamed its locals, or
changed a fallback value, still collides. That is deliberate: a pair
that matches structurally but differs in a constant is exactly the
divergent-default archetype, and grep on the text would miss it.

`rg` on this machine is a shim that exits quietly, so a grep-based sweep
reports zero and looks like a clean bill. Anything here is AST.

Usage:
    poetry run python scripts/duplicate_bodies.py [--paths src/miri_py]
    poetry run python scripts/duplicate_bodies.py --min-statements 4
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import sys
from typing import Final

# Below this, structural matches are noise: two-line getters, `return
# self.x`, and the like collide constantly and mean nothing.
DEFAULT_MIN_STATEMENTS: Final[int] = 4

# Nodes whose exact value distinguishes a divergent copy from a true
# duplicate. Erasing names but KEEPING constants is what makes a
# fallback difference visible instead of invisible.
class _Shape(ast.NodeVisitor):
    """Render a body as a structural fingerprint.

    Attributes:
        parts: The fingerprint fragments, in visit order.
        constants: Literal values encountered, kept separately so two
            structurally identical bodies with different fallbacks can be
            reported as a divergence rather than a match.
    """

    def __init__(self) -> None:
        """Start an empty fingerprint."""
        self.parts: list[str] = []
        self.constants: list[str] = []

    def generic_visit(self, node: ast.AST) -> None:
        """Record the node kind, then descend.

        Args:
            node: The node being visited.
        """
        self.parts.append(type(node).__name__)
        super().generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:  # noqa: N802
        """Record a literal's value alongside its shape.

        Args:
            node: The constant.
        """
        self.parts.append("Constant")
        self.constants.append(repr(node.value))

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        """Keep attribute names: they carry the domain meaning.

        Args:
            node: The attribute access.
        """
        self.parts.append(f"Attr:{node.attr}")
        self.visit(node.value)


def fingerprint(body: list[ast.stmt]) -> tuple[str, str]:
    """Structural fingerprint of a statement list, and its literals.

    Args:
        body: The statements.

    Returns:
        (shape, constants) — bodies with the same shape and different
        constants are the divergent-default archetype.
    """
    shape = _Shape()
    for statement in body:
        shape.visit(statement)
    return "|".join(shape.parts), ",".join(shape.constants)


def _statement_count(body: list[ast.stmt]) -> int:
    """How many statements a body holds, docstring excluded.

    Args:
        body: The statements.

    Returns:
        The count.
    """
    real = [
        s
        for s in body
        if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
    ]
    return len(real)


def collect(
    paths: list[pathlib.Path], minimum: int
) -> dict[str, list[tuple[str, str, int, str]]]:
    """Fingerprint every function body under the given paths.

    Args:
        paths: Roots to walk.
        minimum: Smallest body worth fingerprinting.

    Returns:
        shape -> [(file, qualified name, line, constants)].
    """
    found: dict[str, list[tuple[str, str, int, str]]] = collections.defaultdict(list)
    for root in paths:
        for source in sorted(root.rglob("*.py")):
            # `archive/` is not source. See archive/README.md.
            if {"__pycache__", "archive"} & set(source.parts):
                continue
            try:
                tree = ast.parse(source.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, ValueError):
                continue
            stack: list[str] = []
            _walk(tree, stack, source, minimum, found)
    return found


def _walk(
    node: ast.AST,
    stack: list[str],
    source: pathlib.Path,
    minimum: int,
    found: dict[str, list[tuple[str, str, int, str]]],
) -> None:
    """Descend, fingerprinting each function body.

    Args:
        node: Current node.
        stack: Enclosing class/function names.
        source: The file being read.
        minimum: Smallest body worth recording.
        found: Accumulator, mutated in place.
    """
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            _walk(child, [*stack, child.name], source, minimum, found)
        elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            if _statement_count(child.body) >= minimum:
                shape, constants = fingerprint(child.body)
                qualified = ".".join([*stack, child.name])
                found[shape].append(
                    (str(source), qualified, child.lineno, constants)
                )
            _walk(child, [*stack, child.name], source, minimum, found)
        else:
            _walk(child, stack, source, minimum, found)


def main() -> int:
    """Report duplicate bodies, divergent copies first.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs="*", default=["src/miri_py"])
    parser.add_argument("--min-statements", type=int, default=DEFAULT_MIN_STATEMENTS)
    args = parser.parse_args()

    found = collect(
        [pathlib.Path(p) for p in args.paths], args.min_statements
    )
    clusters = {k: v for k, v in found.items() if len(v) > 1}

    diverged = {k: v for k, v in clusters.items() if len({c for *_, c in v}) > 1}
    identical = {k: v for k, v in clusters.items() if k not in diverged}

    print(f"Duplicate bodies (>= {args.min_statements} statements)\n")
    print(f"  clusters: {len(clusters)}   sites: {sum(len(v) for v in clusters.values())}")
    print(f"  of those, ALREADY DIVERGED on a literal: {len(diverged)}\n")

    if diverged:
        print("=== diverged: same shape, different constants (rank these first) ===")
        for sites in sorted(diverged.values(), key=len, reverse=True)[:12]:
            for path, name, line, constants in sites:
                print(f"    {path}:{line}  {name}")
                print(f"        literals: {constants[:110]}")
            print()

    if identical:
        print("=== identical bodies ===")
        for sites in sorted(identical.values(), key=len, reverse=True)[:12]:
            print(f"    x{len(sites)}:")
            for path, name, line, _ in sites:
                print(f"        {path}:{line}  {name}")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
