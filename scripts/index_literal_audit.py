"""String literals used as a key, not as text.

Run: `python scripts/index_literal_audit.py --ceiling N`

The misspellings this project has hit were never in displayed text.
They were in *lookup position*: a literal used to index a mapping,
compare against a typed value, or test membership in a set. Those fail
silently — the key is absent, the comparison is false, the membership
test never matches — and nothing says a word.

    d["literal"]          subscript
    d.get("literal")      lookup with a default that hides the miss
    x == "literal"        comparison against a value declared elsewhere
    x in {"a", "b"}       membership in a closed set
    getattr(o, "literal") attribute by name

Displayed text is deliberately excluded: an f-string, a console message
or a docstring cannot be misspelt into silence, only into a typo a
reader sees.
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import sys
from collections import Counter
from dataclasses import dataclass

ROOTS = (pathlib.Path("src/miri_py"), pathlib.Path("miri-framework/src/miri_framework"))
MIN_LEN = 2


@dataclass(frozen=True)
class Site:
    path: str
    line: int
    form: str  # subscript | get | eq | member | getattr
    literal: str
    context: str


def _walk(path: pathlib.Path) -> list[Site]:
    source = path.read_text()
    tree = ast.parse(source)
    lines = source.splitlines()
    rel = str(path.relative_to(path.parts[0] + "/" + path.parts[1]))
    sites: list[Site] = []

    def add(node: ast.AST, form: str, literal: str) -> None:
        line = getattr(node, "lineno", 0)
        text = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        sites.append(Site(rel, line, form, literal, text[:88]))

    def is_str(node: ast.expr) -> bool:
        return isinstance(node, ast.Constant) and isinstance(node.value, str)

    def is_entry_point_guard(node: ast.Compare, comparator: ast.expr) -> bool:
        """`__name__ == "__main__"` — a language idiom, not a data key.

        This audit exists because a wrong key fails SILENTLY: the lookup
        misses, the comparison is false, and nothing says so. The
        entry-point guard cannot fail that way — it is the only spelling
        Python accepts, and a wrong one means the script visibly does
        nothing. Counting it taxes every runnable example the standard
        asks a package to ship.
        """
        return (
            getattr(comparator, "value", None) == "__main__"
            and isinstance(node.left, ast.Name)
            and node.left.id == "__name__"
        )

    for node in ast.walk(tree):
        # d["literal"]
        if isinstance(node, ast.Subscript) and is_str(node.slice):
            value = node.slice.value  # type: ignore[attr-defined]
            if len(value) >= MIN_LEN:
                add(node, "subscript", value)
        # d.get("literal") / getattr(o, "literal")
        elif isinstance(node, ast.Call):
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr in ("get", "pop", "setdefault")
                and node.args
                and is_str(node.args[0])
            ):
                add(node, "get", node.args[0].value)  # type: ignore[attr-defined]
            elif (
                isinstance(func, ast.Name)
                and func.id in ("getattr", "hasattr", "setattr")
                and len(node.args) >= 2
                and is_str(node.args[1])
            ):
                add(node, "getattr", node.args[1].value)  # type: ignore[attr-defined]
        # x == "literal" / x in {"a", "b"}
        elif isinstance(node, ast.Compare):
            for op, comparator in zip(node.ops, node.comparators, strict=True):
                if isinstance(op, ast.Eq | ast.NotEq) and is_str(comparator):
                    if is_entry_point_guard(node, comparator):
                        continue
                    add(node, "eq", comparator.value)  # type: ignore[attr-defined]
                elif isinstance(op, ast.In | ast.NotIn) and isinstance(
                    comparator, ast.Set | ast.Tuple | ast.List
                ):
                    for element in comparator.elts:
                        if is_str(element):
                            add(node, "member", element.value)  # type: ignore[attr-defined]
    return sites


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ceiling",
        type=int,
        default=None,
        help="fail when the count exceeds this, as the untyped audit does",
    )
    parser.add_argument("--detail", action="store_true", help="list every site")
    args = parser.parse_args()

    sites = [
        s
        for p in sorted([f for root in ROOTS for f in root.rglob("*.py")])
        for s in _walk(p)
    ]
    print(f"  STRING LITERALS IN INDEX POSITION: {len(sites)}\n")
    print("  by form")
    for form, n in Counter(s.form for s in sites).most_common():
        print(f"    {n:4}  {form}")
    print("\n  by file (top 15)")
    for path, n in Counter(s.path for s in sites).most_common(15):
        print(f"    {n:4}  {path}")

    if args.detail:
        print()
        for site in sites:
            print(
                f"    {site.path}:{site.line:<5} {site.form:<9} "
                f"{site.literal!r:<26} {site.context}"
            )

    if args.ceiling is None:
        return
    if len(sites) > args.ceiling:
        print(
            f"\n  Above the ceiling ({len(sites)} > {args.ceiling}). A literal "
            "in index position fails silently: the key is absent, the "
            "comparison is false, the membership test never matches. Name "
            "the value where it is declared and compare against that.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if len(sites) < args.ceiling:
        print(f"  Under the ceiling ({len(sites)} < {args.ceiling}) - lower it.")
        return
    print(f"  Holds at {args.ceiling}.")


if __name__ == "__main__":
    main()


def detail() -> None:
    sites = [
        s
        for p in sorted([f for root in ROOTS for f in root.rglob("*.py")])
        for s in _walk(p)
    ]
    for s in sites:
        print(f"{s.path}:{s.line:<5} {s.form:<9} {s.literal!r:<26} {s.context}")
