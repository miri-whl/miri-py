"""miri conformance — run a behavioural check family against this CLI.

The run lives in the meta feature's `service/conformance.py`; this command renders the
report and exits 1 when a check failed.
"""

from __future__ import annotations

import click

from miri_framework.cli.context import MIRIContext
from miri_framework.cli.output import emit_success, json_output_option

from ..service.conformance import DrivableFamily, run_conformance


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
        forfeited = (
            f" ({report.must_forfeited} MUSTs forfeited)"
            if report.must_forfeited
            else ""
        )
        lines = [
            f"{family}: {report.passed} pass / {report.failed} fail / "
            f"{report.uncovered()} not yet covered "
            f"(of {report.checks}) — grade: {report.grade}{forfeited}"
        ]
        lines.extend(
            f"  ✗ {row.check_id}: {row.first_violation()}" for row in report.failures()
        )
        console.print("\n".join(lines))

    if report.failed:
        raise SystemExit(1)
