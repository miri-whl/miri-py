"""Typed slices of the publisher-authored documents §3 reads.

The one true boundary in this package. Everything here parses JSON we did
not write and do not control, so each model states exactly the fields its
operation reads and nothing more — `model_validate` at the edge, typed
attributes inside, and a malformed entry skipped rather than coerced.

Two absences are deliberate and load-bearing. `_PatternFields` has no
`code`: §3.7 excludes it from `query` so a substring hit inside an
implementation cannot surface a pattern whose description never claims
the thing the caller asked for. `_GraphEdge` carries `extra="allow"` so a
publisher's own edge fields survive the round trip, which is what lets
the graph walk serialize from the parsed model instead of pairing it
positionally against the raw list.
"""

from __future__ import annotations

import unicodedata

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    computed_field,
)

from ..documents.manifest import ShippedQuickReference
from ..foreign import as_object
from ..json_types import JsonObject
from .envelope import MAX_GRAPH_NODES, ApiIndexEntry
from .lookup import answers


class _RawIndexEntry(BaseModel):
    """The slice of one producer api_index entry this surface reads.

    Parsed tolerantly at the publisher boundary: unknown fields are
    ignored, and the optional fields stay None when the producer omits
    them (§3.5: never synthesize).
    """

    type: str = Field(default="")
    purpose: str = Field(default="")
    signature: str | None = Field(default=None)
    file: str | None = Field(default=None)
    #: The producer's method map for a class entry. Read so a search
    #: can find a METHOD: an SDK declaring 3,899 of them under
    #: `key_methods` answered `api-index {query: "create_device_alert"}`
    #: with `entries: {}` and `truncated: false`, from which an agent
    #: concludes the method does not exist (reported against 0.8.6).
    #: Typed `JsonValue`, not `JsonObject`, and that is the whole point
    #: of the slice: `JsonObject` REJECTS a non-dict, so a producer who
    #: wrote `key_methods: "none"` would fail this entry's parse and the
    #: tolerant fallback would drop it from the index entirely. The
    #: docstring below says a single junk entry must not hide the good
    #: ones beside it; a typed map here would have broken that.
    key_methods: JsonValue | None = Field(default=None)

    def method_names(self) -> tuple[str, ...]:
        """The method names this entry declares, lowercased.

        Returns:
            The keys of `key_methods`, or empty when it declares none.
        """
        return tuple(name.lower() for name in self._declared_methods())

    def _declared_methods(self) -> tuple[str, ...]:
        """The method names as the producer wrote them.

        Returns:
            The keys of `key_methods`, or empty when it isn't a map.
        """
        return tuple(as_object(self.key_methods) or ())

    def matches(self, needle: str, symbol: str) -> bool:
        """Whether a search term finds this entry.

        Through `answers`, which is also what the source search uses.
        This had its own rule and tested the query whole, so a
        two-word query reached the one search that could not answer
        it (reported as C11).

        Args:
            needle: The search term; an empty one matches everything.
            symbol: The dotted name this entry is filed under.

        Returns:
            True when every word of the term appears in the symbol,
            one of its declared methods, or the purpose.
        """
        # A method is part of the surface the entry declares, so a
        # term naming one finds the class that carries it.
        return answers(needle, (symbol, *self.method_names()), self.purpose)

    def matched_member(self, needle: str, symbol: str) -> str | None:
        """Which declared member made this entry match, if one did.

        A reader searching for a method was shown the class carrying
        it and nothing saying why, so the method name stayed a guess
        (reported as C11).

        Args:
            needle: The lowercased search term.
            symbol: The dotted name this entry is filed under.

        Returns:
            The member's name as the producer declared it, or None
            when the entry matched on its own name or purpose.
        """
        if not needle or answers(needle, (symbol,), self.purpose):
            return None
        for declared in self._declared_methods():
            if answers(needle, (declared,)):
                return declared
        return None

    def routed(self, needle: str, symbol: str, disputed: bool | None) -> ApiIndexEntry:
        """This entry as the api-index view carries it.

        Args:
            needle: The lowercased search term that selected it.
            symbol: The dotted name this entry is filed under.
            disputed: Whether the installed source contradicts the
                declared signature, None when nothing was checked.

        Returns:
            The routing entry. An empty signature or file is omitted.
        """
        return ApiIndexEntry(
            type=self.type,
            purpose=self.purpose,
            signature=self.signature or None,
            file=self.file or None,
            signature_disputed=disputed,
            matched_member=self.matched_member(needle, symbol),
        )


