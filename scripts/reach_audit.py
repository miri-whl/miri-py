#!/usr/bin/env python3
"""Lens 3: conditions and reaches, plus the divergent-default check.

The third shape from the encapsulation playbook, which lens 1
(derivations) and the duplicate-body sweep are blind to:

* **divergent defaults** — the same key read with different fallbacks at
  different sites. The playbook is explicit that this is where the live
  bugs hide, so it is reported first and loudest.
* **defensive reads on typed values** — `getattr`/`hasattr` against
  something the type system already guarantees.
* **multi-attribute chains** — `if x.a and x.b and x.c`, a predicate
  about one object spelled at a call site instead of on the object.
* **private reach-through** — `other._thing`, reaching past the
  interface of an object that is not `self`.

AST, not grep: regex cannot tell `self._x` from `other._x`, which is the
entire distinction — and `rg` on this machine is a shim that exits
quietly, so a grep sweep reports zero and looks like a clean bill.

Usage:
    poetry run python scripts/reach_audit.py [--paths src/miri_py]
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import sys
from typing import Final

# Chains shorter than this are ordinary conditions, not a predicate that
# wants a home on the owner.
MIN_CHAIN_LENGTH: Final[int] = 3


class _Reach(ast.NodeVisitor):
    """Collect the lens-3 shapes from one module.

    Attributes:
        path: The file being read, for reporting.
        defaults: key -> [(location, rendered default)].
        defensive: Sites reading a typed value with getattr/hasattr.
        chains: Multi-attribute predicates on a single foreign object.
        privates: Reaches into another object's private attributes.
        scope: Names bound as `self`-like in the enclosing function.
    """

    def __init__(self, path: pathlib.Path) -> None:
        """Start an empty collection for one file.

        Args:
            path: The file being read.
        """
        self.path = path
        self.defaults: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
        self.defensive: list[tuple[str, str]] = []
        self.chains: list[tuple[str, str]] = []
        self.privates: list[tuple[str, str]] = []

    def _where(self, node: ast.AST) -> str:
        """Render a source location.

        Args:
            node: The node.

        Returns:
            file:line.
        """
        return f"{self.path}:{getattr(node, 'lineno', 0)}"

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        """Record `.get(key, default)`, `getattr` and `hasattr` calls.

        Args:
            node: The call.
        """
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "get"
            and len(node.args) == 2
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            key = node.args[0].value
            try:
                default = ast.unparse(node.args[1])
            except Exception:  # pragma: no cover - unparse is total in practice
                default = "<?>"
            self.defaults[key].append((self._where(node), default))

        if isinstance(func, ast.Name) and func.id in {"getattr", "hasattr"}:
            target = node.args[0] if node.args else None
            rendered = ast.unparse(target) if target is not None else "?"
            self.defensive.append((self._where(node), f"{func.id}({rendered}, …)"))

        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:  # noqa: N802
        """Record predicates chaining several attributes of one object.

        Args:
            node: The boolean operation.
        """
        owners: list[str] = []
        for value in node.values:
            target = value.operand if isinstance(value, ast.UnaryOp) else value
            if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                owners.append(target.value.id)
        if len(owners) >= MIN_CHAIN_LENGTH and len(set(owners)) == 1:
            owner = owners[0]
            if owner not in {"self", "cls"}:
                self.chains.append((self._where(node), f"{owner}.… x{len(owners)}"))
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        """Record reaches into another object's privates.

        Args:
            node: The attribute access.
        """
        if (
            node.attr.startswith("_")
            and not node.attr.startswith("__")
            and isinstance(node.value, ast.Name)
            and node.value.id not in {"self", "cls"}
            and not node.value.id.startswith("_")
        ):
            self.privates.append(
                (self._where(node), f"{node.value.id}.{node.attr}")
            )
        self.generic_visit(node)


def audit(paths: list[pathlib.Path]) -> _Reach:
    """Run the sweep over every module under the given roots.

    Args:
        paths: Roots to walk.

    Returns:
        The merged collection.
    """
    merged = _Reach(pathlib.Path("<all>"))
    for root in paths:
        for source in sorted(root.rglob("*.py")):
            if "__pycache__" in source.parts or "agent-metadata" in source.parts:
                continue
            try:
                tree = ast.parse(source.read_text(encoding="utf-8"))
            except (OSError, SyntaxError, ValueError):
                continue
            visitor = _Reach(source)
            visitor.visit(tree)
            for key, sites in visitor.defaults.items():
                merged.defaults[key].extend(sites)
            merged.defensive.extend(visitor.defensive)
            merged.chains.extend(visitor.chains)
            merged.privates.extend(visitor.privates)
    return merged


def main() -> int:
    """Report the lens-3 findings, divergent defaults first.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs="*", default=["src/miri_py"])
    args = parser.parse_args()
    found = audit([pathlib.Path(p) for p in args.paths])

    diverged = {
        key: sites
        for key, sites in found.defaults.items()
        if len({default for _, default in sites}) > 1
    }

    print("Lens 3 — conditions and reaches\n")
    print(f"  keys read with a DIVERGENT default : {len(diverged)}")
    print(f"  defensive getattr/hasattr sites    : {len(found.defensive)}")
    print(f"  multi-attribute chains             : {len(found.chains)}")
    print(f"  private reach-through sites        : {len(found.privates)}\n")

    if diverged:
        print("=== divergent defaults — the playbook says the bugs live here ===")
        for key, sites in sorted(
            diverged.items(), key=lambda kv: -len({d for _, d in kv[1]})
        ):
            values = sorted({default for _, default in sites})
            print(f'  "{key}" read with {len(values)} different defaults: {values}')
            for where, default in sites:
                print(f"      {where}  -> {default}")
            print()

    for label, rows in (
        ("defensive reads on typed values", found.defensive),
        ("multi-attribute chains", found.chains),
        ("private reach-through", found.privates),
    ):
        if rows:
            print(f"=== {label} ===")
            for where, what in rows[:20]:
                print(f"    {where}  {what}")
            if len(rows) > 20:
                print(f"    … and {len(rows) - 20} more")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
