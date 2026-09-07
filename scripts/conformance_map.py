#!/usr/bin/env python3
"""Report which standard checks our test suite pins, per family.

miri-py implements a scorer for `python-wheel` only. For `cli`, `surface`,
and `consumer` miri-py is the SUBJECT — the conformance claim rests on our
own tests until those scorers exist. This report is what keeps that claim
honest: it lists, per family, which check ids a test actually pins and
which are unclaimed. The unclaimed list IS the remaining work.

Claims come from `@pytest.mark.conformance("MIRI-CLI-032")`; pytest
collection rejects any id no vendored family defines, so this report can
undercount but never overcount.

Usage:
    poetry run python scripts/conformance_map.py
    poetry run python scripts/conformance_map.py --json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
UNCLAIMED_PREVIEW: Final[int] = 6


def collect_claims() -> dict[str, dict]:
    """Collect conformance claims by running pytest collection.

    Returns:
        The claims payload: check id -> {target, tests}.

    Raises:
        SystemExit: When collection fails (e.g. a stale claim).
    """
    with tempfile.TemporaryDirectory() as workdir:
        destination = Path(workdir) / "claims.json"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests",
                "--collect-only",
                "-q",
                "-p",
                "no:cacheprovider",
                f"--conformance-map={destination}",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        if not destination.is_file():
            print(result.stdout[-4000:], file=sys.stderr)
            print(result.stderr[-2000:], file=sys.stderr)
            raise SystemExit("conformance collection failed")
        return json.loads(destination.read_text())["claims"]


def main() -> int:
    """Print the per-family conformance coverage report.

    Returns:
        Process exit code (always 0; this reports, it does not gate).
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the raw map as JSON")
    args = parser.parse_args()

    sys.path.insert(0, str(REPO_ROOT / "src"))
    from miri_py.linter.checks.families import CheckTarget, checks_for

    claims = collect_claims()
    if args.json:
        # Every check in every family, not only the pinned ones. The
        # unclaimed list IS the remaining work, and a JSON view that
        # omitted it could not answer the question a gate needs to ask:
        # coverage as a fraction. Reporting 41 pinned is meaningless if
        # the denominator moved because upstream added a check.
        complete: dict[str, dict[str, object]] = {}
        for target in CheckTarget:
            for check_id in checks_for(target).ids():
                claimed = claims.get(check_id)
                complete[check_id] = {
                    "target": target.value,
                    "tests": claimed["tests"] if claimed else [],
                }
        print(json.dumps(dict(sorted(complete.items())), indent=2))
        return 0

    print("Conformance coverage — check ids pinned by our own tests\n")
    for target in CheckTarget:
        family = checks_for(target)
        ids = family.ids()
        claimed = {check_id for check_id in ids if check_id in claims}
        unclaimed = [check_id for check_id in ids if check_id not in claims]
        must_unclaimed = [
            check_id for check_id in family.must_ids() if check_id not in claims
        ]
        percent = 100.0 * len(claimed) / len(ids) if ids else 100.0
        print(
            f"  {target.value:<14} {len(claimed):>3}/{len(ids):<3} pinned "
            f"({percent:5.1f}%)   unpinned MUSTs: {len(must_unclaimed)}"
        )
        if unclaimed:
            preview = ", ".join(unclaimed[:UNCLAIMED_PREVIEW])
            more = (
                f", +{len(unclaimed) - UNCLAIMED_PREVIEW} more"
                if len(unclaimed) > UNCLAIMED_PREVIEW
                else ""
            )
            print(f"       unpinned: {preview}{more}")
    print(
        "\n  python-wheel is scored by `miri score`, not by these pins; the "
        "other three\n  families are ours to satisfy until their scorers exist."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
