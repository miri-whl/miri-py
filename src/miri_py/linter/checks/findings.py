"""Finding model for standard-conformant check results.

Vocabulary per the MIRI Standard: a *check* (MIRI-PY-NNN) verifies a
requirement; each failure instance, counted in the check's standard-defined
``violation_unit``, is a *violation*. Every violation carries the check ID it
was found under, the standard-assigned severity, and a location — severity is
never assigned by this implementation.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ...constants.mappings import SeverityTally
from .models import CheckDefinition, Severity


class SkipReason(str, Enum):
    """Why a check did not execute, with its conformance-scoring treatment.

    Per the checklist: conditional checks whose trigger is absent score their
    full weight automatically; checks that cannot run (e.g. the previous
    release is unavailable) are skipped with weight forfeited, reported.
    """

    CONDITION_NOT_APPLICABLE = "condition_not_applicable"
    PREVIOUS_RELEASE_UNAVAILABLE = "previous_release_unavailable"
    NETWORK_UNAVAILABLE = "network_unavailable"
    EXECUTION_DISABLED = "execution_disabled"

    @property
    def forfeits_weight(self) -> bool:
        """Whether the check's weight is lost from the conformance score.

        Returns:
            True for every reason except condition_not_applicable, which
            scores full weight per the checklist.
        """
        return self is not SkipReason.CONDITION_NOT_APPLICABLE

    @property
    def recovery_flag(self) -> str:
        """The `miri score` flag that would let the check run.

        The PDF renderer held this as an `ENVIRONMENTAL_SKIP_FLAGS`
        dict keyed by the reason's wire string, so a renamed reason
        would have dropped its flag and rendered the raw reason with
        its underscores swapped for spaces.

        Returns:
            The flag, or "" for a reason no flag recovers — a check
            whose trigger is simply absent has nothing to enable.
        """
        if self is SkipReason.NETWORK_UNAVAILABLE:
            return "--network"
        if self is SkipReason.EXECUTION_DISABLED:
            return "--execute"
        if self is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE:
            return "--previous-release"
        return ""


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

    check_id: str = Field(pattern=r"^MIRI-(PY|PYX)-\d{3}$")
    severity: Severity
    message: str
    location: str | None = None

    def detail(self) -> dict[str, Any]:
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

    check_id: str = Field(pattern=r"^MIRI-(PY|PYX)-\d{3}$")
    status: OutcomeStatus
    skip_reason: SkipReason | None = None
    violations: list[Violation] = Field(default_factory=list)
    # Size of the violation_unit's countable population when the unit defines
    # one (e.g. total examples for MIRI-PY-015). Report-level data only —
    # never an input to any score (count-normalization proposal §3).
    population: int | None = Field(default=None, ge=0)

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
    def passed(cls, definition: CheckDefinition) -> CheckOutcome:
        """A clean pass.

        Args:
            definition: The check that passed.

        Returns:
            A passed outcome with no violations.
        """
        return cls(check_id=definition.id, status=OutcomeStatus.PASSED)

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
    def skipped(cls, definition: CheckDefinition, reason: SkipReason) -> CheckOutcome:
        """A skip, carrying the reason that decides its scoring treatment.

        Args:
            definition: The check that was skipped.
            reason: Why it did not execute.

        Returns:
            A skipped outcome.
        """
        return cls(
            check_id=definition.id,
            status=OutcomeStatus.SKIPPED,
            skip_reason=reason,
        )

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

    def violation_details(self) -> list[dict[str, Any]]:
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
