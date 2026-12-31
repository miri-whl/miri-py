"""Finding model for standard-conformant check results.

Vocabulary per the MIRI Standard: a *check* (MIRI-PY-NNN) verifies a
requirement; each failure instance, counted in the check's standard-defined
``violation_unit``, is a *violation*. Every violation carries the check ID it
was found under, the standard-assigned severity, and a location — severity is
never assigned by this implementation.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum, StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..constants import SeverityTally
from ..json_types import JsonObject
from .models import CHECK_ID_PATTERN, CheckDefinition, Severity, Tier
from .skips import INCOMPARABLE_TEXT as INCOMPARABLE_TEXT
from .skips import NOT_APPLICABLE_TEXT as NOT_APPLICABLE_TEXT
from .skips import NOT_ASSESSED_TEXT as NOT_ASSESSED_TEXT
from .skips import NOT_IMPLEMENTED_TEXT as NOT_IMPLEMENTED_TEXT
from .skips import SkipReason as SkipReason

# What an outcome that contradicts itself is refused with.
SKIP_NEEDS_REASON: Final[str] = (
    "a skipped outcome must name its skip_reason: the reason decides "
    "whether the check forfeits its weight"
)
#: `not_implemented` is the one skip the artifact cannot answer for, so
#: the report must name what WE lack (schema: "a missing operator class,
#: an unbuilt fixture, a tool not vendored … so that an uncovered check
#: is a work item rather than a fog").
BLOCKER_REQUIRED: Final[str] = (
    "a not_implemented outcome must name its blocker: what this linter "
    "lacks for the check, so the gap is a work item rather than a fog"
)
BLOCKER_ONLY_FOR_UNIMPLEMENTED: Final[str] = (
    "blocker describes missing implementation coverage, so it belongs "
    "only on a not_implemented outcome"
)
NOT_RUN_ONLY_ON_FAILURE: Final[str] = (
    "not_run says why a rule could not run on its subject, so it belongs "
    "only on a failed outcome"
)
SKIP_DETAIL_ONLY_ON_FORFEIT: Final[str] = (
    "skip_detail says what a check still needs, so it belongs only on an "
    "outcome that went unassessed"
)
EXCLUSION_ONLY_FOR_CONDITION: Final[str] = (
    "an exclusion reason says why a condition does not apply, so it belongs "
    "only on a condition_not_applicable outcome"
)


def summarise(messages: Sequence[str]) -> str:
    """One line for a list of violation messages.

    Both renderers wrote this out: the first message, and a count of
    what it stands for. The wire model and the internal model carry
    different violation types, so the two could not share a method —
    they can share this.

    Args:
        messages: The violation messages, in report order.

    Returns:
        The first message with a "+N more" suffix, or "" when there
        are none.
    """
    if not messages:
        return ""
    remaining = len(messages) - 1
    return messages[0] + (f" (+{remaining} more)" if remaining else "")


class ScoreDisposition(StrEnum):
    """How one outcome enters the conformance ratio.

    Exclusion and forfeit are the same arithmetic and different claims:
    both leave the numerator and the denominator, so neither moves the
    score. An exclusion says the obligation did not exist for this
    artifact — a statement of scope, nothing unknown. A forfeit says it
    existed and went unchecked — a statement of ignorance.
    """

    SCORED = "scored"
    EXCLUDED = "excluded"
    FORFEITED = "forfeited"


class OutcomeStatus(str, Enum):
    """Result of running one check against one wheel."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class Violation(BaseModel):
    """One violation instance, in the check's standard-defined unit.

    Attributes:
        check_id: Stable ID of the check the violation was found under.
        severity: Standard-assigned severity (never assigned locally).
        message: What was found, in the violation_unit's terms.
        location: Where in the artifact (path, member, interface), if known.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str = Field(pattern=CHECK_ID_PATTERN)
    severity: Severity
    message: str
    location: str | None = None

    def detail(self) -> JsonObject:
        """This violation as one entry in a report's violation list.

        The report was assembling it: a dict literal naming `severity`,
        `message` and a conditional `location`, built from outside over
        another object's fields. Two things went with that — the wire key
        names lived at the call site where a typo produces a plausible
        report, and whether `location` appears at all was the caller's
        conditional to get right.

        `check_id` is deliberately absent: the report nests these under
        the outcome that already carries it, and repeating it would
        invite the two to disagree.

        Returns:
            The JSON-ready detail, with `location` an absent key rather
            than null when unknown.
        """
        return self.model_dump(mode="json", exclude_none=True, exclude={"check_id"})

    @classmethod
    def for_check(
        cls,
        definition: CheckDefinition,
        message: str,
        location: str | None = None,
    ) -> Violation:
        """Build a violation stamped with the definition's standard severity.

        Args:
            definition: The check the violation was found under.
            message: What was found.
            location: Where in the artifact, if known.

        Returns:
            A Violation carrying the definition's ID and severity.
        """
        return cls(
            check_id=definition.id,
            severity=definition.severity.default,
            message=message,
            location=location,
        )


class CheckOutcome(BaseModel):
    """The result of one check: pass, fail with violations, or skip.

    Attributes:
        check_id: Stable ID of the check that produced this outcome.
        status: passed, failed, or skipped.
        skip_reason: Why the check did not execute, when skipped.
        violations: Graded violations, when failed.
        population: Size of the standard-defined population_unit, when
            the check declares one; report data, never a score input.
    """

    model_config = ConfigDict(frozen=True)

    check_id: str = Field(pattern=CHECK_ID_PATTERN)
    status: OutcomeStatus
    skip_reason: SkipReason | None = None
    violations: list[Violation] = Field(default_factory=list)
    # Size of the violation_unit's countable population when the unit defines
    # one (e.g. a total-examples denominator). Report-level data only —
    # never an input to any score (count-normalization proposal §3).
    population: int | None = Field(default=None, ge=0)
    # 0.6.0 tiers (check-v3). For a tiered check the implementation
    # reports how far up the ladder the artifact got and what fraction
    # of the check's weight that earns / could have earned - the
    # T2-parked-in-T1 rule and capability gaps live in the
    # implementation, so the scorer stays a multiplier. Non-tiered
    # checks keep the defaults and nothing changes for them.
    tier_earned: Tier | None = Field(default=None)
    earned_share: float = Field(default=1.0, ge=0.0, le=1.0)
    assessable_share: float = Field(default=1.0, ge=0.0, le=1.0)
    # Tiers this run could not judge, and so dropped from the ladder
    # before renormalizing (0.7.3 per-run liveness). Reporting them is
    # what keeps the discount honest: a check earning the top tier that
    # was live looks identical on `earned_share` to one earning the top
    # tier of a full ladder, and only this field distinguishes them.
    tiers_unassessable: tuple[Tier, ...] = Field(default=())
    # What THIS linter lacks for the check, required with
    # `not_implemented` and forbidden otherwise. Every other field here
    # describes the artifact; this one describes us.
    blocker: str = Field(default="")
    #: What a PASS actually established, when "it passed" is not enough
    #: to judge the pass by. MIRI-PY-015 passed identically whether 3 of
    #: 74 examples ran or all 74 did, because the exempt ones are
    #: compile-checked and the clause is satisfied either way; a
    #: producer gating CI on that pass could not tell the two apart
    #: (miri-py #50). Free text, reported and never scored.
    evidence: str = Field(default="")
    #: Why the check's condition does not apply, for an exclusion the
    #: standard requires reported with its reason (0.10.0's library-only
    #: checks: "the linter MUST report the exclusion and its reason").
    #: Shown wherever `detail()` is; the wire report carries the enum.
    exclusion: str = Field(default="")
    #: What a skipped check still needs, when the flag its reason names is
    #: one the run already had: a grace period spans two earlier releases,
    #: and one was supplied. Published, so every report says the same.
    skip_detail: str = Field(default="")
    #: Why the rule could not run on its subject at all: the program
    #: would not start, the command the rule needed is missing, or the
    #: subject refused the probe itself as a usage error. The status stays
    #: failed, so nothing reads it as a pass; the conformance report shows
    #: it as `error` (shared-layout J4), since the subject was never judged.
    not_run: str = Field(default="")

    def is_passed(self) -> bool:
        """Whether the check held.

        Named apart from the `passed` constructor. Callers compared
        `status` with the enum themselves, fifteen times in nine modules.

        Returns:
            True for a pass.
        """
        return self.status is OutcomeStatus.PASSED

    def is_failed(self) -> bool:
        """Whether the check found violations.

        Returns:
            True for a failure.
        """
        return self.status is OutcomeStatus.FAILED

    def is_skipped(self) -> bool:
        """Whether the check did not run; `skip_reason` says why.

        Returns:
            True for a skip.
        """
        return self.status is OutcomeStatus.SKIPPED

    def disposition(self) -> ScoreDisposition:
        """Whether this outcome is measured, excluded or forfeited.

        The scorer read `status` and `skip_reason` together to decide
        this, which is a rule about an outcome asked of it from outside.

        Returns:
            EXCLUDED when the condition did not apply, FORFEITED when a
            capability was missing, SCORED otherwise.
        """
        if not self.is_skipped() or self.skip_reason is None:
            return ScoreDisposition.SCORED
        if self.skip_reason.forfeits_weight:
            return ScoreDisposition.FORFEITED
        return ScoreDisposition.EXCLUDED

    def is_excluded(self) -> bool:
        """Whether the check's condition did not apply to the artifact.

        Returns:
            True when the obligation never existed, so no score counts it.
        """
        return self.disposition() is ScoreDisposition.EXCLUDED

    def is_forfeited(self) -> bool:
        """Whether an obligation existed and went unchecked.

        Returns:
            True when something the run or this linter lacks kept the
            check from being assessed.
        """
        return self.disposition() is ScoreDisposition.FORFEITED

    def is_unimplemented(self) -> bool:
        """Whether this linter ships no verification for the check.

        Returns:
            True for the one skip that carries a `blocker`.
        """
        return self.skip_reason is SkipReason.NOT_IMPLEMENTED

    def earned_weight(self, weight: int) -> float:
        """The points this outcome puts in the score's numerator.

        Tiered checks (check-v3) report what fraction of the weight was
        earned; every other outcome carries 1.0, so nothing changes.

        Args:
            weight: The check's conformance weight.

        Returns:
            The earned part of the weight; 0 unless the check passed.
        """
        return weight * self.earned_share if self.is_passed() else 0.0

    def assessable_weight(self, weight: int) -> float:
        """The points this outcome puts in the score's denominator.

        Args:
            weight: The check's conformance weight.

        Returns:
            The part of the weight this run could judge; 0 for a skip.
        """
        return 0.0 if self.is_skipped() else weight * self.assessable_share

    def detail(self) -> str:
        """One line explaining this outcome, for a reader.

        The wire model computes the same three branches from its own
        fields; both now describe a skip with the same words, which they
        did not before — this printed the reason's enum value with the
        underscores swapped ("condition not applicable", "network")
        where the PDF named the flag that would answer it.

        Returns:
            The first violation with a count of the rest for a failure,
            why it did not run for a skip, and "" for a pass.
        """
        tier = ""
        if self.tier_earned is not None:
            tier = f"tier {self.tier_earned.value} earned"
            if self.earned_share < self.assessable_share:
                # A tier that was live and measurable went unreached, so
                # the check takes part of its weight. Not a cap: an
                # unassessable tier leaves the ladder instead, and says
                # so on the next line.
                tier += " (partial weight)"
            if self.tiers_unassessable:
                dropped = ", ".join(tier_.value for tier_ in self.tiers_unassessable)
                tier += f"; {dropped} not assessable in this run"
        if self.is_failed():
            summary = summarise([violation.message for violation in self.violations])
            return f"{tier}; {summary}" if tier else summary
        if self.is_skipped() and self.skip_reason:
            described = self.skip_reason.describe(self.skip_detail)
            return f"{described}: {self.exclusion}" if self.exclusion else described
        if self.evidence:
            return f"{tier}; {self.evidence}" if tier else self.evidence
        return tier

    @model_validator(mode="after")
    def _skip_names_its_reason(self) -> CheckOutcome:
        """A skip must say why it did not run.

        The checklist requires it, and here it decides scoring: a skip
        whose reason forfeits weight leaves the numerator, and one that
        does not applies. A reasonless skip reaches neither branch of
        `counts_full_weight` and forfeits silently — so it is rejected
        at construction rather than scored wrong. No constructor
        produces one; this is what keeps that true.

        Returns:
            The validated outcome.

        Raises:
            ValueError: When a skipped outcome carries no reason.
        """
        if self.is_skipped() and self.skip_reason is None:
            raise ValueError(SKIP_NEEDS_REASON)
        unimplemented = self.is_unimplemented()
        if unimplemented and not self.blocker:
            raise ValueError(BLOCKER_REQUIRED)
        if self.blocker and not unimplemented:
            raise ValueError(BLOCKER_ONLY_FOR_UNIMPLEMENTED)
        if (
            self.exclusion
            and self.skip_reason is not SkipReason.CONDITION_NOT_APPLICABLE
        ):
            raise ValueError(EXCLUSION_ONLY_FOR_CONDITION)
        if self.skip_detail and not self.is_forfeited():
            raise ValueError(SKIP_DETAIL_ONLY_ON_FORFEIT)
        if self.not_run and not self.is_failed():
            raise ValueError(NOT_RUN_ONLY_ON_FAILURE)
        return self

    def with_population(self, population: int) -> CheckOutcome:
        """This outcome, carrying the population it was measured over.

        For a check whose population is only known once its ladder has
        been climbed. Named here so a caller never spells the field as a
        string in `model_copy(update=...)`, which no type checker reads.

        Args:
            population: Size of the check's population unit.

        Returns:
            The same outcome with `population` set.
        """
        return self.model_copy(update={"population": population})

    @property
    def violation_density(self) -> float | None:
        """Violations per population unit — derived, reported, never scored.

        Returns:
            len(violations) / population, or None when no population is
            declared (or it is zero).
        """
        if self.population is None or self.population == 0:
            return None
        return len(self.violations) / self.population

    @classmethod
    def passed(cls, definition: CheckDefinition, evidence: str = "") -> CheckOutcome:
        """A clean pass.

        Args:
            definition: The check that passed.
            evidence: What the pass established, when the bare verdict
                does not say enough to judge it by. Reported in the
                Detail column and the JSON outcome; never scored.

        Returns:
            A passed outcome with no violations.
        """
        return cls(
            check_id=definition.id, status=OutcomeStatus.PASSED, evidence=evidence
        )

    @classmethod
    def failed(
        cls,
        definition: CheckDefinition,
        violations: list[Violation],
        population: int | None = None,
    ) -> CheckOutcome:
        """A failure carrying at least one graded violation.

        Args:
            definition: The check that failed.
            violations: The graded violations found; when empty, one
                violation is synthesized from the check's description.
            population: Size of the check's population_unit, if declared.

        Returns:
            A failed outcome.
        """
        if not violations:
            violations = [Violation.for_check(definition, definition.short_description)]
        return cls(
            check_id=definition.id,
            status=OutcomeStatus.FAILED,
            violations=violations,
            population=population,
        )

    @classmethod
    def could_not_run(
        cls, definition: CheckDefinition, violations: list[Violation]
    ) -> CheckOutcome:
        """A rule that could not run on its subject, with what stopped it.

        Args:
            definition: The check whose rule could not run.
            violations: What stopped it, one per invocation that failed to
                reach the subject; at least one.

        Returns:
            A failed outcome whose `not_run` is the first one's message.
        """
        outcome = cls.failed(definition, violations)
        return outcome.model_copy(update={"not_run": outcome.violations[0].message})

    def ran_on_subject(self) -> bool:
        """Whether the rule reached its subject, whatever it found.

        Returns:
            False for an outcome built by `could_not_run`.
        """
        return not self.not_run

    @classmethod
    def skipped(
        cls,
        definition: CheckDefinition,
        reason: SkipReason,
        blocker: str = "",
        detail: str = "",
    ) -> CheckOutcome:
        """A skip, carrying the reason that decides its scoring treatment.

        Args:
            definition: The check that was skipped.
            reason: Why it did not execute.
            blocker: What this linter lacks, required with
                `NOT_IMPLEMENTED` and rejected with any other reason.
            detail: What the run still needs, when the reason's own flag
                would tell the reader to do what they just did.

        Returns:
            A skipped outcome.

        Raises:
            ValueError: A `NOT_IMPLEMENTED` skip with no blocker, a
                blocker on any other reason, or a detail on an exclusion.
        """
        return cls(
            check_id=definition.id,
            status=OutcomeStatus.SKIPPED,
            skip_reason=reason,
            blocker=blocker,
            skip_detail=detail,
        )

    @classmethod
    def excluded(cls, definition: CheckDefinition, why: str) -> CheckOutcome:
        """A check whose condition does not apply, with the reason.

        Args:
            definition: The check that does not apply.
            why: What settled it, for a reader.

        Returns:
            The excluded outcome.
        """
        return cls(
            check_id=definition.id,
            status=OutcomeStatus.SKIPPED,
            skip_reason=SkipReason.CONDITION_NOT_APPLICABLE,
            exclusion=why,
        )

    @classmethod
    def unimplemented(cls, definition: CheckDefinition, blocker: str) -> CheckOutcome:
        """A check this linter ships no verification for.

        An implementation-coverage forfeit, not a capability one: the
        weight leaves both sides of the ratio and no flag recovers it.
        Separate from `skipped` so the blocker cannot be forgotten at a
        call site.

        Args:
            definition: The check with no implementation.
            blocker: What is missing — an operator class, a fixture, a
                tool not vendored.

        Returns:
            The forfeiting outcome.
        """
        return cls.skipped(definition, SkipReason.NOT_IMPLEMENTED, blocker=blocker)

    @property
    def counts_full_weight(self) -> bool:
        """Whether this outcome contributes the check's weight to conformance.

        Returns:
            True for passes and condition-not-applicable skips; False for
            failures and weight-forfeiting skips.
        """
        if self.status is OutcomeStatus.PASSED:
            return True
        if self.status is OutcomeStatus.SKIPPED and self.skip_reason is not None:
            return not self.skip_reason.forfeits_weight
        return False

    def violation_details(self) -> list[JsonObject]:
        """This outcome's violations, as a report's detail list.

        Returns:
            One entry per violation, in the order they were recorded.
        """
        return [violation.detail() for violation in self.violations]

    def severity_counts(self) -> SeverityTally:
        """This outcome's violations, counted by severity name.

        The caller was walking `violations` and reading
        `violation.severity.value` itself. What a violation's severity is
        called on the wire is this side's business: a caller that reached
        for `.name` instead, or lowercased it, would produce a plausible
        mapping that silently disagreed with every other count.

        Returns:
            Severity name to count. Absent severities are omitted rather
            than zero-filled, so a caller cannot mistake "none of these
            occurred" for "this severity does not exist".
        """
        counts: dict[str, int] = {}
        for violation in self.violations:
            name = violation.severity.value
            counts[name] = counts.get(name, 0) + 1
        return counts
