"""miri conformance — run a behavioural check family against this CLI.

The run lives in `miri_py.service.conformance`; this command renders the
report and exits 1 when a check failed.
"""

from __future__ import annotations

import click

from miri_framework.engine.findings import OutcomeStatus

from ...service.conformance import DrivableFamily, run_conformance
from ..main import MIRIContext
from ..output import emit_success, json_output_option


@click.command()
@click.option(
    "--family",
    type=click.Choice([member.value for member in DrivableFamily]),
    default=DrivableFamily.CLI.value,
    show_default=True,
    help="Which behavioural check family to run against this CLI.",
)
@json_output_option
@click.pass_context
def conformance(ctx: click.Context, family: str) -> None:
    """🧪 Run a standard check family against this CLI itself."""
    report = run_conformance(DrivableFamily(family))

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
