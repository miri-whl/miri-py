"""The Consumption Map's vocabulary, as closed sets.

Every term here is normative in the map or the Consumer Conformance
profile. They are enums rather than strings because a consumer's honesty
is only checkable if its vocabulary is fixed: MIRI-CONSUMER-002 requires
a skipped read-step be reported with a reason drawn from a four-member
set, and a free-form string cannot be held to that.
"""

from __future__ import annotations

from enum import StrEnum


class Vehicle(StrEnum):
    """How a read-step is delivered (Consumption Map §1.1).

    The label records what a consumer must *possess* to perform the step.
    A step carries exactly one; there is no compound label.
    """

    SERVED = "served"
    SERVED_DECLINABLE = "served-declinable"
    FILESYSTEM = "filesystem"
    EXTERNAL = "external"
    CONSUMER_WORKSPACE = "consumer-workspace"

    def is_served(self) -> bool:
        """Whether the step arrives over a Discovery Contract connection.

        Returns:
            True for the two served kinds.
        """
        return self in (Vehicle.SERVED, Vehicle.SERVED_DECLINABLE)


class SkipReason(StrEnum):
    """Why a read-step was not performed (Consumption Map §1.1).

    The set is closed and its members are mutually exclusive. The
    distinction they draw is between a fact about the *package* (it ships
    no such document) and a fact about the *attempt* (this consumer could
    not make it), which a caller cannot recover from prose.
    """

    ABSENT = "absent"
    UNAVAILABLE_VEHICLE = "unavailable-vehicle"
    ERROR = "error"
    NOT_APPLICABLE = "not-applicable"

    def describes_package(self) -> bool:
        """Whether this says something about the package rather than us.

        Returns:
            True only for ``absent`` — the package genuinely ships no
            such document. The other three describe the attempt.
        """
        return self is SkipReason.ABSENT


class TaskId(StrEnum):
    """The six consumption tasks (Consumption Map §3)."""

    FIRST_USE = "3.1"
    SCAFFOLDING = "3.2"
    UPGRADING = "3.3"
    DIAGNOSING = "3.4"
    SECURITY = "3.5"
    TESTING = "3.6"

    def title(self) -> str:
        """The task's name as the map states it.

        Returns:
            A short human-readable title.
        """
        return _TASK_TITLES[self]


_TASK_TITLES: dict[TaskId, str] = {
    TaskId.FIRST_USE: "First use of a package",
    TaskId.SCAFFOLDING: "Scaffolding a new integration",
    TaskId.UPGRADING: "Upgrading a dependency",
    TaskId.DIAGNOSING: "Diagnosing a runtime failure",
    TaskId.SECURITY: "Answering a security or trust question",
    TaskId.TESTING: "Writing tests",
}


class StepStatus(StrEnum):
    """Whether a read-step ran."""

    PERFORMED = "performed"
    SKIPPED = "skipped"


class RetrievalMode(StrEnum):
    """How much of a document a step actually took (MIRI-CONSUMER-042).

    A derived view answers the question asked; a whole document is
    everything the package ships. Reporting the second as the first
    overstates how narrowly the consumer read, so the two are recorded
    separately rather than blended into "read".
    """

    DERIVED_VIEW = "derived-view"
    WHOLE_DOCUMENT = "whole-document"
    NOT_RETRIEVED = "not-retrieved"

    def is_scoped(self) -> bool:
        """Whether the surface narrowed the response for us.

        Returns:
            True only when a filter or projection was applied.
        """
        return self is RetrievalMode.DERIVED_VIEW


class Attribution(StrEnum):
    """Where a statement in the brief comes from, and how far it is trusted."""

    PACKAGE_CLAIMS = "package-claims"
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    ABSENT = "absent"
    UNREADABLE = "unreadable"

    def is_package_voice(self) -> bool:
        """Whether content carrying this attribution is the publisher's.

        Returns:
            True when the statement must be quoted rather than asserted
            (MIRI-CONSUMER-022).
        """
        return self is Attribution.PACKAGE_CLAIMS


class SymbolStatus(StrEnum):
    """What was established about a symbol.

    Note the absence of a "does not exist" member. Static analysis can
    confirm existence and never refute it, so a consumer that reported
    absence would be claiming something its evidence cannot support
    (MIRI-CONSUMER-011).
    """

    VERIFIED_PRESENT = "verified-present"
    #: A definition of that name exists, but NOT where the index said.
    #:
    #: Verification matched on the bare name and nothing compared the
    #: file the index declared against the file the scan found. Two
    #: unrelated classes sharing a name merged into one symbol, and an
    #: agent was told a single type carried the attributes of one and
    #: the methods of the other — reported as `verified-present`, which
    #: reads as "the index was right" (found by an independent review
    #: of 0.8.6).
    #:
    #: Existence IS established, so this is settled; what is not
    #: established is that the publisher described THIS definition.
    VERIFIED_ELSEWHERE = "verified-elsewhere"
    UNVERIFIED = "unverified"

    def is_settled(self) -> bool:
        """Whether existence was positively established.

        Returns:
            True for either confirming result. `verified-elsewhere`
            found a definition; its doubt is about which one, not
            whether one exists.
        """
        return self in {
            SymbolStatus.VERIFIED_PRESENT,
            SymbolStatus.VERIFIED_ELSEWHERE,
        }
