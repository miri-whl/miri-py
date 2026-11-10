"""Discovery Contract §4: the surface-owned response envelope, typed.

Every operation's response is one of the frozen envelope models below;
`to_wire()` is the single point where a model becomes a JSON-ready dict.
Publisher bytes appear only nested under a payload key (`packages` /
`document` / `entries`), so a hostile package can never forge `ok`,
`present`, or `error`. Absence is not error: `ok` says whether the
surface served the request, `present` whether the requested document
exists — two independent booleans, never string-sniffed prose.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ..json_types import JsonObject

# The envelope's own wire version (§4.1) — stamped by the surface,
# independent of the transport protocol and of any payload version.
ENVELOPE_SCHEMA_VERSION: Final[str] = "1"

# The metadata-query contract version (§4.4) — advertised at
# capabilities.miri.surface_version under the MCP binding (§6.3).
SURFACE_VERSION: Final[str] = "0.3-draft"

# Contract caps, declared on the wire (§3.1, §3.5): routing answers are
# context-budgeted — pointers, never dumps.
MAX_INDEX_ENTRIES: Final[int] = 25
MAX_LIST_ENTRIES: Final[int] = 100
# §3.7: patterns are whole objects and far larger than an index entry,
# so the cap is tighter — the budget is measured in context, not rows.
MAX_PATTERN_ENTRIES: Final[int] = 10
# §3.8: a neighbourhood, not a listing. Depth bounds the walk and the cap
# bounds the answer; where they disagree the cap wins.
MAX_GRAPH_NODES: Final[int] = 50
DEFAULT_GRAPH_DEPTH: Final[int] = 1


class Operation(StrEnum):
    """The eight contract operations (§3).

    Logged under these names, never under a binding's tool names, so
    logs compare across bindings.
    """

    LIST = "list"
    DOCUMENT = "document"
    PATTERNS = "patterns"
    GRAPH = "graph"
    LIFECYCLE = "lifecycle"
    MIGRATION_GUIDE = "migration-guide"
    API_INDEX = "api-index"
    RESOLVE = "resolve"


class Outcome(StrEnum):
    """The §4 result class of one response (§8 log field)."""

    SERVED = "served"
    ABSENT = "absent"
    ERROR = "error"


class DiscoveryErrorCode(StrEnum):
    """Contract error codes (§4.3). Codes are added, never renamed."""

    PACKAGE_NOT_INSTALLED = "PACKAGE_NOT_INSTALLED"
    AMBIGUOUS_PACKAGE = "AMBIGUOUS_PACKAGE"
    DOCUMENT_NOT_SERVABLE = "DOCUMENT_NOT_SERVABLE"
    NOT_DISCOVERABLE = "NOT_DISCOVERABLE"
    METADATA_UNREADABLE = "METADATA_UNREADABLE"
    INVALID_INPUT = "INVALID_INPUT"
    INVALID_CURSOR = "INVALID_CURSOR"

    def is_retryable(self) -> bool:
        """Whether the identical call may later succeed (§4.3).

        Returns:
            False for every current code — none are transient.
        """
        return False


class DiscoveryError(Exception):
    """A §4.3 failure, raised internally and serialized to the envelope.

    Attributes:
        code: The machine error code.
    """

    def __init__(self, code: DiscoveryErrorCode) -> None:
        """Carry the machine code.

        Args:
            code: The contract error code.
        """
        super().__init__(code.value)
        self.code = code


class DiscoveryErrorBody(BaseModel):
    """The structured `error` object of a §4.3 failure envelope."""

    model_config = ConfigDict(frozen=True)

    code: DiscoveryErrorCode = Field(default=DiscoveryErrorCode.NOT_DISCOVERABLE)
    retryable: bool = Field(default=False)

    @classmethod
    def from_code(cls, code: DiscoveryErrorCode) -> DiscoveryErrorBody:
        """Build the body with the code's own retryability.

        Args:
            code: The contract error code.

        Returns:
            The frozen error body.
        """
        return cls(code=code, retryable=code.is_retryable())


class ResponseEnvelope(BaseModel):
    """Base of every §4 envelope; the surface owns every field here."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(default=ENVELOPE_SCHEMA_VERSION)
    ok: bool = Field(default=True)

    def outcome(self) -> Outcome:
        """The §8 result class of this response.

        Returns:
            SERVED for a successful answer, ERROR when ok is false;
            AbsentEnvelope overrides with ABSENT.
        """
        return Outcome.SERVED if self.ok else Outcome.ERROR

    def to_wire(self) -> JsonObject:
        """Serialize for the wire, omitting fields that carry nothing.

        `exclude_none` is the contract, not a preference: §4.1 gives the
        envelope a fixed shape, and a key present with a null value says
        something different from a key that is absent — an identity
        dispute that did not happen is not `"purl_mismatch": null`.

        This used to omit it, and seven subclasses each restated the
        correct form in an override. That left the base emitting nulls
        for any subclass that did not override — latent while none of
        them declared an optional field, and live the moment one did or
        a new envelope was added without the boilerplate.

        Returns:
            The JSON-ready envelope.
        """
        return self.model_dump(mode="json", exclude_none=True)

    def identity(self) -> str:
        """The derived purl this envelope carries.

        Every §4 response is one of several envelope types and only some
        carry a purl, so a caller holding the union used to reach for the
        field with `getattr(envelope, "purl", "")` — asking whether an
        attribute exists rather than asking the object a question. The
        union answers here instead.

        Returns:
            The purl, or an empty string for an envelope that identifies
            no package. A §4.3 error is the case: it failed before
            identity was established, and inventing one would be worse
            than saying nothing.
        """
        return ""

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this envelope rejected (§4.1.1).

        Returns:
            The claim, or an empty string when the document made none or
            agreed with the derived value. Only responses that carry a
            served document can disagree.
        """
        return ""


# The one field name this module reads back out of its own serialised
# form. Taken from the model so a rename moves both.
_FIELD_PACKAGE: Final[str] = "package"


class ErrorEnvelope(ResponseEnvelope):
    """§4.3: the request could not be served."""

    ok: bool = Field(default=False)
    package: str = Field(default="")
    error: DiscoveryErrorBody = Field(default_factory=DiscoveryErrorBody)

    @classmethod
    def from_code(cls, code: DiscoveryErrorCode, package: str = "") -> ErrorEnvelope:
        """Build the failure envelope for one contract code.

        Args:
            code: The contract error code.
            package: The import name the failure is about, when known.

        Returns:
            The frozen envelope.
        """
        return cls(package=package, error=DiscoveryErrorBody.from_code(code))

    def to_wire(self) -> JsonObject:
        """Serialize, omitting an unknown package.

        The key is taken from the model rather than typed as a literal:
        `package` is a declared field here, and `wire.pop("package")`
        was a string-keyed read of one — rename the field and the pop
        raises `KeyError` on the one path it guards, which is the error
        envelope, the path a caller reaches when something has already
        gone wrong.

        Returns:
            The JSON-ready envelope.
        """
        wire = super().to_wire()
        if not self.package:
            wire.pop(_FIELD_PACKAGE, None)
        return wire


class AbsentEnvelope(ResponseEnvelope):
    """§4.2: a successful answer that the document does not exist.

    Attributes:
        reason: Free text for humans; consumers MUST NOT branch on it.
    """

    present: bool = Field(default=False)
    package: str = Field(default="")
    purl: str = Field(default="")
    name: str = Field(default="")
    reason: str = Field(default="")

    def outcome(self) -> Outcome:
        """The §8 result class.

        Returns:
            ABSENT — a served answer, distinct from failure.
        """
        return Outcome.ABSENT

    def identity(self) -> str:
        """The purl of the package whose document is absent.

        Returns:
            The derived purl. An absence is still an identified answer:
            the surface knows which package it is answering about.
        """
        return self.purl


class DocumentEnvelope(ResponseEnvelope):
    """§3.2–§3.4: one whitelisted document, verbatim under `document`.

    Attributes:
        document: The publisher's bytes — untrusted payload, a true
            boundary value (JSON document or markdown text).
        purl_mismatch: The purl the served document claims for itself,
            reported only when it disagrees with the derived one
            (§4.1.1). The envelope's `purl` is always the derived value;
            this field exists so the disagreement is visible rather than
            silently resolved, since a document that can assert its own
            identity can claim any package's trust tier for the asking.
    """

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")
    name: str = Field(default="")
    document: JsonValue = Field(default=None)
    purl_mismatch: str | None = Field(default=None)

    def identity_is_disputed(self) -> bool:
        """Whether the document claims a different package than it is.

        Returns:
            True when a conflicting publisher-claimed purl was found.
        """
        return bool(self.purl_mismatch)

    def identity(self) -> str:
        """The derived purl, never the document's claim about itself.

        Returns:
            The purl derived from the installed distribution (§4.1.1).
        """
        return self.purl

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this response rejected.

        Returns:
            The claim, or an empty string when there was none.
        """
        return self.purl_mismatch or ""


