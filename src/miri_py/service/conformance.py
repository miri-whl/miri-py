"""Run a behavioural check family against this CLI (`miri conformance`).

The `cli` family's checks are the standard's contract for command-line
tools, and this product is a subject of them. Rules live in
`policy/rules/cli/` and execute through the framework's `cli.invoke`
operator against the configured subject, which miri.yaml wires to this
very CLI. A check with no rule yet reports skipped with its weight
forfeited, so coverage is visible and never silently passed.
"""

from enum import StrEnum

from miri_framework.cli.conformance import ConformanceReport, build_report
from miri_framework.engine.runner import run_family_checks


class DrivableFamily(StrEnum):
    """The families this command can drive today."""

    CLI = "cli"
    SURFACE = "surface"
    CONSUMER = "consumer"


def run_conformance(family: DrivableFamily = DrivableFamily.CLI) -> ConformanceReport:
    """Run one check family against this CLI.

    A failed check is a result, not an error: the report carries it, and
    the CLI decides what exit status that earns.

    Args:
        family: Which behavioural check family to run.

    Returns:
        The report `miri conformance --json` publishes.
    """
    return build_report(family.value, run_family_checks(family.value))
