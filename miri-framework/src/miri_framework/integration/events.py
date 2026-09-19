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

import re
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..consume.vocabulary import TaskId
from ..json_types import JsonObject

# The event wire version (§3.2), independent of the package release.
EVENT_SCHEMA_VERSION: Final[str] = "1"

# §3.0 grammars, carried by `agent-event-v1.json`. An import package is a
# single identifier; a symbol is a dotted qualified name.
PACKAGE_PATTERN: Final[str] = r"^[A-Za-z_][A-Za-z0-9_]*$"
#: PEP 503 distribution-name grammar, per agent-event-v1's conditional:
#: a manifest edit yields `miri-py`, not an import name.
DISTRIBUTION_PATTERN: Final[str] = r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$"
SYMBOL_PATTERN: Final[str] = r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"


class EventKind(StrEnum):
    """The closed set of observable moments (§3.1).

    Closed for the reason the servable set and the error codes are
    closed: two bindings that disagree about what an event is do not
    interoperate.
    """

    DEPENDENCY_ADD = "dependency.add"
    DEPENDENCY_VERSION_CHANGE = "dependency.version_change"
    # 0.5.0. An installed artifact replaced without its version moving:
    # a purl names a name and a version, not a byte stream, so nothing a
    # consumer would compare has changed. The seventh kind, and the only
    # one that routes to two tasks.
    PACKAGE_REPLACED = "package.replaced"
    PACKAGE_FIRST_REFERENCE = "package.first_reference"
    INTEGRATION_BEGIN = "integration.begin"
    RUNTIME_ERROR = "runtime.error"
    TEST_AUTHOR = "test.author"

    def tasks(self) -> tuple[TaskId, ...]:
        """The Consumption Map tasks this kind makes actionable, in order.

        Six kinds are one-per-task. `package.replaced` is the exception
        and routes to two, because a replaced artifact raises two
        independent questions — *what is the surface now* and *may it
        still be trusted* — and answering one does not answer the other.

        The order is normative: §3.1 first, because "what is here now"
        must be settled before any judgement about it means anything,
        then §3.5, because the artifact is new bytes and the previous
        verdict was about the old ones.

        Returns:
            The tasks, most foundational first. Typed rather than bare
            ids so a kind cannot be mapped to a task that does not
            exist.
        """
        return _KIND_TASKS[self]

    def is_necessarily_after(self) -> bool:
        """Whether this kind can only describe something already done.

        Returns:
            True for the three §3.2 names as `after`: `runtime.error`,
            because the error has happened, and `dependency.add` and
            `package.replaced`, because the artifact must be installed
            for there to be anything to read.
        """
        return self in _NECESSARILY_AFTER

    def task(self) -> TaskId:
        """The task this kind primarily makes actionable.

        Returns:
            The first of `tasks`. Kept because six of the seven kinds
            have exactly one, and a caller that reads a single task from
            `package.replaced` gets the one the contract says to take
            first — not a silently truncated answer to a different
            question.
        """
        return self.tasks()[0]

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


# §3.2's three: the action has landed by the time the event exists.
_NECESSARILY_AFTER: Final[frozenset[EventKind]] = frozenset(
    {
        EventKind.RUNTIME_ERROR,
        EventKind.DEPENDENCY_ADD,
        EventKind.PACKAGE_REPLACED,
    }
)

# Was `dict[EventKind, TaskId]`, which could not express the seventh
# kind: `package.replaced` reads two tasks and the order is normative.
_KIND_TASKS: Final[dict[EventKind, tuple[TaskId, ...]]] = {
    EventKind.DEPENDENCY_ADD: (TaskId.SECURITY,),
    EventKind.DEPENDENCY_VERSION_CHANGE: (TaskId.UPGRADING,),
    EventKind.PACKAGE_REPLACED: (TaskId.FIRST_USE, TaskId.SECURITY),
    EventKind.PACKAGE_FIRST_REFERENCE: (TaskId.FIRST_USE,),
    EventKind.INTEGRATION_BEGIN: (TaskId.SCAFFOLDING,),
    EventKind.RUNTIME_ERROR: (TaskId.DIAGNOSING,),
    EventKind.TEST_AUTHOR: (TaskId.TESTING,),
}