class PackageRow(BaseModel):
    """One §3.1 `list` row: an import package with its provenance."""

    model_config = ConfigDict(frozen=True)

    package: str = Field(default="")
    distribution_name: str = Field(default="")
    version: str = Field(default="")
    purl: str = Field(default="")
    documents: list[str] = Field(default_factory=list)

    def names(self, package: str) -> bool:
        """Whether this row is the package asked for.

        The comparison was `row.package == package` at the call site.
        It is exact rather than PEP 503-normalised, so a caller asking
        for `zope-interface` does not match a row reading
        `zope.interface`. Preserved as it was, and named here so the
        choice is visible rather than incidental.

        Args:
            package: The name being looked for.

        Returns:
            True when this row carries that name.
        """
        return self.package == package


class ListEnvelope(ResponseEnvelope):
    """§3.1 `list`: wrapped, capped, identified."""

    truncated: bool = Field(default=False)
    cap: int = Field(default=MAX_LIST_ENTRIES)
    packages: list[PackageRow] = Field(default_factory=list)

    def row_for(self, package: str) -> PackageRow | None:
        """The row identifying one import package, if this listing has it.

        Callers filtered `packages` themselves. What counts as a match is
        this envelope's business: §3.0 addresses packages by import name,
        so matching on the distribution name — a plausible mistake, since
        every row carries both — would find the wrong row or none.

        Args:
            package: The top-level import name.

        Returns:
            The row, or None. None means this listing does not identify
            the package; it is not evidence the package is absent, since
            a listing is capped and may be filtered.
        """
        for row in self.packages:
            if row.names(package):
                return row
        return None


