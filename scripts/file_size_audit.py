"""Fail on a source file past the project's ~700-line cap.

CLAUDE.md states the cap and says to "split by responsibility before
crossing it". Nothing enforced it, so two files drifted past — 722 and
713 — and the rule was fiction until something measured it. A cap that
is not measured is a preference.

The number is not sacred; the split is. A file over it is one that has
stopped having a single responsibility, and the fix is to find the seam,
not to raise the ceiling.

Run: `python scripts/file_size_audit.py [--cap 700]`
"""

from __future__ import annotations

import argparse
import pathlib
import sys
from dataclasses import dataclass

ROOTS = (pathlib.Path("src/miri_py"), pathlib.Path("miri-framework/src/miri_framework"))
DEFAULT_CAP = 700


@dataclass(frozen=True)
class Sized:
    """One file and how long it is."""

    path: str
    lines: int


def _sizes() -> list[Sized]:
    """Every source file, longest first."""
    found = [
        Sized(
            str(path.relative_to(path.parts[0] + "/" + path.parts[1])),
            len(path.read_text().splitlines()),
        )
        for path in [f for root in ROOTS for f in root.rglob("*.py")]
    ]
    return sorted(found, key=lambda s: s.lines, reverse=True)


def main() -> None:
    """Report the longest files, and fail on any over the cap."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP)
    parser.add_argument("--show", type=int, default=5)
    args = parser.parse_args()

    sizes = _sizes()
    over = [entry for entry in sizes if entry.lines > args.cap]

    print(f"  LONGEST SOURCE FILES (cap {args.cap}):")
    for entry in sizes[: args.show]:
        mark = "  OVER" if entry.lines > args.cap else ""
        print(f"    {entry.lines:>5}  {entry.path}{mark}")

    if not over:
        headroom = args.cap - sizes[0].lines if sizes else args.cap
        print(f"\n  All under the cap; {headroom} lines of headroom.")
        return

    print(
        f"\n  {len(over)} file(s) over the cap. Split by responsibility and "
        "re-export, so existing dotted paths keep working — see "
        "`core/models.py` and `implementations/_shared.py` for the shape.",
        file=sys.stderr,
    )
    raise SystemExit(1)


if __name__ == "__main__":
    main()
