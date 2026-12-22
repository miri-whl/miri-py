#!/usr/bin/env python3
"""Run miri's CLI rules against another program, as a stand-in for step J3.

`miri conformance --family cli` judges only miri today: its subject is fixed in
`src/miri_py/miri.yaml`. Until J3 adds `--subject`, this probe swaps the subject
in memory, runs the same rules, and prints one line per check. It edits no file.

The rules still carry the miri-only assumptions J3 removes, so a low count here
measures the rules as much as the program.

Usage:
    poetry run python scripts/probe_cli_subject.py <argv of the program...>
    poetry run python scripts/probe_cli_subject.py --core <argv...>

`--core` drops the three rules that belong to Miri Full (025, 029 and 033), as
`standards/cli/linter-checklist.md` defines the Core profile.
"""

from __future__ import annotations

import dataclasses
import sys
from typing import Final

import miri_framework.config as framework_config
import miri_py  # noqa: F401  (importing it loads miri.yaml into the framework config)
from miri_framework.engine.runner import run_family_checks

FAMILY: Final[str] = "cli"
CORE_FLAG: Final[str] = "--core"
#: The Core profile, by check number, as `standards/cli/linter-checklist.md`
#: defines it: 001 to 024 and 039 to 043. Numbers, not ids, so a check is
#: never named by its spelling here.
CORE_NUMBERS: Final[frozenset[int]] = frozenset((*range(1, 25), *range(39, 44)))
PASSED: Final[frozenset[str]] = frozenset({"pass", "passed"})
SKIPPED: Final[frozenset[str]] = frozenset({"skip", "skipped"})
MESSAGE_WIDTH: Final[int] = 110


def point_family_at(subject: tuple[str, ...]) -> None:
    """Replace the CLI family's configured subject, in memory only.

    Args:
        subject: The argv that starts the program under judgment.
    """
    current = framework_config._current
    families = dict(current.families)
    families[FAMILY] = dataclasses.replace(families[FAMILY], subject=subject)
    framework_config._current = dataclasses.replace(current, families=families)


def main(argv: list[str]) -> int:
    """Run the rules and print a line per check, then the count.

    Args:
        argv: The command-line arguments after the script name.

    Returns:
        0 when every rule run passed, 1 otherwise, 2 on a usage error.
    """
    core = CORE_FLAG in argv
    subject = tuple(arg for arg in argv if arg != CORE_FLAG)
    if not subject:
        print(__doc__, file=sys.stderr)
        return 2
    point_family_at(subject)

    passed = total = 0
    for outcome in run_family_checks(FAMILY):
        row = outcome.model_dump(mode="json")
        check_id = row.get("check_id") or row.get("id")
        status = row.get("status")
        if status in SKIPPED:
            continue
        if core and int(str(check_id).rsplit("-", 1)[-1]) not in CORE_NUMBERS:
            continue
        violations = row.get("violations") or row.get("violation_detail") or []
        message = violations[0].get("message", "")[:MESSAGE_WIDTH] if violations else ""
        print(check_id, status, message, sep=" | ")
        total += 1
        passed += status in PASSED
    print("PASS", passed, "of", total)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
