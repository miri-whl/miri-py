"""The trigger response: the existing envelope, one payload key (§3.3).

There is no new response format. A trigger answers with the Discovery
Contract's §4 envelope carrying `findings`, and a silent trigger answers
with the §4.2 absent shape.

Reusing the shape is deliberate — a caller branching on `ok`/`present`
needs no new code path — but the *meaning* of `present: false` is
narrower here and conflating the two would be a mistake. In the Discovery
Contract it says **the document does not exist**. Here it says **this
trigger found nothing to report**, which may be because the package ships
no metadata or because it ships metadata containing nothing relevant to
this event. §4.1 is explicit that a trigger response deliberately does
not distinguish those mechanically: what a package ships is `list`'s
question, and answering it here would contradict the presence-only rule
for the convenience of a caller that does not need it.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..consume.vocabulary import TaskId
from ..core.json_types import JsonObject
from .events import AgentEvent

# The envelope wire version, shared with every other surface response.
ENVELOPE_SCHEMA_VERSION: Final[str] = "1"


class FindingLevel(StrEnum):
    """How much weight a finding carries.

    Not a severity the binding invents — it reflects the level of the
    Consumer Conformance obligation the finding relates to, so a caller
    can tell "the standard treats this as a MUST" from "worth knowing".
    """

    MUST = "must"
    SHOULD = "should"
    INFO = "info"


class Finding(BaseModel):
    """One thing worth telling the caller about, attributed.

    Attributes:
        summary: The consumer's own words describing what was found.
        source: The document the claim came from, so the caller can go
            and read it rather than take this as authoritative.
        quote: The package's own text, verbatim. Quoted rather than
            paraphrased because it is publisher-authored data and
            paraphrasing it would be the consumer speaking in the
            package's voice (MIRI-CONSUMER-022).
    """

    model_config = ConfigDict(frozen=True)

    task: TaskId = Field(default=TaskId.SECURITY)
    level: FindingLevel = Field(default=FindingLevel.INFO)
    purl: str = Field(default="")
    summary: str = Field(default="")
    source: str | None = Field(default=None)
    quote: str | None = Field(default=None)

    def to_wire(self) -> JsonObject:
        """Serialize, omitting what this finding does not carry.

        Returns:
            The JSON-ready finding, keyed off the field names so the wire
            shape cannot drift from the model.
        """
        return self.model_dump(mode="json", exclude_none=True)


class TriggerResponse(BaseModel):
    """What a trigger answers with — findings, or the absent shape.

    Both cases are constructed through the classmethods rather than by
    setting fields, so a response carrying `present: false` *and* an
    empty `findings` key cannot be built. §4.1 forbids exactly that
    combination, and it is the kind of thing that slips in when the two
    shapes share a constructor.
    """

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=ENVELOPE_SCHEMA_VERSION)
    ok: bool = Field(default=True)
    present: bool = Field(default=False)
    # Exactly one of these is ever set, and the constructors below are
    # the only way to set either. `None` rather than an empty default is
    # what makes the key absent on the wire: §4.1 forbids a silent
    # trigger emitting `findings: []`, and a default of `[]` would emit
    # precisely that.
    reason: str | None = Field(default=None)
    findings: list[Finding] | None = Field(default=None)

    @classmethod
    def reporting(cls, findings: list[Finding]) -> TriggerResponse:
        """A response that has something to say.

        Args:
            findings: The findings, in reporting order.

        Returns:
            The present envelope.
        """
        return cls(ok=True, present=True, findings=list(findings))

    @classmethod
    def silent(cls, reason: str) -> TriggerResponse:
        """A response with nothing to report (§4.1).

        Args:
            reason: Free text for a human. Never a machine field — the
                Discovery Contract's §4.2 rule applies unchanged, and a
                caller MUST NOT branch on it.

        Returns:
            The absent envelope, carrying no payload key at all.
        """
        return cls(ok=True, present=False, reason=reason)

    def is_silent(self) -> bool:
        """Whether this trigger found nothing to report.

        Returns:
            True for the absent shape. Note what this does NOT mean: it
            is not evidence about what the package ships. That question
            belongs to `list`.
        """
        return not self.present

    def to_wire(self) -> JsonObject:
        """Serialize to the §4 envelope.

        Returns:
            The JSON-ready response. A silent trigger emits no
            `findings` key — not an empty array, which §4.1 forbids
            because an empty array reads as "checked and found nothing"
            where absence reads as "nothing to say". That follows from
            the unset field being None rather than from a branch here,
            so the two shapes cannot be conflated by an edit to this
            method.
        """
        return self.model_dump(mode="json", exclude_none=True)


def unsupported(event: AgentEvent, why: str) -> TriggerResponse:
    """The answer for a kind this binding does not implement.

    §6.2: a binding omits a kind and says so rather than firing it at a
    materially different moment, because reporting a different event
    under a contract kind's name is worse than omitting it — a caller
    cannot tell the two apart.

    Args:
        event: The event that arrived.
        why: Why this host cannot observe the moment.

    Returns:
        The absent envelope, with the omission stated in `reason`.
    """
    return TriggerResponse.silent(
        f"{event.kind.value} is not implemented by this binding: {why}"
    )
