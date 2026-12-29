"""The conformance driver report: a family run, summarised.

`run_family_checks` executes a behavioural family against the configured
subject; this module owns what that run publishes — every check in id
order with its level, forfeited coverage visible, one violation message
per failed expectation, and a rule that could not run on the subject told
apart from one that failed. Which families a product drives, and under
which command, stays with the product.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..constants import CONFORMANCE_PROFILE_CORE, CONFORMANCE_PROFILE_FULL
from ..engine.families import CheckTarget, checks_for
from ..engine.findings import CheckOutcome, OutcomeStatus, SkipReason
from ..engine.models import Level
from ..scoring import GradeBand

#: The cli checks Miri Core names: Baseline Conventions (001 to 007),
#: Machine Output (008 to 014), Identity & Introspection (015 to 024) and
#: Safety (039 to 043), in the standard's `standards/cli/linter-checklist.md`
#: ("Conformance Profiles"). Extension checks (CLIX) are in neither range.
CLI_CORE_CHECKS: Final[frozenset[str]] = frozenset(
    f"MIRI-CLI-{number:03d}" for number in (*range(1, 25), *range(39, 44))
)
#: The verdict of a Core run with every MUST passed. The checklist defines
#: the Bronze, Silver and Gold bands over the Full set only, so a Core run
#: names no band.
GRADE_CORE_CONFORMING: Final[str] = "conforming"


class ConformanceProfile(StrEnum):
    """Which named subset of the family a run judged.

    `full` is every check in the family. `core` is the subset the
    standard's checklist names, defined for the cli family only.
    """

    CORE = CONFORMANCE_PROFILE_CORE
    FULL = CONFORMANCE_PROFILE_FULL

    def checks(self) -> frozenset[str] | None:
        """The checks this profile judges.

        Returns:
            The Core check ids; None for Full, which judges them all.
        """
        return CLI_CORE_CHECKS if self is ConformanceProfile.CORE else None

    def includes(self, check_id: str) -> bool:
        """Whether a check is in this profile.

        Args:
            check_id: The check.

        Returns:
            True for every check under Full, and for a Core check under Core.
        """
        named = self.checks()
        return named is None or check_id in named


class ConformanceStatus(StrEnum):
    """One check's result on the wire.

    The engine's three, plus `error`: the rule could not run on the
    subject (it would not start, the command the rule needed is missing,
    or it refused the probe itself as a usage error), so the subject was
    never judged. An error is neither a pass nor a failure; a MUST that
    errored is unassessed and withdraws the verdict, as a forfeit does.
    """

    PASSED = OutcomeStatus.PASSED.value
    FAILED = OutcomeStatus.FAILED.value
    SKIPPED = OutcomeStatus.SKIPPED.value
    ERROR = "error"

    @classmethod
    def of(cls, outcome: CheckOutcome) -> ConformanceStatus:
        """The wire status of an engine outcome.

        Args:
            outcome: The outcome.

        Returns:
            ERROR for an outcome whose rule did not reach the subject, and
            the engine's own status otherwise.
        """
        if not outcome.ran_on_subject():
            return cls.ERROR
        return cls(outcome.status.value)


class CodeSource(StrEnum):
    """Where the judge read a subject's own error codes."""

    DESCRIBE = "describe"
    DECLARATIONS = "declarations"


class AcceptedCodes(BaseModel):
    """The error codes the run accepted beyond the standard's five.

    Attributes:
        codes: The subject's own codes, in the order they were read.
        source: `describe` for a describe-v2 document, which lists them per
            command; `declarations` for the subject's `miri-cli.json`.
        path: The `miri-cli.json` the codes came from; None when they came
            from `--describe`, or no such file was there.
    """

    model_config = ConfigDict(frozen=True)

    codes: list[str] = Field(default_factory=list)
    source: CodeSource
    path: str | None = None


