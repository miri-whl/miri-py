"""Example: boot the kernel and run one conformance family.

The framework never hardcodes a product: it boots from a product
package's own ``miri.yaml`` (definitions, rules, and the subject argv
per family), loads that family's declarative rules, executes them, and
grades the run — a forfeited MUST withdraws the verdict, so an
uncovered family honestly reports ``undetermined``.

Usage:
    python -m miri_framework.examples.quickstart miri_py cli
"""

from __future__ import annotations

import sys
from typing import Final

from miri_framework.cli.conformance import ConformanceReport, build_report
from miri_framework.config import FrameworkConfigError, configure_from_package
from miri_framework.engine.rules import RuleError
from miri_framework.engine.runner import run_family_checks

EXIT_USAGE: Final[int] = 2


def run_family(package: str, family: str) -> ConformanceReport:
    """Run one behavioural family for a configured product.

    Args:
        package: The product package shipping ``miri.yaml``.
        family: The check family to run (e.g. ``cli``).

    Returns:
        The graded report: counts, forfeited MUSTs, and the verdict.

    Raises:
        FrameworkConfigError: When the package ships no valid wiring.
        RuleError: When a rule file is invalid or names an
            unimportable binding — the run must not continue past it.
    """
    configure_from_package(package)
    outcomes = run_family_checks(family)
    return build_report(family, outcomes)


def main() -> int:
    """Run the example from the command line.

    Returns:
        Process exit code: 0 on a clean run, 1 when any rule failed,
        2 on a usage or wiring error.
    """
    if len(sys.argv) != 3:
        print(
            "usage: python -m miri_framework.examples.quickstart "
            "<product-package> <family>",
            file=sys.stderr,
        )
        return EXIT_USAGE
    package, family = sys.argv[1], sys.argv[2]

    # Wiring and rule defects are refusals, not crashes: the kernel
    # raises typed errors and the caller decides how loudly to stop.
    try:
        report = run_family(package, family)
    except FrameworkConfigError as error:
        print(f"wiring error: {error}", file=sys.stderr)
        return EXIT_USAGE
    except RuleError as error:
        print(f"rule error: {error}", file=sys.stderr)
        return EXIT_USAGE

    print(
        f"{report.family}: {report.passed} pass / {report.failed} fail "
        f"/ {report.checks - report.covered} not yet covered "
        f"(of {report.checks}) — grade: {report.grade}"
    )
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
