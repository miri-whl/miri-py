"""The conformance driver report: a family run, summarised.

`run_family_checks` executes a behavioural family against the configured
subject; this module owns what that run publishes — every check in id
order, forfeited coverage visible, one violation message per failed
expectation. Which families a product drives, and under which command,
stays with the product.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..engine.families import CheckTarget, checks_for
from ..engine.findings import CheckOutcome, OutcomeStatus
from ..scoring import GradeBand


class ConformanceOutcome(BaseModel):
    """One check's result on the wire.

    Attributes:
        check_id: The committee id.
        status: passed, failed or skipped. The engine's own enum; it was a
            bare `str` the CLI compared with `OutcomeStatus.FAILED.value`.
            The wire value is unchanged.
        violations: One message per failed expectation.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str
    status: OutcomeStatus
    violations: list[str] = Field(default_factory=list)

    def failed(self) -> bool:
        """Whether this check's rule did not hold.

        Returns:
            True for a failed check.
        """
        return self.status is OutcomeStatus.FAILED

    def first_violation(self) -> str:
        """The first failed expectation, which is what a summary shows.

        Returns:
            Its message, or "" when the check recorded none.
        """
        return self.violations[0] if self.violations else ""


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

    format: str = "conformance-preview-2"
    family: str
    checks: int
    covered: int
    passed: int
    failed: int
    #: MUST-level checks with no rule file. Their weight is FORFEITED —
    #: they stay in the denominator and withdraw the verdict — never
    #: excluded: exclusion says the obligation did not exist here, and
    #: for a merely-unwritten rule it did.
    must_forfeited: int = 0
    #: The family verdict, in the scorer's own vocabulary. A forfeited
    #: MUST does not discount the score, it withdraws the verdict
    #: (lint-report-v1): any uncovered MUST grades `undetermined`.
    grade: str = GradeBand.UNDETERMINED.value
    outcomes: list[ConformanceOutcome]

    def uncovered(self) -> int:
        """How many checks in the family have no rule yet.

        Returns:
            The vendored checks less the covered ones.
        """
        return self.checks - self.covered

    def failures(self) -> list[ConformanceOutcome]:
        """The checks whose rules did not hold, in id order.

        Returns:
            The failed outcomes.
        """
        return [outcome for outcome in self.outcomes if outcome.failed()]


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
            status=outcome.status,
            violations=[violation.message for violation in outcome.violations],
        )
        for outcome in outcomes
    ]
    executed = [o for o in outcomes if o.status is not OutcomeStatus.SKIPPED]
    failed = sum(1 for o in executed if o.status is OutcomeStatus.FAILED)
    covered_ids = {o.check_id for o in executed}
    must_forfeited = sum(
        1
        for check_id in checks_for(CheckTarget(family)).must_ids()
        if check_id not in covered_ids
    )
    if must_forfeited:
        grade = GradeBand.UNDETERMINED
    elif failed:
        grade = GradeBand.NON_CONFORMING
    else:
        grade = GradeBand.GOLD
    return ConformanceReport(
        family=family,
        checks=len(outcomes),
        covered=len(executed),
        passed=sum(1 for o in executed if o.status is OutcomeStatus.PASSED),
        failed=failed,
        must_forfeited=must_forfeited,
        grade=grade.value,
        outcomes=rows,
    )