class ApiIndexEntry(BaseModel):
    """One §3.5 routing entry.

    Attributes:
        signature: Present only when the producer's api_index supplies
            it — genuinely optional on the wire, never synthesized.
        file: Same optionality as signature.
        signature_disputed: Surface-owned. True when the producer gave
            a signature, the installed source defines that symbol, and
            the two disagree.

            A boolean rather than our reconstruction: the schema says
            of `signature` that "a surface MUST NOT synthesize one",
            so the checked call cannot be relayed here and `resolve`
            remains the operation that carries it. What this adds is
            the one bit the index could not express, which is that the
            claim beside it did not survive a check. An agent reading
            only the index was given `Name()` for 286 symbols with
            nothing marking it (reported as V9).

            None, not False, when nothing was checked: absence of a
            dispute is not evidence of agreement.

            It says the TEXT differs, not that the call fails. On one
            SDK, 166 flagged entries published a `Name()` that works,
            because every field has a default. Both readings are
            useful and they are not the same question; this field
            answers the first (reported as W5).
        matched_member: The member name that made this entry match a
            query, when the query matched no part of the entry's own
            name or purpose.

            A search for `create_tenant_alert` finds `AlertResource`
            because the entry declares that method, and the reader was
            then shown a class with no indication of why. The method
            name was still a guess, which is the thing they were
            searching for (reported as C11).
    """

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="")
    purpose: str = Field(default="")
    signature: str | None = Field(default=None)
    file: str | None = Field(default=None)
    signature_disputed: bool | None = Field(default=None)
    matched_member: str | None = Field(default=None)


