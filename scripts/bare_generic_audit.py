"""Fail on a container annotation that says nothing about its contents.

`-> tuple`, `items: list` and `data: dict` are complete annotations to
mypy and to `untyped_audit.py`, and each means `Any` inside: every value
taken out of one is unchecked. `WheelContext.agent_metadata_json` was
declared `-> tuple`, so all thirty callers handled an `Any` document and
re-tested its shape by hand (docs/project/type-sweep/plan.md).

A finding is a container type used in an annotation without its
parameters: `dict`, `list`, `tuple`, `set`, `frozenset`, `type`, and the
`typing` and `collections.abc` names for them. Say what it holds:
`tuple[JsonDocument | None, str | None]`, or a model.

Run: `poetry run python scripts/bare_generic_audit.py [--ceiling N]`
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TREES = (
    ROOT / "src" / "miri_py",
    ROOT / "miri-framework" / "src" / "miri_framework",
)
CONTAINERS = frozenset(
    {
        "dict",
        "list",
        "tuple",
        "set",
        "frozenset",
        "type",
        "Dict",
        "List",
        "Tuple",
        "Set",
        "FrozenSet",
        "Type",
        "Mapping",
        "MutableMapping",
        "Sequence",
        "MutableSequence",
        "Iterable",
        "Iterator",
        "Collection",
        "Callable",
    }
)
TOP_FILES = 15
# `_miri.py` is the discovery module generate writes into every producer's
# package, from `templates/discovery_module.py.tmpl`; these two copies are
# its output. A finding in a copy is a finding in the template, and no audit
# reads the template, because it is not a `.py` file. So the template has a
# test of its own (tests/unit/core/generation/test_templates.py), which
# holds the module it writes to `dict[str, Any]`, mypy --strict and ruff,
# and the copies are not counted here, in `untyped_audit.py`,
# `raw_json_dict_audit.py` or `house-rules.toml`.
GENERATED = frozenset({"_miri.py"})


@dataclass(frozen=True)
class Bare:
    """One bare container in an annotation.

    Attributes:
        path: The file, relative to the repository.
        line: Where the annotation is.
        name: The container named without its parameters.
        annotation: The whole annotation, as written.
    """

    path: str
    line: int
    name: str
    annotation: str


def _annotations(tree: ast.AST) -> list[ast.expr]:
    """Every annotation in a module: arguments, returns and assignments.

    Args:
        tree: The parsed module.

    Returns:
        The annotation expressions.
    """
    found: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) or isinstance(node, ast.arg) and node.annotation is not None:
            found.append(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.returns is not None:
                found.append(node.returns)
    return found


def _bare_names(annotation: ast.expr) -> list[str]:
    """The containers an annotation names without parameters.

    A string annotation is parsed and read the same way.

    Args:
        annotation: One annotation expression.

    Returns:
        The bare container names in it.
    """
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            return []
    subscripted = {
        id(node.value)
        for node in ast.walk(annotation)
        if isinstance(node, ast.Subscript)
    }
    names: list[str] = []
    for node in ast.walk(annotation):
        if id(node) in subscripted:
            continue
        if isinstance(node, ast.Name) and node.id in CONTAINERS:
            names.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in CONTAINERS:
            names.append(node.attr)
    return names


def collect() -> list[Bare]:
    """Every bare container annotation in the two source trees.

    Returns:
        The findings, by file and line.
    """
    found: list[Bare] = []
    for tree in TREES:
        for path in sorted(tree.rglob("*.py")):
            if path.name in GENERATED:
                continue
            module = ast.parse(path.read_text(encoding="utf-8"))
            for annotation in _annotations(module):
                for name in _bare_names(annotation):
                    found.append(
                        Bare(
                            str(path.relative_to(ROOT)),
                            annotation.lineno,
                            name,
                            ast.unparse(annotation),
                        )
                    )
    return found


def main() -> None:
    """Report bare container annotations, and gate them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ceiling", type=int, default=None, help="fail when the count exceeds this"
    )
    args = parser.parse_args()

    found = collect()
    print(f"  BARE CONTAINER ANNOTATIONS: {len(found)}\n")
    for path, n in Counter(bare.path for bare in found).most_common(TOP_FILES):
        print(f"    {n:4}  {path}")
    if found:
        print()
    for bare in found:
        print(f"    {bare.path}:{bare.line:<5} {bare.name:<10} {bare.annotation}")

    if args.ceiling is None:
        return
    if len(found) > args.ceiling:
        print(
            f"\n  Above the ceiling ({len(found)} > {args.ceiling}). Say what "
            "the container holds, or use a model.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if len(found) < args.ceiling:
        print(f"\n  Under the ceiling ({len(found)} < {args.ceiling}) - lower it.")
        return
    print(f"\n  Holds at {args.ceiling}.")


if __name__ == "__main__":
    main()
