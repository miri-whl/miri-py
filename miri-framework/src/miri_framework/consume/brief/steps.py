"""The Consumption Map's own structure, as data.

Section 3 defines six tasks, each a short ordered list of read-steps
carrying exactly one delivery vehicle. That shape is reproduced literally
here, because the obligations the Consumer Conformance profile scores are
stated in terms of it: a skipped step must be reported with its task, its
ordinal, and a reason from a closed set, which is only expressible if
steps are first-class.

Separated from the builder so the map can be read as a map. A reader
checking us against §3 reads this file and nothing else; the reading
logic is next door and does not interleave with the table.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..models import StepOutcome
from ..vocabulary import RetrievalMode, SkipReason, StepStatus, TaskId, Vehicle

MAX_VERIFIED_SYMBOLS: Final[int] = 12

# The vehicles this consumer holds. Everything else is skipped with
# `unavailable-vehicle`, which is a fact about this consumer and not
# about the package — the distinction MIRI-CONSUMER-002 exists to keep.
HELD_VEHICLES: Final[frozenset[Vehicle]] = frozenset(
    {Vehicle.SERVED, Vehicle.SERVED_DECLINABLE}
)


class StepAction(StrEnum):
    """What a read-step does, independent of which task asks for it."""

    LIST = "list"
    PATTERNS = "patterns"
    QUICKSTART = "quickstart"
    API_INDEX = "api-index"
    TEMPLATES = "templates"
    RESOLVE = "resolve"
    GRAPH = "graph"
    MIGRATION_GUIDE = "migration-guide"
    CROSS_REFERENCE = "cross-reference"
    TROUBLESHOOTING = "troubleshooting"
    LIFECYCLE = "lifecycle"
    ADVISORY_SOURCES = "advisory-sources"
    UPDATE_CHECK = "update-check"
    TEST_PATTERNS = "test-patterns"


class StepSpec(BaseModel):
    """One read-step of one task, exactly as the map states it."""

    model_config = ConfigDict(frozen=True)

    task: TaskId = Field(default=TaskId.FIRST_USE)
    ordinal: int = Field(default=1, ge=1)
    action: StepAction = Field(default=StepAction.LIST)
    vehicle: Vehicle = Field(default=Vehicle.SERVED)
    purpose: str = Field(default="")

    def is_deliverable(self) -> bool:
        """Whether this consumer holds the vehicle the step needs.

        Returns:
            True when the step can be attempted at all.
        """
        return self.vehicle in HELD_VEHICLES

    def skipped(self, reason: SkipReason, detail: str = "") -> StepOutcome:
        """Record that this step did not run.

        Args:
            reason: Why, from the map's closed set.
            detail: A non-normative note. Nothing branches on it.

        Returns:
            The skipped outcome.
        """
        return StepOutcome(
            task=self.task,
            ordinal=self.ordinal,
            purpose=self.purpose,
            vehicle=self.vehicle,
            status=StepStatus.SKIPPED,
            skip_reason=reason,
            retrieval=RetrievalMode.NOT_RETRIEVED,
            detail=detail,
        )

    def performed(self, retrieval: RetrievalMode, detail: str = "") -> StepOutcome:
        """Record that this step ran.

        Args:
            retrieval: How much of the document it took.
            detail: A short note for the reader.

        Returns:
            The performed outcome.
        """
        return StepOutcome(
            task=self.task,
            ordinal=self.ordinal,
            purpose=self.purpose,
            vehicle=self.vehicle,
            status=StepStatus.PERFORMED,
            retrieval=retrieval,
            detail=detail,
        )


# Consumption Map §3, transcribed. Order within a task is the map's order.
TASK_STEPS: Final[tuple[StepSpec, ...]] = (
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=1,
        action=StepAction.LIST,
        vehicle=Vehicle.SERVED,
        purpose="inventory: what this package is and what it ships",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=2,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="idiomatic sequences and the author's misuse warnings",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=3,
        action=StepAction.QUICKSTART,
        vehicle=Vehicle.FILESYSTEM,
        purpose="the package's own quickstart example",
    ),
    StepSpec(
        task=TaskId.FIRST_USE,
        ordinal=4,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="routing: which symbols exist to look at next",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=1,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="the shape an integration is supposed to take",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=2,
        action=StepAction.TEMPLATES,
        vehicle=Vehicle.FILESYSTEM,
        purpose="shipped scaffolding under templates/",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=3,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the symbols the scaffold would call",
    ),
    StepSpec(
        task=TaskId.SCAFFOLDING,
        ordinal=4,
        action=StepAction.GRAPH,
        vehicle=Vehicle.SERVED,
        purpose="how those symbols connect",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=1,
        action=StepAction.MIGRATION_GUIDE,
        vehicle=Vehicle.SERVED,
        purpose="what changed between versions",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=2,
        action=StepAction.CROSS_REFERENCE,
        vehicle=Vehicle.CONSUMER_WORKSPACE,
        purpose="which of the changes this codebase actually touches",
    ),
    StepSpec(
        task=TaskId.UPGRADING,
        ordinal=3,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the symbols the upgrade would move onto",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=1,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="patterns for the failing surface",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=2,
        action=StepAction.TROUBLESHOOTING,
        vehicle=Vehicle.FILESYSTEM,
        purpose="docs/troubleshooting.md",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=3,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="the failing surface's routing entries",
    ),
    StepSpec(
        task=TaskId.DIAGNOSING,
        ordinal=4,
        action=StepAction.RESOLVE,
        vehicle=Vehicle.SERVED,
        purpose="settle the failing symbol, where one was named",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=1,
        action=StepAction.LIFECYCLE,
        vehicle=Vehicle.SERVED,
        purpose="the package's stated support status",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=2,
        action=StepAction.ADVISORY_SOURCES,
        vehicle=Vehicle.SERVED,
        purpose="pointers to live advisory sources — to query, not to trust",
    ),
    StepSpec(
        task=TaskId.SECURITY,
        ordinal=3,
        action=StepAction.UPDATE_CHECK,
        vehicle=Vehicle.SERVED,
        purpose="the pointer for checking whether a newer version exists",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=1,
        action=StepAction.TEST_PATTERNS,
        vehicle=Vehicle.SERVED_DECLINABLE,
        purpose="the test doubles the package says it supports",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=2,
        action=StepAction.API_INDEX,
        vehicle=Vehicle.SERVED,
        purpose="the surface under test",
    ),
    StepSpec(
        task=TaskId.TESTING,
        ordinal=3,
        action=StepAction.PATTERNS,
        vehicle=Vehicle.SERVED,
        purpose="the sequences the tests should exercise",
    ),
)

# Documents behind each served step, for the surface operations this
# consumer binds. `patterns` and `graph` are derived views the Discovery
# Contract defines but this surface does not yet serve; the fallback is
# the whole document, recorded as such (MIRI-CONSUMER-042).
DOCUMENT_FALLBACKS: Final[dict[StepAction, str]] = {
    StepAction.PATTERNS: "usage-patterns.json",
    StepAction.GRAPH: "api-graph.json",
    StepAction.TEST_PATTERNS: "test-patterns.json",
}