class ResolutionEvidence(StrEnum):
    """How a `resolve` answer was arrived at (§3.6.1).

    A CLOSED set. A consumer receiving a value outside it must treat the
    response as unprocessable rather than guessing which known value it
    most resembles — that guess is the failure the section exists to
    prevent.
    """

    STATIC_SOURCE = "static-source"
    NOT_IN_SOURCE = "not-in-source"
    MODULE_UNREADABLE = "module-unreadable"


class Resolution(BaseModel):
    """The `resolve` payload: what the installed SOURCE actually contains.

    The evidence is asymmetric and the shape must not obscure it:
    ``found: true`` is strong (defined at file/line); ``found: false`` is
    weak, meaning only "not defined statically" — a surface built at
    runtime via ``__getattr__``, ``setattr``, or a metaclass is invisible
    to static analysis by construction.

    Attributes:
        found: True only when a static definition was located.
        evidence: Which of the three closed outcomes applies.
        kind: class / function / method, when found.
        file: Package-relative module path, when found.
        line: 1-indexed definition line, when found.
        signature: Reconstructed call signature, when found.
        definitions: How many definitions of this name the scan parsed.
            Surface-owned, and always present on a resolved symbol.

            Never omitted as a shorthand for one. An absent count
            means either "exactly one" or "this surface does not count
            definitions", and those warrant different trust, which is
            the whole argument for the field.

            A package may define a name twice; one typed SDK defines
            seventeen public class names in more than one module. The
            answer was for one of them and said nothing about the
            other, so "an answer that silently picks one reads as
            complete" (reported as W3). More than one here means ask
            again with a module-qualified name, which §3.6 accepts.
        may_be_inherited: Whether a member that was NOT found could
            still be inherited from outside this package.

            True when the symbol names a member, its owner is defined
            here, and the owner's ancestry reaches a base this scan did
            not parse. `YourModel.model_dump` on a Pydantic base is the
            ordinary case: it exists, and no amount of reading this
            package's source will show it.

        member_owners: Classes declaring a member of this bare name,
            when the name itself was not found at module level.

            A bare-name lookup searches module-level names, so asking
            for a METHOD answered `not-in-source`, which a reader is
            told means the source defines no such name. For
            `create_tenant_alert`, declared on two resource classes of
            one SDK, that was false, and it is the sentence that ends
            an agent's search (reported as C1 by a consuming agent).

            Each owner is the shortest qualified name that reaches the
            member, so a reader can ask again with one and get a
            signature. Empty where the bare name really is absent,
            which is the only case the old sentence described
            correctly.

        near_matches: Names that look like what was asked for, when
            the name itself was not found and no member carries it
            either.

            `--query` answered an exact-name question only, so a
            reader who did not know the spelling got "no such name"
            and no way forward, while the MCP `api_index` operation
            beside it searched (reported as C2).

        reached_by: How a caller gets hold of the thing this symbol
            belongs to, as dotted attribute paths.

            A signature says how to CALL something, not how to reach
            it, and for an SDK that hangs resources off attributes
            those are different questions. An agent that knew
            `TypedAlertResource.create_tenant_alert` existed still did
            not know whether to write `client.typed.alerts` or
            `TypedAlertResource(client)`, and found the answer in the
            package's markdown changelog (reported as C3).

            All five of these are FIELDS, deliberately, and none
            touches `evidence`. §3.6.1 closes that vocabulary, and a
            consumer meeting an unknown value there must treat the
            response as unprocessable, so adding one would break every
            peer. An unknown field is ignorable. The ask to standardise
            them is in `standards-contribution/`.
    """

    model_config = ConfigDict(frozen=True)

    found: bool = Field(default=False)
    evidence: ResolutionEvidence = Field(default=ResolutionEvidence.NOT_IN_SOURCE)
    kind: str | None = Field(default=None)
    file: str | None = Field(default=None)
    line: int | None = Field(default=None)
    signature: str | None = Field(default=None)
    definitions: int | None = Field(default=None)
    may_be_inherited: bool | None = Field(default=None)
    member_owners: tuple[str, ...] | None = Field(default=None)
    near_matches: tuple[str, ...] | None = Field(default=None)
    reached_by: tuple[str, ...] | None = Field(default=None)