class ConformanceOutcome(BaseModel):
    """One check's result on the wire.

    Attributes:
        check_id: The committee id.
        level: MUST or SHOULD, as the check's definition says.
        status: passed, failed, skipped or error.
        violations: One message per failed expectation; for an error, what
            stopped the rule.
        skip_reason: Why a skipped check was not judged: no rule yet
            (`not_implemented`), a capability the run was not given
            (`previous_release_unavailable` until `--previous`,
            `network_unavailable` until `--network`), or a condition that
            does not apply. None for a judged check.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str
    level: Level
    status: ConformanceStatus
    violations: list[str] = Field(default_factory=list)
    skip_reason: SkipReason | None = None

    @classmethod
    def from_outcome(cls, outcome: CheckOutcome, level: Level) -> ConformanceOutcome:
        """An engine outcome as the wire carries it.

        Args:
            outcome: The outcome.
            level: The check's level, from its definition.

        Returns:
            The wire result.
        """
        return cls(
            check_id=outcome.check_id,
            level=level,
            status=ConformanceStatus.of(outcome),
            violations=[violation.message for violation in outcome.violations],
            skip_reason=outcome.skip_reason,
        )

    def failed(self) -> bool:
        """Whether this check's rule did not hold.

        Returns:
            True for a failed check.
        """
        return self.status is ConformanceStatus.FAILED

    def errored(self) -> bool:
        """Whether this check's rule could not run on the subject.

        Returns:
            True for an error.
        """
        return self.status is ConformanceStatus.ERROR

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
    work, and this payload says so rather than imitating it. `grade`,
    `must_forfeited`, `failed` and `profile` keep their names through
    0.14.0.

    Attributes:
        format: The provisional format marker.
        family: Which family ran.
        profile: Which named subset it judged: `full`, or the cli family's
            `core`.
        subject: The program judged, when the run named one; None for the
            product's own configured subject.
        accepted_codes: The subject's own error codes the run accepted,
            and where they were read; None for a family with no subject.
        checks: The checks in the profile.
        covered: How many have rules that ran on the subject, or that
            found their check's condition did not apply.
        passed: Rules that held.
        failed: Rules that did not. A rule that could not run is an
            error, counted in neither.
        outcomes: Every check in the profile, in id order.
    """

    model_config = ConfigDict(frozen=True)

    format: str = "conformance-preview-3"
    family: str
    profile: ConformanceProfile = ConformanceProfile.FULL
    subject: list[str] | None = None
    accepted_codes: AcceptedCodes | None = None
    checks: int
    covered: int
    passed: int
    failed: int
    #: MUST-level checks no rule judged: no rule file, a capability the
    #: run lacked, or a rule that could not run on the subject. Their
    #: weight is FORFEITED — they stay in the denominator and withdraw the
    #: verdict — never excluded: exclusion says the obligation did not
    #: exist here, and for an unjudged one it did.
    must_forfeited: int = 0
    #: The family verdict. Full uses the scorer's vocabulary; Core answers
    #: conforming, non-conforming or undetermined, with no band. A
    #: forfeited MUST does not discount the score, it withdraws the
    #: verdict (lint-report-v1): any uncovered MUST grades `undetermined`.
    grade: str = GradeBand.UNDETERMINED.value
    outcomes: list[ConformanceOutcome]

    def uncovered(self) -> int:
        """How many checks in the profile have no rule, or one that couldn't run.

        Returns:
            The profile's checks less the covered ones.
        """
        return self.checks - self.covered

    def not_applicable(self) -> int:
        """How many covered checks found their condition did not apply.

        Returns:
            The covered checks that neither passed nor failed.
        """
        return self.covered - self.passed - self.failed

    def could_not_run(self) -> int:
        """How many rules could not run on the subject.

        Returns:
            The outcomes with status error.
        """
        return sum(1 for outcome in self.outcomes if outcome.errored())

    def failures(self) -> list[ConformanceOutcome]:
        """The checks whose rules did not hold, in id order.

        Returns:
            The failed outcomes.
        """
        return [outcome for outcome in self.outcomes if outcome.failed()]

    def is_undetermined(self) -> bool:
        """Whether the run withheld its verdict.

        Returns:
            True when a MUST went unjudged.
        """
        return self.grade == GradeBand.UNDETERMINED.value

    def gate_fails(self, fail_on_undetermined: bool) -> bool:
        """Whether the run should end with a failing exit status.

        Args:
            fail_on_undetermined: Whether a withheld verdict fails the gate
                too (`--fail-on-undetermined`).

        Returns:
            True when a check failed, or when the verdict was withheld and
            the caller asked for that to fail.
        """
        return bool(self.failed) or (fail_on_undetermined and self.is_undetermined())


def _grade(profile: ConformanceProfile, must_forfeited: int, failed: int) -> str:
    """The verdict a run earns.

    Args:
        profile: What the run judged.
        must_forfeited: The MUSTs no rule judged.
        failed: The rules that did not hold.

    Returns:
        `undetermined` when a MUST went unjudged, `non-conforming` when a
        rule failed, and otherwise `gold` for Full or `conforming` for Core.
    """
    if must_forfeited:
        return GradeBand.UNDETERMINED.value
    if failed:
        return GradeBand.NON_CONFORMING.value
    if profile is ConformanceProfile.CORE:
        return GRADE_CORE_CONFORMING
    return GradeBand.GOLD.value


def build_report(
    family: str,
    outcomes: list[CheckOutcome],
    subject: list[str] | None = None,
    profile: ConformanceProfile = ConformanceProfile.FULL,
    accepted: AcceptedCodes | None = None,
) -> ConformanceReport:
    """Summarise one family run.

    A conditional check whose condition does not apply is covered: the
    rule ran and found the obligation absent here, so its weight leaves
    the denominator instead of withdrawing the verdict. A rule that could
    not run on the subject is not covered: the obligation applied and
    nobody judged it.

    Args:
        family: The family that ran.
        outcomes: The runner's outcomes.
        subject: The program judged, when the run named one.
        profile: What the run judged; an outcome outside it is left out.
        accepted: The subject's own error codes the run accepted.

    Returns:
        The wire report.
    """
    definitions = checks_for(CheckTarget(family))
    judged = [o for o in outcomes if profile.includes(o.check_id)]
    rows = [
        ConformanceOutcome.from_outcome(
            outcome, definitions.get(outcome.check_id).level
        )
        for outcome in judged
    ]
    executed = [o for o in judged if not o.is_skipped() and o.ran_on_subject()]
    failed = sum(1 for o in executed if o.is_failed())
    not_applicable = [
        o for o in judged if o.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
    ]
    covered_ids = {o.check_id for o in (*executed, *not_applicable)}
    must_forfeited = sum(
        1
        for check_id in definitions.must_ids()
        if profile.includes(check_id) and check_id not in covered_ids
    )
    return ConformanceReport(
        family=family,
        profile=profile,
        subject=subject,
        accepted_codes=accepted,
        checks=len(judged),
        covered=len(covered_ids),
        passed=sum(1 for o in executed if o.is_passed()),
        failed=failed,
        must_forfeited=must_forfeited,
        grade=_grade(profile, must_forfeited, failed),
        outcomes=rows,
    )