class _ManifestSlice(BaseModel):
    """The slice of sdk-manifest.json the api-index operation reads.

    `api_index` stays a raw map deliberately. Declaring it
    `dict[str, _RawIndexEntry]` would validate the whole index at once,
    and one malformed entry would then fail the parse — after which the
    `except ValidationError` fallback yields an empty slice and the
    caller is told the manifest "declares no api_index". A single junk
    entry would hide every good one beside it. This project has made
    that exact mistake before, on the templates index.

    So the tolerance is per entry, and it lives here rather than as a
    try/except at the call site: the slice owns the map, so it owns
    what a broken row in it means.
    """

    api_index: JsonObject | None = Field(default=None)
    #: The publisher's own answer to "where do I start". Read so a
    #: capped view can lead with it: the view is sorted, so a package
    #: whose names begin with capitals showed twelve type definitions
    #: and no entry point, while the manifest named three primary
    #: classes nobody consulted (reported against 0.8.6).
    #:
    #: `JsonValue`, not a typed model: a malformed `quick_reference`
    #: must read as no preference rather than failing the parse and
    #: taking the whole index with it.
    quick_reference: JsonValue | None = Field(default=None)

    def ordered_entries(self) -> dict[str, _RawIndexEntry]:
        """Every entry, with the publisher's entry points first.

        The view this feeds is capped, and the entries arrive sorted,
        so a package whose public names begin with capitals showed
        twelve type definitions and no entry point at all while the
        manifest named three primary classes nobody consulted
        (reported against 0.8.6).

        Ordering only. No key is added to the envelope, so this costs
        the wire nothing and every caller of the operation gets it.

        Returns:
            The entries, preferred names first in the order declared,
            then the rest as they were.
        """
        preferred = self.preferred_names()
        return dict(
            sorted(
                self.entries().items(),
                key=lambda pair: (
                    preferred.index(pair[0])
                    if pair[0] in preferred
                    else len(preferred),
                    pair[0],
                ),
            )
        )

    def preferred_names(self) -> tuple[str, ...]:
        """The entry points the publisher recommends, in their order.

        Returns:
            The declared primary classes, or empty when none are
            declared or the declaration is not a list of names.
        """
        reference = ShippedQuickReference.read(self.quick_reference)
        return reference.primary_classes if reference is not None else ()

    def entries(self) -> dict[str, _RawIndexEntry]:
        """Every entry that parses, keyed by symbol, in sorted order.

        Returns:
            The readable entries. An entry that will not parse is
            skipped, not coerced: a half-read entry would describe a
            symbol wrongly, which is worse than omitting it.
        """
        readable: dict[str, _RawIndexEntry] = {}
        for symbol, raw in sorted((self.api_index or {}).items()):
            try:
                readable[symbol] = _RawIndexEntry.model_validate(raw)
            except ValidationError:
                continue
        return readable


class _PatternFields(BaseModel):
    """The slice of one usage pattern the §3.7 filters read.

    Only the fields a filter looks at. The pattern itself is carried
    **whole** into the response — §3.7 requires it — so this models the
    decision, not the payload: the original object goes to the caller
    untouched while the filter reasons over typed fields.

    Note what is absent: `code`. §3.7 excludes it from `query` on
    purpose, and a slice that carried it would invite a later edit to
    search it.
    """

    id: str = Field(default="")
    name: str = Field(default="")
    description: str = Field(default="")
    category: str | None = Field(default=None)
    complexity: str | None = Field(default=None)

    def matches(
        self, category: str | None, complexity: str | None, needle: str
    ) -> bool:
        """Whether this pattern satisfies every supplied filter.

        Args:
            category: Exact category match, or None to not filter.
            complexity: Exact complexity match, or None to not filter.
            needle: What the caller asked for, or empty to not filter.
                Read by `answers`, the one match rule.

        Returns:
            True when all supplied filters match — they compose, so an
            unmet filter excludes and no filter admits everything.
        """
        if category is not None and self.category != category:
            return False
        if complexity is not None and self.complexity != complexity:
            return False
        # §3.7 fixes which fields `query` searches, and `code` is
        # deliberately not among them: a hit inside an implementation
        # would surface a pattern whose description never claims the
        # thing the caller asked about. This tuple was also written out
        # as a module constant that nothing read — two statements of one
        # rule, which is how they drift apart.
        #
        # The matching itself is `answers` and not a substring test.
        # C11 reported that `"tenant alert"` found nothing because no
        # identifier contains a space; the fix reached the index and the
        # source search and never reached here, so `patterns` went on
        # answering nothing to words the operation beside it answered.
        # An id is an identifier and is matched with its boundaries
        # removed; a name and a description are prose and are matched as
        # written, because flattening a sentence invents matches across
        # its word boundaries.
        return answers(needle, (self.id,), f"{self.name}\n{self.description}")

    def sort_key(self) -> str:
        """Ordering key for this pattern (§3.7).

        Returns:
            The id, NFC-normalized and case-folded, so two requests
            agree and two surfaces agree with each other — the same ids
            composed differently in Unicode would otherwise order
            differently.
        """
        return unicodedata.normalize("NFC", self.id).casefold()


