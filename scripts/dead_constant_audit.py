"""Constants nobody imports, found by resolving imports not matching names.

Matching a bare name across the tree reports a constant as used when a
*different* constant elsewhere happens to share its name. Both this
project's constants packages declare `DIR_DOCS`, `FILE_EXT_JSON` and a
dozen others, so a name-based sweep called every one of them live.

This resolves each `from ... import X` to an absolute module and asks
who imports *this* module's X, plus whether the declaring file uses it
itself.
"""

from __future__ import annotations

import ast
import pathlib
import sys
from collections import defaultdict

PACKAGES = ("miri_py.constants", "miri_py.linter.constants")


def _module_of(path: pathlib.Path) -> str:
    parts = path.with_suffix("").parts
    if parts and parts[0] == "src":
        parts = parts[1:]
    return ".".join(parts)


def _imported_names() -> dict[str, set[str]]:
    """Module -> the names anything imports from it."""
    found: dict[str, set[str]] = defaultdict(set)
    for root in (pathlib.Path("src"), pathlib.Path("tests")):
        for path in root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text())
            except SyntaxError:
                continue
            pkg = _module_of(path).rsplit(".", 1)[0]
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom):
                    continue
                if node.level:
                    base = pkg.split(".")
                    up = node.level - 1
                    base = base[: len(base) - up] if up else base
                    mod = ".".join(base + ([node.module] if node.module else []))
                else:
                    mod = node.module or ""
                for alias in node.names:
                    found[mod].add(alias.name)
                    # A package import can re-export from a submodule.
                    found[f"{mod}.*"].add(alias.name)
    return found


def main() -> None:
    imported = _imported_names()
    total = dead_total = 0
    for pkg_name in PACKAGES:
        pkg = pathlib.Path("src") / pkg_name.replace(".", "/")
        for path in sorted(pkg.glob("*.py")):
            if path.name == "__init__.py":
                continue
            module = _module_of(path)
            src = path.read_text()
            tree = ast.parse(src)
            wanted = imported.get(module, set()) | imported.get(f"{pkg_name}", set())
            dead = []
            for node in tree.body:
                if not isinstance(node, ast.AnnAssign):
                    continue
                if not isinstance(node.target, ast.Name):
                    continue
                name = node.target.id
                total += 1
                if name in wanted:
                    continue
                start, end = node.lineno, node.end_lineno or node.lineno
                internal = any(
                    name in line and not (start <= i <= end)
                    for i, line in enumerate(src.splitlines(), 1)
                )
                if not internal:
                    dead.append(name)
            if dead:
                dead_total += len(dead)
                print(f"  {module}: {len(dead)} nobody imports")
                for name in dead:
                    print(f"      {name}")
    print(f"\n  {total} constants, {dead_total} nobody imports")
    if "--ceiling" in sys.argv and dead_total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
