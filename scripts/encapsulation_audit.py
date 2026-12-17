#!/usr/bin/env python3
"""Find derivations that live outside the object that owns the data.

Reports the four shapes from `tell-dont-ask.mdc`: selection, iteration,
aggregation and mutation over another object's collection.

AST rather than grep, for two reasons. Regex over source cannot tell
`self.entries` from `other.entries`, which is the whole distinction — and
`rg` on this machine is a shim that resolves to `command not found` and
exits quietly, so a grep-based audit reported zero violations and looked
like a clean bill. A tool that returns nothing when it fails is worse
than no tool.

Usage:
    poetry run python scripts/encapsulation_audit.py [--paths src/miri_py]
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import sys
from typing import Final

# Attribute names that read as "a collection this object owns". Tune per
# domain; a name absent here is a violation this audit will not see.
OWNED_COLLECTIONS: Final[frozenset[str]] = frozenset(
    {
        "items",
        "entries",
        "rows",
        "results",
        "children",
        "findings",
        "symbols",
        "documents",
        "steps",
        "outcomes",
        "packages",
        "violations",
        "antipatterns",
        "checks",
        "errors",
        "warnings",
        "suggestions",
        "advisory_sources",
        "test_patterns",
        "test_doubles",
        "nodes",
        "edges",
        "patterns",
        "definitions",
        "releases",
        "deprecated",
    }
)

MUTATORS: Final[frozenset[str]] = frozenset(
    {"append", "extend", "clear", "pop", "insert", "remove"}
)

# Names that are the object itself, so reaching into them is not reaching out.
SELF_NAMES: Final[frozenset[str]] = frozenset({"self", "cls"})


def owner_of(node: ast.expr) -> tuple[str, str] | None:
    """The (object, attribute) pair an expression reads, when it is one.

    Args:
        node: Any expression node.

    Returns:
        The pair for `name.attr`, or None for anything else. Deliberately
        shallow: `a.b.c` is not reported, because the owner is ambiguous
        and a false positive costs more here than a miss.
    """
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.value.id, node.attr
    return None


def audit(paths: list[pathlib.Path]) -> tuple[collections.Counter, dict]:
    """Walk every module and collect violations.

    Args:
        paths: Roots to search.

    Returns:
        (counts by shape, sites keyed by `owner.attribute`).
    """
    shapes: collections.Counter = collections.Counter()
    sites: dict[str, list[str]] = collections.defaultdict(list)

    for path in _sources(paths):
        if "/data/" in str(path):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            found = _violation(node)
            if found is None:
                continue
            shape, owner, line = found
            shapes[shape] += 1
            sites[owner].append(f"{path}:{line} {shape}")
    return shapes, sites


def _sources(paths: list[pathlib.Path]) -> list[pathlib.Path]:
    """The Python files the given paths name.

    A file is itself; a directory is every `.py` under it. Only
    directories were searched, so a file named on the command line
    matched nothing and the audit reported a clean 0: the silent empty
    answer this script's docstring warns about.

    Args:
        paths: Files and directories to audit.

    Returns:
        The source files, sorted, each once.

    Raises:
        SystemExit: When a path does not exist, rather than reporting a
            clean audit of nothing.
    """
    found: set[pathlib.Path] = set()
    for path in paths:
        if not path.exists():
            raise SystemExit(f"no such path: {path}")
        found.update(path.rglob("*.py") if path.is_dir() else [path])
    return sorted(found)


def _violation(node: ast.AST) -> tuple[str, str, int] | None:
    """Classify one node, if it reaches into another object's collection.

    Args:
        node: The node to classify.

    Returns:
        (shape, "owner.attribute", line), or None. The line is returned
        rather than read off the node by the caller: `ast.comprehension`
        carries no `lineno`, and reaching for one with `getattr` would be
        the very smell this script exists to find.
    """
    owner = None
    shape = ""
    line = 0
    if isinstance(node, ast.comprehension):
        owner = owner_of(node.iter)
        shape = "selection" if node.ifs else "iteration"
        line = node.iter.lineno
    elif isinstance(node, ast.For):
        owner = owner_of(node.iter)
        shape = "for-loop"
        line = node.lineno
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in MUTATORS
    ):
        owner = owner_of(node.func.value)
        shape = "MUTATION"
        line = node.lineno

    if owner is None or owner[1] not in OWNED_COLLECTIONS:
        return None
    if owner[0] in SELF_NAMES:
        return None
    return shape, f"{owner[0]}.{owner[1]}", line


def main() -> int:
    """Report the audit.

    Returns:
        0 always — this reports, it does not gate. Gating on a count
        would freeze the number rather than drive it down.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs="*", default=["src/miri_py"])
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument(
        "--sites", action="store_true", help="List every site, file and line."
    )
    args = parser.parse_args()

    shapes, sites = audit([pathlib.Path(p) for p in args.paths])
    total = sum(shapes.values())

    print("Encapsulation audit — derivations living outside their owner\n")
    for shape, count in shapes.most_common():
        marker = "  <- the worst one" if shape == "MUTATION" else ""
        print(f"  {shape:<12} {count:>4}{marker}")
    print(f"\n  total: {total}\n")

    if sites:
        print("Worst owners by site count:")
        for owner, found in sorted(sites.items(), key=lambda kv: -len(kv[1]))[
            : args.top
        ]:
            files = collections.Counter(
                pathlib.Path(entry.split(":")[0]).name for entry in found
            )
            print(f"  {owner:<32} {len(found):>3}  {dict(files)}")
        if args.sites:
            print()
            for entry in sorted(e for found in sites.values() for e in found):
                print(f"  {entry}")
        print("\nTriage: existing-method swaps first, then near-identical")
        print("duplicates (diff them strictly), then worst owners by count.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