class ResolveEnvelope(ResponseEnvelope):
    """§3.6 `resolve`: existence settled from the installed source."""

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")

    def identity(self) -> str:
        """The derived purl of the package resolved against.

        Returns:
            The purl.
        """
        return self.purl

    symbol: str = Field(default="")
    resolution: Resolution = Field(default_factory=Resolution)


class ApiIndexEnvelope(ResponseEnvelope):
    """§3.5 `api-index`: presence only — capped, filtered, declared.

    Attributes:
        purl_mismatch: Carried through from the manifest this view is
            derived from (§4.1.1). A routing response is exactly where a
            spoofed identity would do its work, so the disagreement
            travels with it.
    """

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")
    truncated: bool = Field(default=False)
    cap: int = Field(default=MAX_INDEX_ENTRIES)
    entries: dict[str, ApiIndexEntry] = Field(default_factory=dict)
    purl_mismatch: str | None = Field(default=None)

    def identity(self) -> str:
        """The derived purl, never the manifest's claim about itself.

        Returns:
            The purl derived from the installed distribution (§4.1.1).
        """
        return self.purl

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this routing view rejected.

        Returns:
            The claim, carried through from the manifest, or an empty
            string when there was none. A routing response is exactly
            where a spoofed identity would do its work, so the
            disagreement travels with it.
        """
        return self.purl_mismatch or ""


class PatternsEnvelope(ResponseEnvelope):
    """§3.7 `patterns`: a filtered view of the usage-patterns array.

    Each entry is carried **whole** — `explanation.key_points`,
    `security_note` and the rest — because a pattern is only useful
    entire. That is why the cap is 10 rather than the index's 25: the
    budget is context, and ten patterns is already more than an index of
    twenty-five names.
    """

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")
    truncated: bool = Field(default=False)
    cap: int = Field(default=MAX_PATTERN_ENTRIES)
    patterns: list[JsonValue] = Field(default_factory=list)
    purl_mismatch: str | None = Field(default=None)

    def identity(self) -> str:
        """The derived purl of the package these patterns came from.

        Returns:
            The purl.
        """
        return self.purl

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this view rejected.

        Returns:
            The claim, or an empty string when there was none.
        """
        return self.purl_mismatch or ""


class GraphEnvelope(ResponseEnvelope):
    """§3.8 `graph`: the neighbourhood of one symbol.

    Ordered but **not continuable**. §3.8 is explicit that graph appears
    among the bounded operations "because its answer is *ordered*, not
    because it is continuable" — there is no cursor, and one supplied is
    rejected rather than ignored.

    An unknown symbol is `present: true` with empty nodes and edges, not
    an absence. The graph declares relationships it knows about; a symbol
    it does not mention has no declared neighbourhood, which is not the
    same as the document being missing.
    """

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")
    symbol: str = Field(default="")
    truncated: bool = Field(default=False)
    cap: int = Field(default=MAX_GRAPH_NODES)
    depth: int = Field(default=DEFAULT_GRAPH_DEPTH)
    nodes: JsonObject = Field(default_factory=dict)
    edges: list[JsonValue] = Field(default_factory=list)
    purl_mismatch: str | None = Field(default=None)

    def identity(self) -> str:
        """The derived purl of the package this neighbourhood is from.

        Returns:
            The purl.
        """
        return self.purl

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this view rejected.

        Returns:
            The claim, or an empty string when there was none.
        """
        return self.purl_mismatch or ""


# Every §3 operation returns exactly one of these.
Envelope = (
    ListEnvelope
    | DocumentEnvelope
    | PatternsEnvelope
    | GraphEnvelope
    | ApiIndexEnvelope
    | ResolveEnvelope
    | AbsentEnvelope
    | ErrorEnvelope
)