class EventPhase(StrEnum):
    """Whether the action has already happened (§3.2)."""

    BEFORE = "before"
    AFTER = "after"


class PackageKind(StrEnum):
    """Which kind of name `subject.package` carries (agent-event-v1).

    A manifest edit yields a DISTRIBUTION name — `miri-py`,
    `greet-adversarial` — and those are not valid import names; the
    mapping lives in the installed distribution's own metadata, so for
    a not-yet-installed package the two cannot be joined at all.
    Requiring an import name made the REQUIRED `dependency.add` mapping
    unsatisfiable for most real packages; the 0.5.0 schema fixed that,
    and this model tracked it late — `miri trigger` was rejecting
    schema-valid events until it did.
    """

    IMPORT = "import"
    DISTRIBUTION = "distribution"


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

    package: str = Field(default="")
    package_kind: PackageKind = Field(default=PackageKind.IMPORT)
    version: str | None = Field(default=None)
    symbol: str | None = Field(default=None, pattern=SYMBOL_PATTERN)

    @model_validator(mode="after")
    def _package_matches_its_kind(self) -> EventSubject:
        """The name must satisfy the grammar its kind declares.

        agent-event-v1 conditions the pattern on `package_kind`: an
        import name follows Discovery Contract section 3.0 and may be
        passed to an operation without re-validation; a distribution
        name follows PEP 503 and may NOT — the consumer joins it where
        it can.

        Returns:
            The validated subject.

        Raises:
            ValueError: When the name fails its kind's grammar.
        """
        if not self.package:
            return self
        pattern = (
            DISTRIBUTION_PATTERN
            if self.package_kind is PackageKind.DISTRIBUTION
            else PACKAGE_PATTERN
        )
        if re.fullmatch(pattern, self.package) is None:
            raise ValueError(
                f"package {self.package!r} does not satisfy the "
                f"{self.package_kind.value} grammar"
            )
        return self

    def import_name(self) -> str:
        """The import name this subject resolves to, or empty.

        A distribution name is joined through the installed
        distribution's own metadata — the only place the mapping
        lives. A not-yet-installed distribution is honestly unjoinable
        and reads as empty, which the trigger engine reports as the
        absent shape rather than an error (honest degradation, the
        posture the Consumption Map applies everywhere else).

        Returns:
            An import name, or "" when no join is possible.
        """
        if self.package_kind is PackageKind.IMPORT:
            return self.package
        from importlib import metadata

        normalized = self.package.lower().replace("_", "-")
        for import_name, distributions in metadata.packages_distributions().items():
            if normalized in (d.lower().replace("_", "-") for d in distributions):
                return import_name
        return ""

    def to_wire(self) -> JsonObject:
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

    def to_wire(self) -> JsonObject:
        """Serialize for validation or for a golden.

        Returns:
            The JSON-ready event. Keys come from the field names, so the
            wire shape cannot drift from the model by a typo in a string
            literal — the failure a hand-built dict invites.
        """
        return self.model_dump(mode="json", exclude_none=True)

    def violates_phase_rule(self) -> str:
        """Why this event's phase is illegal, if it is.

        §3.2 binds phase to kind in both directions. A binding that
        emitted an out-of-phase event would be reporting a different
        moment under a contract kind's name — the fault §6.2 calls worse
        than omitting the kind, because a caller cannot tell them apart.

        This admitted only `runtime.error` as an `after` kind, which
        made it reject two conforming events. `dependency.add` is
        necessarily `after` too, and the contract says so from
        experience: a package not yet installed ships nothing a local
        surface can read, so "before the dependency exists" is
        unsatisfiable — there is no `lifecycle.json` to consult until
        the install lands. `package.replaced` likewise: the artifact
        must be installed for there to be anything to re-read.

        Returns:
            A reason, or an empty string when the phase is legal.
        """
        if self.kind.is_necessarily_after():
            if self.phase is not EventPhase.AFTER:
                return f"{self.kind.value} reports something that already happened"
            return ""
        if self.phase is EventPhase.AFTER:
            return (
                f"{self.kind.value} fires while the action is still a "
                "proposal, so it may not be 'after'"
            )
        return ""