class _UsagePatternsSlice(BaseModel):
    """The slice of usage-patterns.json the patterns operation reads."""

    patterns: list[JsonValue] | None = Field(default=None)


class _GraphEdge(BaseModel):
    """The slice of one api-graph edge the graph walk reads.

    `from` is a Python keyword, so the wire names are aliased rather
    than worked around at every access — which is what a caller doing
    `edge.get("from")` was doing.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    source: str = Field(default="", alias="from")
    target: str = Field(default="", alias="to")

    def is_complete(self) -> bool:
        """Whether the edge names both of its ends.

        Returns:
            False when the publisher left either end out or empty.
        """
        return bool(self.source and self.target)

    def connects(self, reached: frozenset[str]) -> bool:
        """Whether both ends of this edge are inside a neighbourhood.

        Args:
            reached: The names the walk kept. A set, not the node map:
                membership is the entire question, and handing this the
                payloads too would let a later edit read node contents
                it has no business reading.

        Returns:
            True when the edge is internal to the answer. An edge with
            one end outside would point at a node the caller was not
            given, which is worse than omitting it.
        """
        return bool(self.source) and self.source in reached and self.target in reached

    def to_wire(self) -> JsonObject:
        """This edge as the caller receives it.

        `extra="allow"` keeps whatever else the publisher declared on the
        edge — a kind, a weight — so routing an edge through this model
        is lossless and the raw entry is never needed again.

        Returns:
            The edge, wire names restored.
        """
        return self.model_dump(by_alias=True)


class _GraphNode(BaseModel):
    """One node of a neighbourhood, on its way back to the caller.

    Attributes:
        name: The qualified name, which is ours — it keys the graph.
        payload: What the publisher declared about it. Not modelled on
            purpose — node contents are the publisher's schema, we route
            them rather than read them, and declaring fields here would
            drop any a future api-graph version adds. `JsonValue` rather
            than `Any` because it came out of a JSON document and goes
            back into one: it carries the same pass-through and rejects
            what could never have been in either.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    payload: JsonValue = Field(default=None)


