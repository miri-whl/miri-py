#!/usr/bin/env python3
"""Hold each family the suite pins at its pinned coverage.

miri is the subject of the `cli`, `surface` and `consumer` families, so
the claim that it meets them rests on our own tests, each marked with
the check it pins. The map (`scripts/conformance_map.py`) reports those
marks, and an unenforced map goes stale silently: a check can lose its
last test, or a standard release can add one nobody pins. This holds
each family at a (pinned, total) pair that moves only by a deliberate
edit here.

CI and `make audits` both run this file, so the pins live in one place.

Run:
    poetry run python scripts/conformance_map_audit.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
MAP_SCRIPT: Final[Path] = REPO_ROOT / "scripts" / "conformance_map.py"

# target: (pinned, total). Moves ONLY with a deliberate change.
#
# cli 41 -> 43: 024 and 037 were held back as "conditional and not
# evaluable here". They are evaluable: 024 by asserting no SBOM claim is
# made while the condition is inapplicable, and 037 by checking every
# recorded removal is coherent for the first release. Both now have
# tests.
#
# cli 43 -> 44, by the owner's decision on December 23, 2026: standard
# 0.10.0 adds MIRI-CLIX-001 to the cli family (every describe-v2 command
# says whether it calls a model). The test that every command answers
# all four marks already checked it, and now carries its marker. The
# map groups checks by `target`, so cli holds the extension check too;
# the README's scoreboard counts the MIRI-CLI family alone, which is 43.
#
# consumer 15 -> 17: the 0.4.0 re-pin added CONSUMER-050 and 051; both
# are covered.
#
# consumer 17 -> 18: MIRI-CONSUMER-052 was implemented in 949b875, which
# updated the README scoreboard and the map's own output but not this
# pin, so the guard that exists to notice the map going stale went red
# for the one reason it should not, a check gaining coverage. The
# failure was correct and the pin was the stale thing.
PINS: Final[dict[str, tuple[int, int]]] = {
    "cli": (44, 44),
    "surface": (18, 18),
    "consumer": (18, 18),
}


def main() -> int:
    """Compare the map with the pins, and fail on any difference.

    Returns:
        0 when every family holds its pin, 1 otherwise.
    """
    completed = subprocess.run(
        [sys.executable, str(MAP_SCRIPT), "--json"],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO_ROOT,
    )
    coverage = json.loads(completed.stdout)

    by_target: dict[str, list[str]] = {}
    for check_id, entry in coverage.items():
        by_target.setdefault(entry["target"], []).append(check_id)

    failures = 0
    for target, (expected_pinned, expected_total) in PINS.items():
        ids = by_target.get(target, [])
        pinned = [check_id for check_id in ids if coverage[check_id]["tests"]]
        if len(ids) != expected_total:
            print(f"  {target}: {len(ids)} checks, pinned total {expected_total}")
            failures += 1
        if len(pinned) != expected_pinned:
            unpinned = sorted(set(ids) - set(pinned))
            print(
                f"  {target}: {len(pinned)} pinned, expected {expected_pinned}; "
                f"unpinned: {unpinned}"
            )
            failures += 1
        print(f"  {target}: {len(pinned)}/{len(ids)} pinned")

    if failures:
        print(
            "\n  The map moved. If the change is deliberate, edit PINS in "
            "scripts/conformance_map_audit.py and say why beside it."
        )
        return 1
    print("  conformance map holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
