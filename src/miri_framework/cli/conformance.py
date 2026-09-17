"""The conformance driver report: a family run, summarised.

`run_family_checks` executes a behavioural family against the configured
subject; this module owns what that run publishes — every check in id
order, forfeited coverage visible, one violation message per failed
expectation. Which families a product drives, and under which command,
stays with the product.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..engine.findings import CheckOutcome, OutcomeStatus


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
    lint-report-v1 integration for behavioural families is future
    work, and this payload says so rather than imitating it.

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


def build_report(family: str, outcomes: list[CheckOutcome]) -> ConformanceReport:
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
