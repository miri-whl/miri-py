#!/usr/bin/env python3
"""Count rules by operator; the declarative floor only rises.

Stage B of phase 0.6 made each check's verification a rule file naming
an operator. `native` is the escape hatch — a hand-written Python
implementation behind the standard contract — and it is legitimate
forever for checks that are real algorithms. What must not happen is
drift *backwards*: a check that became data quietly becoming code again
would un-share it with every other implementation reading the same rule
files. So the declarative count is a floor, the exact inverse of the
six falling ceilings beside it in CI.

Reads the rule files directly from disk; imports nothing from miri_py,
so a broken kernel cannot break the audit that reports on it.

Run:
    poetry run python scripts/declarative_audit.py            # report
    poetry run python scripts/declarative_audit.py --floor 4  # gate
"""

from __future__ import annotations

import argparse
import pathlib
import sys
from collections import Counter
from typing import Final

import yaml

RULES_DIR: Final[pathlib.Path] = pathlib.Path("src/miri_py/features/score/engine/policy/rules")
OPERATOR_NATIVE: Final[str] = "native"


def main() -> int:
    """Report, and fail when the declarative count fell below the floor."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--floor", type=int, default=None)
    args = parser.parse_args()

    operators: Counter[str] = Counter()
    for path in sorted(RULES_DIR.rglob("*.yaml")):
        document = yaml.safe_load(path.read_text())
        operators[document["rule"]["operator"]] += 1

    total = sum(operators.values())
    declarative = total - operators.get(OPERATOR_NATIVE, 0)
    print(
        f"  {total} rules: {declarative} declarative, "
        f"{operators.get(OPERATOR_NATIVE, 0)} native"
    )
    for operator, count in sorted(operators.items()):
        print(f"    {count:>3}  {operator}")

    if args.floor is None:
        return 0
    if declarative < args.floor:
        print(
            f"\n  Below the floor ({declarative} < {args.floor}). A check "
            "that was data has become code again - it is no longer shared "
            "with implementations that read the rule files. Migrate it "
            "back, or lower the floor only with a recorded reason.",
            file=sys.stderr,
        )
        return 1
    if declarative > args.floor:
        print(f"  Above the floor ({declarative} > {args.floor}) - raise it.")
        return 0
    print(f"  Holds at {args.floor}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
