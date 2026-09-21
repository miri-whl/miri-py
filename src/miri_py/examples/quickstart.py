"""Example: Score a wheel against the MIRI Standard checklist.

Runs the 43 active standard-defined checks in the default offline posture (no
network, no execution) and prints the two scores with their provenance.

Usage:
    python -m miri_py.examples.quickstart path/to/package.whl
"""

import sys
from pathlib import Path
from typing import Final

from miri_py.linter.checks import get_registry
from miri_py.linter.checks.lint_report import LintReport
from miri_py.linter.checks.report import build_lint_report
from miri_py.linter.checks.runner import LinterCapabilities, run_checks
from miri_py.linter.checks.scoring import Verdict
from miri_py.linter.wheel_filename import WheelFilename

# What a wheel whose filename does not parse is reported as.
UNKNOWN_VERSION: Final[str] = "unknown"

# How much of the checks commit SHA to show. Enough to find the commit,
# short enough to read.
SHA_DISPLAY_LENGTH: Final[int] = 12

# What the process returns. A failure is a MUST that FAILED; an
# unassessed MUST is not one.
SUCCESS_EXIT: Final[int] = 0
FAILURE_EXIT: Final[int] = 1
USAGE_EXIT: Final[int] = 2


def score_wheel(wheel_path: Path) -> LintReport:
    """Score one wheel and return the lint-report-v1 report.

    `build_report` returns the same thing as a plain document, for
    writing to a file or sending over a wire. Prefer this one in code:
    the report is a model, and reading it as a document means spelling
    `report["scores"]["conformance_detail"]["is_conforming"]` with
    nothing to catch a mistake in any of the four. This example made
    one — it read `report["scores"]["health"]["score"]`, and `health`
    is the score, a float. Printing it raised `TypeError: 'float'
    object is not subscriptable` on every run, after the conformance
    line had already printed.

    Args:
        wheel_path: The wheel archive to score.

    Returns:
        The report, including both scores and the checklist provenance
        (version + checks commit SHA).
    """
    registry = get_registry()
    outcomes = run_checks(wheel_path, registry, LinterCapabilities())
    filename = WheelFilename.of(wheel_path)
    name = filename.distribution if filename else wheel_path.stem
    version = filename.version if filename else UNKNOWN_VERSION
    return build_lint_report(outcomes, registry, name, version)


def main() -> int:
    """Run the example against the wheel named on the command line.

    Returns:
        Process exit code: 0 when conforming, 1 otherwise, 2 on usage error.
    """
    if len(sys.argv) != 2:
        print(__doc__)
        return USAGE_EXIT
    try:
        report = score_wheel(Path(sys.argv[1]))
    except (OSError, ValueError) as error:
        # Unreadable path or a file that is not a wheel archive.
        print(f"could not score {sys.argv[1]}: {error}", file=sys.stderr)
        return USAGE_EXIT
    conformance = report.scores.conformance_detail
    checklist = report.checklist

    # Three answers, not two, and the report decides which — spelling
    # them here made this file a second vocabulary for one decision. A
    # score is also a percentage of the weight that was ASSESSED since
    # standard 0.5.0, so the denominator is printed with it: 100% of 55
    # and 100% of 64 are the same score over different evidence.
    verdict = conformance.verdict().describe(conformance.verdict_count())

    print(
        f"Conformance: {conformance.score}% of "
        f"{conformance.effective_denominator} ({conformance.band}) — {verdict}"
    )
    print(f"Health:      {report.scores.health}/100")
    print(
        f"Checklist {checklist.checklist_version} @ "
        f"{checklist.checks_commit_sha[:SHA_DISPLAY_LENGTH]}"
    )
    # Exit 1 means the artifact was found wanting, so it is reserved for
    # a MUST that actually failed. Not knowing is not failing — the same
    # rule `miri score` itself applies.
    return (
        FAILURE_EXIT
        if conformance.verdict() is Verdict.NON_CONFORMING
        else SUCCESS_EXIT
    )


if __name__ == "__main__":
    sys.exit(main())
