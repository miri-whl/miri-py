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
from pydantic import BaseModel, ConfigDict, Field

from miri_framework.engine.findings import CheckOutcome, OutcomeStatus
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


class ConformanceOutcome(BaseModel):
    """One check's result on the wire.

    Attributes:
        check_id: The committee id.
        status: pass, fail or skipped.
        violations: One message per failed expectation.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str
    status: str
    violations: list[str] = Field(default_factory=list)


class ConformanceReport(BaseModel):
    """The family run, summarised for the machine channel.

    Provisional shape (``conformance-preview``): the full
    lint-report-v1 integration for behavioural families is Stage D
    follow-up work, and this payload says so rather than imitating it.

    Attributes:
        format: The provisional format marker.
        family: Which family ran.
        checks: Total checks in the vendored family.
        covered: How many have rules.
        passed: Rules that held.
        failed: Rules that did not.
        outcomes: Every check, in id order.
    """

    model_config = ConfigDict(frozen=True)

    format: str = "conformance-preview-1"
    family: str
    checks: int
    covered: int
    passed: int
    failed: int
    outcomes: list[ConformanceOutcome]


def _report(family: str, outcomes: list[CheckOutcome]) -> ConformanceReport:
    """Summarise one family run.

    Args:
        family: The family that ran.
        outcomes: The runner's outcomes.

    Returns:
        The wire report.
    """
    rows = [
        ConformanceOutcome(
            check_id=outcome.check_id,
            status=outcome.status.value,
            violations=[violation.message for violation in outcome.violations],
        )
        for outcome in outcomes
    ]
    executed = [o for o in outcomes if o.status is not OutcomeStatus.SKIPPED]
    return ConformanceReport(
        family=family,
        checks=len(outcomes),
        covered=len(executed),
        passed=sum(1 for o in executed if o.status is OutcomeStatus.PASSED),
        failed=sum(1 for o in executed if o.status is OutcomeStatus.FAILED),
        outcomes=rows,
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
    report = _report(family, outcomes)

    miri_ctx = MIRIContext.of(ctx)
    if miri_ctx.json_output:
        emit_success(report)
    else:
        console = miri_ctx.console
        lines = [
            f"{family}: {report.passed} pass / {report.failed} fail / "
            f"{report.checks - report.covered} not yet covered "
            f"(of {report.checks})"
        ]
        for row in report.outcomes:
            if row.status == OutcomeStatus.FAILED.value:
                lines.append(f"  ✗ {row.check_id}: {row.violations[0]}")
        console.print("\n".join(lines))

    if report.failed:
        raise SystemExit(1)
