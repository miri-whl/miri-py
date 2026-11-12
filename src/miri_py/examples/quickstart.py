"""Score a wheel against the checklist

Runs the 43 active standard-defined checks in the default offline posture
(no network, no execution) and prints the two scores with their provenance.

Given no argument it builds a bare wheel in a temporary directory and
scores that, so the example runs anywhere with nothing installed but this
package. A bare wheel scores badly on purpose — it is what the checklist
looks like before any of the work, and it is the most useful thing to
see first.

It reports rather than gates: the exit code says whether the EXAMPLE
ran, never whether the wheel conformed. `miri score` is the command that
answers that, and `miri build --verify` is the one that acts on it.

Usage:
    python -m miri_py.examples.quickstart
    python -m miri_py.examples.quickstart path/to/package.whl

Steps:
- Build or name a wheel.
- Run the checks.
- Print both scores with their provenance.

Category: scoring
Complexity: beginner
Tags: scoring, wheels, conformance
Estimated time: 5 minutes
Prerequisites: none
Key points:
- A bare wheel scores badly on purpose — that is the shape of the work ahead.
- The exit code says whether the EXAMPLE ran, never whether the wheel conformed.
- Print the denominator: 100% of 48 and 100% of 57 are different evidence.
Antipatterns:
- name: Reading the report as a document instead of a model
  severity: correctness
  wrong_code: health = report["scores"]["health"]["score"]
  right_code: health = report.scores.health
  why: `health` is a float, so subscripting it raises TypeError at run time with nothing to catch a mistake in any of the four keys. This example shipped that bug.
- name: Taking the process exit code as the wheel's verdict
  severity: correctness
  wrong_code: conformed = subprocess.run(["python", "-m", "miri_py.examples.quickstart"]).returncode == 0
  right_code: conformed = score_wheel(wheel).scores.conformance_detail.is_conforming
  why: The exit code says whether the example ran. A non-conforming subject is a normal outcome and exits zero, so this reads every scored wheel as a pass.
"""

import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Final

from miri_py.linter.checks import get_registry
from miri_py.linter.checks.lint_report import LintReport
from miri_py.linter.checks.report import build_lint_report
from miri_py.linter.checks.runner import LinterCapabilities, run_checks
from miri_py.linter.wheel_filename import WheelFilename

# What a wheel whose filename does not parse is reported as.
UNKNOWN_VERSION: Final[str] = "unknown"

# How much of the checks commit SHA to show. Enough to find the commit,
# short enough to read.
SHA_DISPLAY_LENGTH: Final[int] = 12

# What the process returns. A failure is a MUST that FAILED; an
# unassessed MUST is not one.
SUCCESS_EXIT: Final[int] = 0
USAGE_EXIT: Final[int] = 2

# The demo subject, built in a temp directory when no wheel is named.
DEMO_DISTRIBUTION: Final[str] = "demo_sdk"
DEMO_VERSION: Final[str] = "1.0.0"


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


def demo_wheel(directory: Path) -> Path:
    """Write the smallest wheel the checklist can score.

    Nothing but a package and the two metadata files PEP 427 requires —
    no agent-metadata, no examples, no docs. Built here rather than
    shipped so the example depends on nothing it did not make.

    Args:
        directory: Where to write it.

    Returns:
        The wheel path.
    """
    wheel = directory / f"{DEMO_DISTRIBUTION}-{DEMO_VERSION}-py3-none-any.whl"
    dist_info = f"{DEMO_DISTRIBUTION}-{DEMO_VERSION}.dist-info"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{DEMO_DISTRIBUTION}/__init__.py", '"""A tiny package."""\n')
        archive.writestr(
            f"{dist_info}/METADATA",
            f"Metadata-Version: 2.1\nName: {DEMO_DISTRIBUTION}\n"
            f"Version: {DEMO_VERSION}\n",
        )
        archive.writestr(
            f"{dist_info}/WHEEL",
            "Wheel-Version: 1.0\nGenerator: hatchling 1.0\n"
            "Root-Is-Purelib: true\nTag: py3-none-any\n",
        )
        archive.writestr(f"{dist_info}/RECORD", "")
    return wheel


def main() -> int:
    """Score the wheel named on the command line, or a built-in demo.

    Returns:
        Process exit code: 0 when the example ran, 2 on usage error. The
        wheel's own verdict is printed, not returned — an example that
        exited non-zero for a non-conforming subject would be reporting
        the subject's grade through a channel that means "this program
        failed".
    """
    if len(sys.argv) > 2:
        print(__doc__)
        return USAGE_EXIT

    with tempfile.TemporaryDirectory() as workspace:
        target = (
            Path(sys.argv[1]) if len(sys.argv) == 2 else demo_wheel(Path(workspace))
        )
        try:
            report = score_wheel(target)
        except (OSError, ValueError) as error:
            # Unreadable path or a file that is not a wheel archive.
            print(f"could not score {target}: {error}", file=sys.stderr)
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
    # The verdict is printed above, not returned. This used to exit 1 on
    # a non-conforming subject, which reads as "the example failed" and
    # made the example unrunnable under the checker that runs it: the
    # examples-runnable check requires exit zero, and the demo subject
    # is non-conforming by design. Gating is `miri score`'s job.
    return SUCCESS_EXIT


if __name__ == "__main__":
    sys.exit(main())