class _Neighbourhood(BaseModel):
    """What a graph walk found: nodes, the edges among them, and honesty.

    This replaced a bare ``(dict, list, bool)`` returned positionally.
    The call site unpacked it as ``walked, reached, truncated`` while the
    walk itself called the *nodes* `reached` — two names for one thing
    and one name for two, which is the failure mode an unnamed tuple
    invites and a type forecloses.

    Attributes:
        nodes: In breadth-first order. §3.8's answer is ordered, which is
            why this is a sequence and not the membership set.
        edges: The edges internal to those nodes, typed. They were
            flattened to dicts here — `typed_edges()` parsed each one
            and `to_wire()` immediately undid that — so the walk that
            decided which edges to keep held the only typed view and
            threw it away before returning. Publisher fields stay
            intact: `_GraphEdge` allows extras.
        matched: How many nodes the walk reached before the cap
            applied (§3.5.1). The walk used to break the moment it hit
            the cap, so it never knew this number, and `truncated:
            true, cap: 25` could not tell 26 reachable nodes from
            1,300. Standard 0.9.0 makes the count required.
    """

    model_config = ConfigDict(frozen=True)

    nodes: tuple[_GraphNode, ...] = Field(default=())
    edges: tuple[_GraphEdge, ...] = Field(default=())
    matched: int = Field(default=0, ge=0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def truncated(self) -> bool:
        """Whether the node cap cut the answer short.

        DERIVED, not stored. The standard's own words are that
        `matched` exceeds `cap` exactly when `truncated` is true, and
        that the schema cannot express it. A settable boolean beside
        the count is a second place for the same fact to live, which
        is the defect this package has spent ten rounds removing.

        Returns:
            True when the walk reached more nodes than the cap keeps.
        """
        return self.matched > MAX_GRAPH_NODES

    def names(self) -> frozenset[str]:
        """The names in this neighbourhood.

        Returns:
            The set membership tests want, derived rather than stored so
            it cannot drift from `nodes`.
        """
        return frozenset(node.name for node in self.nodes)

    def node_map(self) -> JsonObject:
        """The nodes as the envelope carries them.

        Returns:
            Name to payload. A dict preserves insertion order, so the
            breadth-first order survives into the JSON.
        """
        return {node.name: node.payload for node in self.nodes}

    def edge_list(self) -> list[JsonObject]:
        """The edges as the envelope carries them.

        The flattening happens here, at the one place that publishes,
        rather than on the way in.

        Returns:
            The internal edges, in declared order.
        """
        return [edge.to_wire() for edge in self.edges]


class _ApiGraphSlice(BaseModel):
    """The slice of api-graph.json the graph operation reads."""

    nodes: JsonObject = Field(default_factory=dict)
    edges: list[JsonValue] = Field(default_factory=list)

    def neighbourhood(self, start: str, depth: int) -> _Neighbourhood:
        """Breadth-first neighbourhood of one symbol (§3.8).

        Depth bounds the walk; the cap bounds the answer; **the cap
        wins**. A neighbourhood cut short by the cap is reported
        truncated, which is the only honest thing to say: a caller
        cannot tell a small neighbourhood from a cut one otherwise.

        A method rather than a free function taking the graph as its
        first argument — walking these edges needs `nodes`, `edges` and
        the parse rules for both, and nothing outside this class has a
        reason to hold all three.

        Args:
            start: The symbol to walk from.
            depth: How many hops.

        Returns:
            The neighbourhood. An unknown symbol yields an empty one:
            the graph declaring no relationships for a name is not the
            document being absent, and it is not evidence the symbol
            does not exist — that is `resolve`'s question.
        """
        if start not in self.nodes:
            return _Neighbourhood()

        # The whole walk, then the cap. Breaking at the cap meant the
        # count of what was reachable was never known, so the envelope
        # could say a view was cut without saying by how much
        # (§3.5.1 at standard 0.9.0). The walk is bounded by the
        # document's own node count either way, and that document is
        # already parsed and in memory.
        adjacency = self.adjacency()
        reached: JsonObject = {}
        frontier = [start]
        for _ in range(max(depth, 0) + 1):
            next_frontier: list[str] = []
            for name in frontier:
                if name in reached or name not in self.nodes:
                    continue
                reached[name] = self.nodes[name]
                next_frontier.extend(sorted(adjacency.get(name, [])))
            if not next_frontier:
                break
            frontier = next_frontier

        # Breadth-first order is the answer's order (§3.8), so the cap
        # keeps the nearest nodes rather than an arbitrary slice.
        kept_names = list(reached)[:MAX_GRAPH_NODES]
        kept = frozenset(kept_names)
        return _Neighbourhood(
            nodes=tuple(
                _GraphNode(name=name, payload=reached[name]) for name in kept_names
            ),
            edges=tuple(edge for edge in self.typed_edges() if edge.connects(kept)),
            matched=len(reached),
        )

    def adjacency(self) -> dict[str, list[str]]:
        """Undirected adjacency over the declared edges.

        Returns:
            Each node to its neighbours. Undirected because §3.8 asks
            for a *neighbourhood*: what a symbol relates to includes
            what relates to it.
        """
        neighbours: dict[str, list[str]] = {}
        for edge in self.typed_edges():
            if not edge.is_complete():
                continue
            neighbours.setdefault(edge.source, []).append(edge.target)
            neighbours.setdefault(edge.target, []).append(edge.source)
        return neighbours

    def typed_edges(self) -> list[_GraphEdge]:
        """The declared edges, parsed at the publisher boundary.

        Returns:
            One typed edge per well-formed entry. A malformed entry is
            skipped rather than coerced: publisher data is a true
            boundary, and a half-read edge would connect the wrong
            things.
        """
        parsed: list[_GraphEdge] = []
        for raw in self.edges:
            try:
                parsed.append(_GraphEdge.model_validate(raw))
            except ValidationError:
                continue
        return parsed
