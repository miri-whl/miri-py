#!/usr/bin/env python3
"""Find domain predicates spelled at call sites instead of owned by a type.

The shape two live bugs took this week:

* `path.suffix == ".whl"` at thirteen sites, in two forms that disagreed
  for a directory named `x.whl`. The owner existed but sat on a class the
  analyzers do not inherit from, so each wrote its own.
* `package_info.package_type == "installed_package"` compared against
  rule definitions saying `"installed"`. Zero of sixteen rules matched an
  installed package, silently.

Both are one shape: a *question about a domain concept*, answered by
comparing a literal at the call site rather than by asking the thing that
knows. Spread it far enough and the copies stop agreeing.

This groups every literal comparison by what is being tested and what it
is tested against, and reports the ones spanning several files. Crossing
a file boundary is the signal — one class comparing its own field twice
is fine; six modules comparing the same field is a vocabulary with no
home.

Usage:
    poetry run python scripts/spilled_logic.py [--min-files 2]
"""

from __future__ import annotations

import argparse
import ast
import collections
import pathlib
import re
import sys
from typing import Final

from _ast_walk import modules

# Comparisons that carry no domain meaning: emptiness, length, None.
IGNORED_LITERALS: Final[frozenset[object]] = frozenset({0, 1, "", None, True, False})


def _subject(node: ast.expr) -> str:
    """What a comparison is about, with the variable name normalised.

    The variable is erased so `wheel_path.suffix` and
    `package_path.suffix` group together — they ask the same question of
    the same kind of thing. Everything else is kept, because
    `x.suffix` and `x.name.lower()` are different questions and merging
    them turns the report into a catch-all.

    Args:
        node: The left side of the comparison.

    Returns:
        The rendered subject, or empty when it is a bare name or literal
        and so carries no domain meaning on its own.
    """
    if isinstance(node, ast.Name | ast.Constant):
        return ""
    rendered = ast.unparse(node)
    # Erase the root identifier only: the first token before a dot.
    return re.sub(r"^[A-Za-z_][A-Za-z0-9_]*\.", "<obj>.", rendered)


def _tests(tree: ast.Module) -> list[tuple[str, str]]:
    """Every literal comparison in a module.

    Args:
        tree: The parsed module.

    Returns:
        (what is tested, what it is tested against) pairs.
    """
    found: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare) or len(node.comparators) != 1:
            continue
        right = node.comparators[0]
        if not isinstance(right, ast.Constant) or right.value in IGNORED_LITERALS:
            continue
        subject = _subject(node.left)
        if not subject:
            continue
        found.append((subject, repr(right.value)))
    return found


def main() -> int:
    """Report predicates spread across files.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", nargs="*", default=["src/miri_py"])
    parser.add_argument("--min-files", type=int, default=2)
    args = parser.parse_args()

    subjects: dict[str, set[pathlib.Path]] = collections.defaultdict(set)
    values: dict[str, set[str]] = collections.defaultdict(set)
    for path, tree in modules([pathlib.Path(p) for p in args.paths]):
        for subject, literal in _tests(tree):
            subjects[subject].add(path)
            values[subject].add(literal)

    spread = {
        subject: files
        for subject, files in subjects.items()
        if len(files) >= args.min_files
    }

    print("Domain predicates spelled at call sites\n")
    print(f"  attributes compared to a literal : {len(subjects)}")
    print(f"  spanning {args.min_files}+ files            : {len(spread)}\n")

    for subject, files in sorted(spread.items(), key=lambda kv: -len(kv[1])):
        literals = sorted(values[subject])
        print(f"  {subject}  — {len(files)} files, {len(literals)} distinct values")
        print(f"      values: {', '.join(literals[:8])}")
        for path in sorted(files):
            print(f"      {path}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
