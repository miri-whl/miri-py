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
from typing import TYPE_CHECKING, Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    computed_field,
)

from ..json_types import JsonObject

# Re-exported deliberately, in the redundant-alias form that says so:
# both moved to `resolution.py` for the 700-line cap, and a dozen
# modules name them here.
from .resolution import Resolution as Resolution
from .resolution import ResolutionEvidence as ResolutionEvidence

if TYPE_CHECKING:
    # `documents` reads this module's caps, so only the name is needed.
    from .documents import _Neighbourhood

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

    def declares_no(self, content: str) -> AbsentEnvelope:
        """The answer when this document ships without the asked-for part.

        Args:
            content: What the document lacks, as its schema names it.

        Returns:
            An absence naming this document and its package.
        """
        return AbsentEnvelope(
            package=self.package,
            purl=self.purl,
            name=self.name,
            reason=f"{self.name} declares no {content}",
        )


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


class CappedEnvelope(ResponseEnvelope):
    """A §3.5.1 response that selected items and then applied a cap.

    Three facts travel together and only two of them were ever sent.
    `cap` is the bound, `truncated` says whether anything was lost, and
    `matched` says how much was selected before the cap applied. Without
    the third, a consumer holding 25 of 26 and 25 of 1,300 reads the
    same envelope, and an empty capped view cannot be told apart from
    absence. We proposed the field for a consumer that was refetching
    whole documents rather than risk the loss MIRI-CONSUMER-040 forbids,
    and standard 0.9.0 added it as REQUIRED on every capped operation,
    present even when nothing was cut.

    `truncated` is DERIVED here rather than stored. The standard says
    `matched` exceeds `cap` exactly when `truncated` is true, and that
    draft-07 cannot express the relation, so it asks a linter to enforce
    it. A settable boolean beside the count is a second home for one
    fact, which is the defect this package has spent ten consumer
    rounds removing. Deriving it means no caller can set the pair
    inconsistently, because there is no pair to set.

    Attributes:
        cap: The bound this operation applies.
        matched: How many items it selected before the cap.
    """

    # Pydantic's own refusal, rather than a validator of ours. Deriving
    # the boolean makes it unsettable, and the default config IGNORES an
    # unknown keyword, so `truncated=True` became a silent no-op. Three
    # callers were relying on it: the published wire-format example,
    # which then advertised a served page reporting no matches; the
    # MIRI-CONSUMER-040 test whose whole job is to force truncation; and
    # the recorded surface that four of the consume suites answer from.
    # None of them failed. A grep found one of the three, because the
    # other two pass expressions rather than literals.
    model_config = ConfigDict(frozen=True, extra="forbid")

    cap: int = Field(default=0, ge=0)
    matched: int = Field(default=0, ge=0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def truncated(self) -> bool:
        """Whether the cap cut the answer short.

        Returns:
            True when more was selected than the cap keeps.
        """
        return self.matched > self.cap


class ListEnvelope(CappedEnvelope):
    """§3.1 `list`: wrapped, capped, identified."""

    cap: int = Field(default=MAX_LIST_ENTRIES, ge=0)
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


class ViewEnvelope(CappedEnvelope):
    """A capped view derived from one served document.

    It carries the identity of the package whose document it reads.
    """

    present: bool = Field(default=True)
    package: str = Field(default="")
    purl: str = Field(default="")

    def identity(self) -> str:
        """The derived purl, never the document's claim about itself.

        Returns:
            The purl derived from the installed distribution (§4.1.1).
        """
        return self.purl


class ApiIndexEnvelope(ViewEnvelope):
    """§3.5 `api-index`: presence only — capped, filtered, declared.

    Attributes:
        purl_mismatch: Carried through from the manifest this view is
            derived from (§4.1.1). A routing response is exactly where a
            spoofed identity would do its work, so the disagreement
            travels with it.
    """

    cap: int = Field(default=MAX_INDEX_ENTRIES, ge=0)
    entries: dict[str, ApiIndexEntry] = Field(default_factory=dict)
    purl_mismatch: str | None = Field(default=None)

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this routing view rejected.

        Returns:
            The claim, carried through from the manifest, or an empty
            string when there was none. A routing response is exactly
            where a spoofed identity would do its work, so the
            disagreement travels with it.
        """
        return self.purl_mismatch or ""

    @classmethod
    def from_document(
        cls, served: DocumentEnvelope, entries: dict[str, ApiIndexEntry]
    ) -> ApiIndexEnvelope:
        """The capped view of a served manifest.

        Args:
            served: The manifest the entries were read from.
            entries: Every entry selected, in order, before the cap.

        Returns:
            The view, counting what the cap left out.
        """
        return cls(
            package=served.package,
            purl=served.purl,
            matched=len(entries),
            entries=dict(list(entries.items())[:MAX_INDEX_ENTRIES]),
            purl_mismatch=served.purl_mismatch,
        )


class PatternsEnvelope(ViewEnvelope):
    """§3.7 `patterns`: a filtered view of the usage-patterns array.

    Each entry is carried **whole** — `explanation.key_points`,
    `security_note` and the rest — because a pattern is only useful
    entire. That is why the cap is 10 rather than the index's 25: the
    budget is context, and ten patterns is already more than an index of
    twenty-five names.
    """

    cap: int = Field(default=MAX_PATTERN_ENTRIES, ge=0)
    patterns: list[JsonValue] = Field(default_factory=list)
    purl_mismatch: str | None = Field(default=None)

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this view rejected.

        Returns:
            The claim, or an empty string when there was none.
        """
        return self.purl_mismatch or ""

    @classmethod
    def from_document(
        cls, served: DocumentEnvelope, patterns: list[JsonValue]
    ) -> PatternsEnvelope:
        """The capped view of a served usage-patterns document.

        Args:
            served: The document the patterns were read from.
            patterns: Every pattern selected, in order, before the cap.

        Returns:
            The view, counting what the cap left out.
        """
        return cls(
            package=served.package,
            purl=served.purl,
            matched=len(patterns),
            patterns=patterns[:MAX_PATTERN_ENTRIES],
            purl_mismatch=served.purl_mismatch,
        )


class GraphEnvelope(ViewEnvelope):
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

    symbol: str = Field(default="")
    cap: int = Field(default=MAX_GRAPH_NODES, ge=0)
    depth: int = Field(default=DEFAULT_GRAPH_DEPTH)
    nodes: JsonObject = Field(default_factory=dict)
    edges: list[JsonValue] = Field(default_factory=list)
    purl_mismatch: str | None = Field(default=None)

    def disputed_identity(self) -> str:
        """The publisher-claimed purl this view rejected.

        Returns:
            The claim, or an empty string when there was none.
        """
        return self.purl_mismatch or ""

    @classmethod
    def from_document(
        cls, served: DocumentEnvelope, symbol: str, depth: int, found: _Neighbourhood
    ) -> GraphEnvelope:
        """The view of one symbol's neighbourhood in a served graph.

        Args:
            served: The api-graph document that was walked.
            symbol: The name the walk started from.
            depth: How many hops it took.
            found: What it reached, already capped.

        Returns:
            The view, counting what the cap left out.
        """
        return cls(
            package=served.package,
            purl=served.purl,
            symbol=symbol,
            matched=found.matched,
            depth=depth,
            nodes=found.node_map(),
            edges=found.edge_list(),
            purl_mismatch=served.purl_mismatch,
        )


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
