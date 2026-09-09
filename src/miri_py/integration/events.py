"""The Agent Integration Contract's event vocabulary (§3.1, §3.2).

An event is a *request*: the observable moment at which a Consumption Map
task becomes actionable, carried as data rather than as a host callback.
That framing is the contract's, and it is what makes a binding testable
with no host at all (§7) — feed it an event, read the envelope.

Everything here is validated against the standard's own
`agent-event-v1.json`, vendored at the pinned SHA. The rules are the
schema's, not restatements of it: a binding that accepted an event the
schema rejects would be conformant to nothing.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from ..consume.vocabulary import TaskId

# The event wire version (§3.2), independent of the package release.
EVENT_SCHEMA_VERSION: Final[str] = "1"

# §3.0 grammars, carried by `agent-event-v1.json`. An import package is a
# single identifier; a symbol is a dotted qualified name.
PACKAGE_PATTERN: Final[str] = r"^[A-Za-z_][A-Za-z0-9_]*$"
SYMBOL_PATTERN: Final[str] = r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"


class EventKind(StrEnum):
    """The closed set of observable moments (§3.1).

    Closed for the reason the servable set and the error codes are
    closed: two bindings that disagree about what an event is do not
    interoperate.
    """

    DEPENDENCY_ADD = "dependency.add"
    DEPENDENCY_VERSION_CHANGE = "dependency.version_change"
    PACKAGE_FIRST_REFERENCE = "package.first_reference"
    INTEGRATION_BEGIN = "integration.begin"
    RUNTIME_ERROR = "runtime.error"
    TEST_AUTHOR = "test.author"

    def task(self) -> TaskId:
        """The Consumption Map task this kind makes actionable.

        Returns:
            The task, from §3.1's table. Typed rather than a bare id so
            a kind cannot be mapped to a task that does not exist.
        """
        return _KIND_TASKS[self]

    def is_required(self) -> bool:
        """Whether a conforming binding must implement this kind.

        Returns:
            True for the two REQUIRED kinds. The rest are SHOULD, and
            §6.2 is explicit that omitting one is better than firing it
            at a materially different moment.
        """
        return self in (
            EventKind.DEPENDENCY_ADD,
            EventKind.DEPENDENCY_VERSION_CHANGE,
        )


_KIND_TASKS: Final[dict[EventKind, TaskId]] = {
    EventKind.DEPENDENCY_ADD: TaskId.SECURITY,
    EventKind.DEPENDENCY_VERSION_CHANGE: TaskId.UPGRADING,
    EventKind.PACKAGE_FIRST_REFERENCE: TaskId.FIRST_USE,
    EventKind.INTEGRATION_BEGIN: TaskId.SCAFFOLDING,
    EventKind.RUNTIME_ERROR: TaskId.DIAGNOSING,
    EventKind.TEST_AUTHOR: TaskId.TESTING,
}


class EventPhase(StrEnum):
    """Whether the action has already happened (§3.2)."""

    BEFORE = "before"
    AFTER = "after"


class EventSubject(BaseModel):
    """What the event is about, and nothing else.

    Closed by design. §3.2 forbids a file path, a diff, a buffer, or the
    user's source: a binding that needs the caller's code to decide what
    to say has left this standard's scope and entered the host's. The
    model forbids extras so that constraint is enforced rather than
    trusted.

    Attributes:
        package: The **import** name, per the schema's pattern. Note the
            consequence, reported upstream: a manifest edit yields a
            *distribution* name (`miri-py`), which this field cannot
            carry, and the join to an import name lives in the installed
            distribution — which a not-yet-installed package does not
            have.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    package: str = Field(default="", pattern=PACKAGE_PATTERN)
    version: str | None = Field(default=None)
    symbol: str | None = Field(default=None, pattern=SYMBOL_PATTERN)

    def to_wire(self) -> dict[str, Any]:
        """Serialize, omitting the fields this event does not carry.

        Returns:
            The JSON-ready subject. A field this event does not carry is
            an absent key rather than an empty string: the schema closes
            `subject` with `additionalProperties: false`, and a caller
            reading `version: ""` would take it for a constraint.
        """
        return self.model_dump(mode="json", exclude_none=True)


class AgentEvent(BaseModel):
    """One observable moment, as the contract carries it (§3.2)."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=EVENT_SCHEMA_VERSION)
    kind: EventKind = Field(default=EventKind.DEPENDENCY_ADD)
    phase: EventPhase = Field(default=EventPhase.BEFORE)
    subject: EventSubject = Field(default_factory=EventSubject)

    def to_wire(self) -> dict[str, Any]:
        """Serialize for validation or for a golden.

        Returns:
            The JSON-ready event. Keys come from the field names, so the
            wire shape cannot drift from the model by a typo in a string
            literal — the failure a hand-built dict invites.
        """
        return self.model_dump(mode="json", exclude_none=True)

    def violates_phase_rule(self) -> str:
        """Why this event's phase is illegal, if it is.

        §3.2 binds phase to kind in both directions: `runtime.error` is
        necessarily `after`, and no other kind may be. A binding that
        emitted an out-of-phase event would be reporting a different
        moment under a contract kind's name — the fault §6.2 calls worse
        than omitting the kind, because a caller cannot tell them apart.

        Returns:
            A reason, or an empty string when the phase is legal.
        """
        if self.kind is EventKind.RUNTIME_ERROR:
            if self.phase is not EventPhase.AFTER:
                return "runtime.error reports something that already happened"
            return ""
        if self.phase is EventPhase.AFTER:
            return (
                f"{self.kind.value} fires while the action is still a "
                "proposal; only runtime.error may be 'after'"
            )
        return ""
