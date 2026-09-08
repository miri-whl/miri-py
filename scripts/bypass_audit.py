#!/usr/bin/env python3
"""Find owner methods that callers re-implement by hand.

The playbook's highest-yield query, and the one the other sweeps cannot
run: for every owner method an earlier pass created, look for its body
inlined somewhere else. Every hit is a method nobody routes through, and
a method nobody routes through protects nothing.

The duplicate-body sweep misses these by construction — it requires
three statements to avoid noise, and an owner method is usually one
expression. This one goes the other way: it takes each short method's
single expression and asks where else that exact shape appears.

Names are erased before comparing, so `self.names` in the owner and
`archive.names` at a call site match. Constants are kept, because an
inlined copy that differs only in a literal is the divergent-default
archetype rather than a plain bypass.

The walking lives in `_ast_walk`. This file used to do it itself, twice,
and `find_bypasses` reached five nested `for` loops — root, file, class,
method, node — for what is one question about one node.

Usage:
    poetry run python scripts/bypass_audit.py [--paths src/miri_py]
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import sys
from typing import Final

from _ast_walk import Method, methods, shape, size
from collections.abc import Iterator
from typing import NamedTuple

# Below this an expression is too small to be distinctive: `self.x`,
# `len(self.y)` and the like collide everywhere and mean nothing.
MIN_NODES: Final[int] = 8


def _owner_expression(method: Method) -> ast.expr | None:
    """The single expression a short owner method returns.

    Args:
        method: The method to inspect.

    Returns:
        Its returned expression, or None when the method is not a
        one-expression derivation or is too small to be distinctive.
    """
    body = method.body()
    if len(body) != 1 or not isinstance(body[0], ast.Return):
        return None
    expression = body[0].value
    if expression is None or size(expression) < MIN_NODES:
        return None
    return expression


def collect_owners(roots: list[pathlib.Path]) -> dict[str, Method]:
    """Fingerprint every short method's returned expression.

    Args:
        roots: Directories to walk.

    Returns:
        fingerprint -> the method that owns it.
    """
    owners: dict[str, Method] = {}
    for method in methods(roots):
        expression = _owner_expression(method)
        if expression is not None:
            owners[shape(expression)] = method
    return owners


def _candidates(method: Method) -> Iterator[ast.AST]:
    """Expressions inside a method big enough to be a bypass.

    Args:
        method: The method to scan.

    Yields:
        Each candidate expression.
    """
    for node in ast.walk(method.node):
        if isinstance(node, ast.Call | ast.Compare | ast.ListComp | ast.BoolOp):
            if size(node) >= MIN_NODES:
                yield node


class Findings(NamedTuple):
    """What a sweep found, split by what it means.

    Attributes:
        bypasses: An owner's body inlined inside a differently-named
            method. This is the finding — a method nobody routes through
            protects nothing.
        families: The same body in several methods that share a NAME.
            Not a bypass: `Foo.to_wire` and `Bar.to_wire` implementing
            one interface identically is a candidate for a shared base,
            which is a different and much weaker signal.
    """

    bypasses: dict[str, list[str]]
    families: dict[str, list[str]]


def find_bypasses(roots: list[pathlib.Path], owners: dict[str, Method]) -> Findings:
    """Find expressions elsewhere matching an owner method's body.

    The split matters. An earlier cut of this excluded any method whose
    name was a *suffix* of the owner's qualified name — so `Foo.to_wire`
    silently skipped every other `to_wire`, and the sweep under-reported
    by an order of magnitude. Reporting them all instead makes the real
    bypasses unfindable, so they are separated rather than filtered.

    Args:
        roots: Directories to walk.
        owners: Fingerprints from `collect_owners`.

    Returns:
        The findings, bypasses first.
    """
    bypasses: dict[str, list[str]] = collections.defaultdict(list)
    families: dict[str, list[str]] = collections.defaultdict(list)

    for method in methods(roots):
        for node in _candidates(method):
            owner = owners.get(shape(node))
            if owner is None or owner.node is method.node:
                continue
            bucket = (
                families if owner.node.name == method.node.name else bypasses
            )
            bucket[f"{owner.qualified}  ({owner.location})"].append(
                f"{method.path}:{node.lineno}  in {method.node.name}"
            )
    return Findings(dict(bypasses), dict(families))


def main() -> int:
    """Report owner methods with hand-written equivalents elsewhere.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs="*", default=["src/miri_py"])
    args = parser.parse_args()
    roots = [pathlib.Path(p) for p in args.paths]

    owners = collect_owners(roots)
    found = find_bypasses(roots, owners)

    print("Bypassed owner methods\n")
    print(f"  single-expression owner methods fingerprinted : {len(owners)}")
    print(f"  owners inlined inside a DIFFERENT method      : {len(found.bypasses)}")
    print(f"  same body across methods sharing a name       : {len(found.families)}\n")

    if found.bypasses:
        print("=== bypasses: the owner exists and the caller wrote it out again ===")
        for owner, sites in sorted(found.bypasses.items(), key=lambda kv: -len(kv[1])):
            print(f"  {owner}")
            for site in sites:
                print(f"      re-implemented at {site}")
            print()

    if found.families:
        print("=== families: one interface, identical implementations ===")
        print("    Not bypasses. A candidate for a shared base, no more.")
        for owner, sites in sorted(found.families.items(), key=lambda kv: -len(kv[1]))[:5]:
            print(f"  {owner}  x{len(sites)}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
