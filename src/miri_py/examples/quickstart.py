"""Example: Score a wheel against the MIRI Standard checklist.

Runs the 40 standard-defined checks in the default offline posture (no
network, no execution) and prints the two scores with their provenance.

Usage:
    python -m miri_py.examples.quickstart path/to/package.whl
"""

import sys
from pathlib import Path

from miri_py.linter.checks import get_registry
from miri_py.linter.checks.report import build_report
from miri_py.linter.checks.runner import LinterCapabilities, run_checks
from miri_py.linter.wheel_filename import WheelFilename


def score_wheel(wheel_path: Path) -> dict:
    """Score one wheel and return the lint-report-v1 document.

    Args:
        wheel_path: The wheel archive to score.

    Returns:
        The report dict, including both scores and the checklist
        provenance (version + checks commit SHA).
    """
    registry = get_registry()
    outcomes = run_checks(wheel_path, registry, LinterCapabilities())
    filename = WheelFilename.of(wheel_path)
    name = filename.distribution if filename else wheel_path.stem
    version = filename.version if filename else "unknown"
    return build_report(outcomes, registry, name, version)


def main() -> int:
    """Run the example against the wheel named on the command line.

    Returns:
        Process exit code: 0 when conforming, 1 otherwise, 2 on usage error.
    """
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        report = score_wheel(Path(sys.argv[1]))
    except (OSError, ValueError) as error:
        # Unreadable path or a file that is not a wheel archive.
        print(f"could not score {sys.argv[1]}: {error}", file=sys.stderr)
        return 2
    conformance = report["scores"]["conformance_detail"]
    checklist = report["checklist"]
    print(
        f"Conformance: {conformance['score']}/100 ({conformance['band']}) — "
        f"{'CONFORMING' if conformance['is_conforming'] else 'NON-CONFORMING'}"
    )
    print(f"Health:      {report['scores']['health']['score']}/100")
    print(
        f"Checklist {checklist['checklist_version']} @ "
        f"{checklist['checks_commit_sha'][:12]}"
    )
    return 0 if conformance["is_conforming"] else 1


if __name__ == "__main__":
    sys.exit(main())
