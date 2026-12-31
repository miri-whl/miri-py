"""Fail when a release drops a public name nobody accepted dropping.

`miri score --previous-release` compares a wheel with the release before
it, and one of its checks reports every public name that went without a
deprecation. No CI job passed the option, so miri dropped names in two
releases and nothing said so.

The owner sometimes accepts a removal, as for the unused names 0.14.0
drops. `scripts/accepted_removals.json` holds those names and the
release they were compared with. A name outside the list fails this
audit. The list answers for one comparison only: once a newer release
is out, its names no longer count and the list starts again.

Run through `make compare-release`, which fetches the previous release
and scores against it. After the owner accepts new removals, run
`make compare-release ACCEPT=1` to write the list again.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Final

from packaging.utils import parse_wheel_filename
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.engine.skips import SkipReason

ACCEPTED_FILE: Final[Path] = Path(__file__).with_name("accepted_removals.json")
#: The statuses that mean the check compared the two wheels.
ASSESSED: Final[frozenset[str]] = frozenset({"pass", "fail"})
REMOVED_NAME: Final[re.Pattern[str]] = re.compile(r"public interface '([^']+)' removed")


class ComparisonError(Exception):
    """The report doesn't say which names the release removed."""


class Violation(BaseModel):
    """One finding of a check, as the score report writes it.

    Attributes:
        message: What the check found.
    """

    model_config = ConfigDict(frozen=True)

    message: str


class Outcome(BaseModel):
    """One check's outcome, as the score report writes it.

    Attributes:
        id: The check's id.
        status: Whether it passed, failed or was skipped.
        skip_reason: Why it was skipped.
        violation_detail: Its findings.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    status: str
    skip_reason: str | None = None
    violation_detail: tuple[Violation, ...] = ()

    def removed_names(self) -> frozenset[str]:
        """The public names this outcome says are gone.

        The check skips a release that removed nothing, because there
        was no removal to announce. That skip follows a comparison, so
        it means no names. Every other skip means nobody compared.

        Returns:
            The names.

        Raises:
            ComparisonError: When the check didn't run, or a finding
                names nothing. Reading either as "nothing was removed"
                would pass a release that nobody compared.
        """
        if self.skip_reason == SkipReason.CONDITION_NOT_APPLICABLE:
            return frozenset()
        if self.status not in ASSESSED:
            raise ComparisonError(
                f"{self.id} did not compare the releases: {self.skip_reason}"
            )
        names: set[str] = set()
        for violation in self.violation_detail:
            match = REMOVED_NAME.search(violation.message)
            if match is None:
                raise ComparisonError(f"no name in this finding: {violation.message}")
            names.add(match[1])
        return frozenset(names)


class ScoreReport(BaseModel):
    """The part of a score report this audit reads.

    Attributes:
        outcomes: Every check's outcome.
        must_failures: The ids of the MUST checks that failed.
    """

    model_config = ConfigDict(frozen=True)

    outcomes: tuple[Outcome, ...]
    must_failures: tuple[str, ...] = ()

    def outcome_of(self, check_id: str) -> Outcome:
        """One check's outcome.

        Args:
            check_id: The check.

        Returns:
            Its outcome.

        Raises:
            ComparisonError: When the report has no such check.
        """
        for outcome in self.outcomes:
            if outcome.id == check_id:
                return outcome
        raise ComparisonError(f"the report has no outcome for {check_id}")


class AcceptedRemovals(BaseModel):
    """The removals the owner accepted, for one comparison.

    Attributes:
        previous_release: The release the names were compared with.
        names: The names that may go.
    """

    model_config = ConfigDict(frozen=True)

    previous_release: str = ""
    names: tuple[str, ...] = Field(default=())

    def names_since(self, previous_release: str) -> frozenset[str]:
        """The accepted names that count for a comparison.

        Args:
            previous_release: The release this run compares with.

        Returns:
            The names, or none when the list was made for another release.
        """
        if self.previous_release != previous_release:
            return frozenset()
        return frozenset(self.names)


def audit(
    report: ScoreReport,
    check_id: str,
    previous_release: str,
    accepted: AcceptedRemovals,
) -> list[str]:
    """The removals nobody accepted.

    Args:
        report: The score report of the new wheel.
        check_id: The check that finds removed names.
        previous_release: The version the wheel was compared with.
        accepted: The owner's list.

    Returns:
        The names, sorted.

    Raises:
        ComparisonError: When the report doesn't hold the comparison.
    """
    removed = report.outcome_of(check_id).removed_names()
    return sorted(removed - accepted.names_since(previous_release))


def main() -> int:
    """Compare a report's removed names with the accepted list.

    Returns:
        1 when a name went that nobody accepted, or when the report
        holds no comparison; 0 otherwise.
    """
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("report", type=Path, help="the new wheel's score report")
    parser.add_argument("--previous", type=Path, required=True, help="the old wheel")
    parser.add_argument("--check", required=True, help="the check that finds removals")
    parser.add_argument("--accepted", type=Path, default=ACCEPTED_FILE)
    parser.add_argument("--accept", action="store_true", help="write the list again")
    args = parser.parse_args()

    previous = str(parse_wheel_filename(args.previous.name)[1])
    try:
        report = ScoreReport.model_validate_json(args.report.read_bytes())
        removed = report.outcome_of(args.check).removed_names()
        if args.accept:
            accepted = AcceptedRemovals(
                previous_release=previous, names=tuple(sorted(removed))
            )
            args.accepted.write_text(accepted.model_dump_json(indent=2) + "\n")
            print(f"  Accepted {len(removed)} removals since {previous}.")
            return 0
        accepted = AcceptedRemovals.model_validate_json(args.accepted.read_bytes())
        unaccepted = audit(report, args.check, previous, accepted)
    except (ComparisonError, OSError, ValueError) as error:
        print(f"  The releases were not compared: {error}", file=sys.stderr)
        return 1

    print(f"  Compared with {previous}: {len(removed)} public names removed.")
    others = [check for check in report.must_failures if check != args.check]
    if others:
        print(f"  Also failing against {previous}, not gated: {', '.join(others)}.")
    if not removed:
        return 0
    if not unaccepted:
        print("  The owner accepted every one of them.")
        return 0
    print(f"\n  {len(unaccepted)} removed without the owner's word:", file=sys.stderr)
    for name in unaccepted:
        print(f"    {name}", file=sys.stderr)
    print(
        "\n  Bring the name back, or deprecate it first. If the owner accepts the "
        "removal,\n  run `make compare-release ACCEPT=1` and commit the list.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
