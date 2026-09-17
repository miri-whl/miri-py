"""miri conformance — run a behavioural check family against this CLI.

The `cli` family's checks are the standard's contract for command-line
tools, and this product is a subject of them. Rules live in
`policy/rules/cli/` and execute through the framework's `cli.invoke`
operator against the configured subject — which, wired by miri.yaml, is
this very CLI. A check with no rule yet reports skipped with its weight
forfeited, so coverage is visible, never silently passed.
"""

from __future__ import annotations

from typing import Final

import click

from miri_framework.cli.conformance import build_report
from miri_framework.engine.findings import OutcomeStatus
from miri_framework.engine.runner import run_family_checks

from ..main import MIRIContext
from ..output import emit_success, json_output_option

FAMILY_CLI: Final[str] = "cli"
FAMILY_SURFACE: Final[str] = "surface"
FAMILY_CONSUMER: Final[str] = "consumer"

#: The families this command can drive today. Surface and consumer join
#: as their rule directories gain content.
DRIVABLE_FAMILIES: Final[tuple[str, ...]] = (
    FAMILY_CLI,
    FAMILY_SURFACE,
    FAMILY_CONSUMER,
)


@click.command()
@click.option(
    "--family",
    type=click.Choice(list(DRIVABLE_FAMILIES)),
    default=FAMILY_CLI,
    show_default=True,
    help="Which behavioural check family to run against this CLI.",
)
@json_output_option
@click.pass_context
def conformance(ctx: click.Context, family: str) -> None:
    """🧪 Run a standard check family against this CLI itself."""
    outcomes = run_family_checks(family)
    report = build_report(family, outcomes)

    miri_ctx = MIRIContext.of(ctx)
    if miri_ctx.json_output:
        emit_success(report)
    else:
        console = miri_ctx.console
        lines = [
            f"{family}: {report.passed} pass / {report.failed} fail / "
            f"{report.checks - report.covered} not yet covered "
            f"(of {report.checks}) — grade: {report.grade}"
            + (
                f" ({report.must_forfeited} MUSTs forfeited)"
                if report.must_forfeited
                else ""
            )
        ]
        for row in report.outcomes:
            if row.status == OutcomeStatus.FAILED.value:
                lines.append(f"  ✗ {row.check_id}: {row.violations[0]}")
        console.print("\n".join(lines))

    if report.failed:
        raise SystemExit(1)
