"""Finding model for standard-conformant check results.

Vocabulary per the MIRI Standard: a *check* (MIRI-PY-NNN) verifies a
requirement; each failure instance, counted in the check's committee-defined
``violation_unit``, is a *violation*. Every violation carries the check ID it
was found under, the committee-assigned severity, and a location — severity is
never assigned by this implementation.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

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
        """Whether the check's weight is lost from the conformance score."""
        return self is not SkipReason.CONDITION_NOT_APPLICABLE


class OutcomeStatus(str, Enum):
    """Result of running one check against one wheel."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class Violation(BaseModel):
    """One violation instance, in the check's committee-defined unit."""

    model_config = ConfigDict(frozen=True)

    check_id: str = Field(pattern=r"^MIRI-(PY|PYX)-\d{3}$")
    severity: Severity
    message: str
    location: str | None = None

    @classmethod
    def for_check(
        cls,
        definition: CheckDefinition,
        message: str,
        location: str | None = None,
    ) -> Violation:
        """Build a violation stamped with the definition's committee severity."""
        return cls(
            check_id=definition.id,
            severity=definition.severity.default,
            message=message,
            location=location,
        )


class CheckOutcome(BaseModel):
    """The result of one check: pass, fail with violations, or skip."""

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
        """Violations per population unit — derived, reported, never scored."""
        if self.population is None or self.population == 0:
            return None
        return len(self.violations) / self.population

    @classmethod
    def passed(cls, definition: CheckDefinition) -> CheckOutcome:
        """A clean pass."""
        return cls(check_id=definition.id, status=OutcomeStatus.PASSED)

    @classmethod
    def failed(
        cls,
        definition: CheckDefinition,
        violations: list[Violation],
        population: int | None = None,
    ) -> CheckOutcome:
        """A failure carrying at least one graded violation."""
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
        """A skip, carrying the reason that decides its scoring treatment."""
        return cls(
            check_id=definition.id,
            status=OutcomeStatus.SKIPPED,
            skip_reason=reason,
        )

    @property
    def counts_full_weight(self) -> bool:
        """Whether this outcome contributes the check's weight to conformance."""
        if self.status is OutcomeStatus.PASSED:
            return True
        if self.status is OutcomeStatus.SKIPPED and self.skip_reason is not None:
            return not self.skip_reason.forfeits_weight
        return False
