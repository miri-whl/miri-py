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
from ..engine.findings import CheckOutcome, OutcomeStatus, SkipReason
from ..scoring import GradeBand


class ConformanceOutcome(BaseModel):
    """One check's result on the wire.

    Attributes:
        check_id: The committee id.
        status: passed, failed or skipped. The engine's own enum; it was a
            bare `str` the CLI compared with `OutcomeStatus.FAILED.value`.
            The wire value is unchanged.
        violations: One message per failed expectation.
        skip_reason: Why a skipped check was not judged: no rule yet
            (`not_implemented`), a capability the run was not given
            (`previous_release_unavailable` until `--previous`,
            `network_unavailable` until `--network`), or a condition that
            does not apply. None for a judged check.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str
    status: OutcomeStatus
    violations: list[str] = Field(default_factory=list)
    skip_reason: SkipReason | None = None

    def failed(self) -> bool:
        """Whether this check's rule did not hold.

        Returns:
            True for a failed check.
        """
        # A row model asking its own field, not a CheckOutcome.
        # ast-grep-ignore: outcome-status-compare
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
        subject: The program judged, when the run named one; None for the
            product's own configured subject.
        checks: Total checks in the vendored family.
        covered: How many have rules that ran, or that found their
            check's condition did not apply.
        passed: Rules that held.
        failed: Rules that did not.
        outcomes: Every check, in id order.
    """

    model_config = ConfigDict(frozen=True)

    format: str = "conformance-preview-2"
    family: str
    subject: list[str] | None = None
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

    def not_applicable(self) -> int:
        """How many covered checks found their condition did not apply.

        Returns:
            The covered checks that neither passed nor failed.
        """
        return self.covered - self.passed - self.failed

    def failures(self) -> list[ConformanceOutcome]:
        """The checks whose rules did not hold, in id order.

        Returns:
            The failed outcomes.
        """
        return [outcome for outcome in self.outcomes if outcome.failed()]


def build_report(
    family: str,
    outcomes: list[CheckOutcome],
    subject: list[str] | None = None,
) -> ConformanceReport:
    """Summarise one family run.

    A conditional check whose condition does not apply is covered: the
    rule ran and found the obligation absent here, so its weight leaves
    the denominator instead of withdrawing the verdict.

    Args:
        family: The family that ran.
        outcomes: The runner's outcomes.
        subject: The program judged, when the run named one.

    Returns:
        The wire report.
    """
    rows = [
        ConformanceOutcome(
            check_id=outcome.check_id,
            status=outcome.status,
            violations=[violation.message for violation in outcome.violations],
            skip_reason=outcome.skip_reason,
        )
        for outcome in outcomes
    ]
    executed = [o for o in outcomes if not o.is_skipped()]
    failed = sum(1 for o in executed if o.is_failed())
    not_applicable = [
        o for o in outcomes if o.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
    ]
    covered_ids = {o.check_id for o in (*executed, *not_applicable)}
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
        subject=subject,
        checks=len(outcomes),
        covered=len(covered_ids),
        passed=sum(1 for o in executed if o.is_passed()),
        failed=failed,
        must_forfeited=must_forfeited,
        grade=grade.value,
        outcomes=rows,
    )
