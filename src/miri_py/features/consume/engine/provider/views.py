"""The §3.5 to §3.8 derived views, built over a served document.

Split out of `operations.py` for the 700-line cap, along the seam the
contract already draws. Everything here takes a document this surface
already served and derives a narrower answer from it: a lifecycle
slice, a migration guide, a filtered pattern list, a graph
neighbourhood, an api-index view. None of it resolves identity, reads
the filesystem or parses a document for the first time.

Three of the five are CAPPED, and from standard 0.9.0 a capped
operation must report how many items it selected before the cap
applied (§3.5.1). That count is `matched`, we asked for it, and
`CappedEnvelope` derives `truncated` from it so the two cannot
disagree.

The mixin declares the two things it needs from its host and nothing
else, so the host cannot quietly grow a dependency this half relies on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from miri_framework.json_types import JsonValue
from miri_framework.mcp.documents import (
    _ApiGraphSlice,
    _ManifestSlice,
    _PatternFields,
    _UsagePatternsSlice,
)
from miri_framework.mcp.envelope import (
    DEFAULT_GRAPH_DEPTH,
    MAX_GRAPH_NODES,
    MAX_INDEX_ENTRIES,
    MAX_PATTERN_ENTRIES,
    AbsentEnvelope,
    ApiIndexEntry,
    ApiIndexEnvelope,
    DiscoveryError,
    DiscoveryErrorCode,
    DocumentEnvelope,
    Envelope,
    ErrorEnvelope,
    GraphEnvelope,
    PatternsEnvelope,
)
from miri_framework.mcp.envelopes import _as_envelope, raise_stateless_cursor
from miri_framework.mcp.source import _scan_source

from .claims import signature_disputed
from .constants import (
    _SYMBOL_PATTERN,
    DOC_API_GRAPH,
    DOC_LIFECYCLE,
    DOC_MIGRATION_GUIDE,
    DOC_SDK_MANIFEST,
    DOC_USAGE_PATTERNS,
)


class _ServesDocuments(Protocol):
    """What a derived view needs from the surface hosting it."""

    def document(self, package: str, name: str) -> Envelope:
        """One whitelisted document, verbatim.

        Args:
            package: Top-level import name.
            name: The document's filename.

        Returns:
            The document envelope, an absence, or an error.
        """
        ...

    def _package_root(self, package: str) -> Path | None:
        """The installed package directory, resolved import-free.

        Args:
            package: Top-level import name.

        Returns:
            The directory, or None.
        """
        ...


class DerivedViews(_ServesDocuments):
    """The five §3.5 to §3.8 views, mixed into the local surface.

    Inherits the protocol it depends on, so mypy checks the two calls
    these views make against the host rather than trusting them. A host
    that stopped serving documents would fail here rather than at run
    time.
    """

    def lifecycle(self, package: str) -> Envelope:
        """§3.3 `lifecycle`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Exactly what `document(package, "lifecycle.json")` returns.
        """
        return self.document(package, DOC_LIFECYCLE)

    @_as_envelope
    def migration_guide(self, package: str) -> Envelope:
        """§3.4 `migration-guide`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Exactly what `document(package, "migration-guide.json")` returns.
        """
        return self.document(package, DOC_MIGRATION_GUIDE)

    @_as_envelope
    def patterns(
        self,
        package: str,
        category: str | None = None,
        complexity: str | None = None,
        query: str | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """§3.7 `patterns`: a filtered view of the usage patterns.

        Each matching pattern is carried whole. Filters compose — every
        one supplied must match — and `query` is matched against `id`,
        `name` and `description` but deliberately **not** `code`: a
        substring search over code would surface patterns whose
        implementation mentions a term their description never claims,
        which is a different question than the caller asked.

        Args:
            package: Top-level import name.
            category: Exact category match.
            complexity: Exact complexity match.
            query: Case-insensitive literal substring (§3.0).
            cursor: A continuation token; this surface is stateless.

        Returns:
            A patterns envelope, an absence when the package ships no
            usage-patterns document, or an error.
        """
        if cursor:
            raise_stateless_cursor()
        document_envelope = self.document(package, DOC_USAGE_PATTERNS)
        if not isinstance(document_envelope, DocumentEnvelope):
            return document_envelope

        try:
            slice_ = _UsagePatternsSlice.model_validate(document_envelope.document)
        except ValidationError:
            slice_ = _UsagePatternsSlice()
        if slice_.patterns is None:
            return AbsentEnvelope(
                package=document_envelope.package,
                purl=document_envelope.purl,
                name=DOC_USAGE_PATTERNS,
                reason="usage-patterns.json declares no patterns",
            )

        needle = (query or "").lower()
        # The pattern is carried WHOLE (§3.7); only the filter decision is
        # typed. Each entry is paired with the slice that decided it, so
        # the payload stays the publisher's bytes and the reasoning does
        # not read raw keys.
        selected: list[tuple[str, JsonValue]] = []
        for raw in slice_.patterns:
            try:
                fields = _PatternFields.model_validate(raw)
            except ValidationError:
                continue
            if fields.matches(category, complexity, needle):
                selected.append((fields.sort_key(), raw))
        selected.sort(key=lambda pair: pair[0])
        chosen = [raw for _, raw in selected]
        return PatternsEnvelope(
            package=document_envelope.package,
            purl=document_envelope.purl,
            matched=len(chosen),
            cap=MAX_PATTERN_ENTRIES,
            patterns=chosen[:MAX_PATTERN_ENTRIES],
            purl_mismatch=document_envelope.purl_mismatch,
        )

    @_as_envelope
    def graph(
        self,
        package: str,
        symbol: str,
        depth: int | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """§3.8 `graph`: the declared neighbourhood of one symbol.

        Breadth-first from `symbol`, out to `depth` hops, bounded by the
        node cap. Where the two disagree the **cap wins**: depth bounds
        the walk, the cap bounds the answer.

        Args:
            package: Top-level import name.
            symbol: The dotted qualified name to start from.
            depth: Hops to walk; one by default.
            cursor: Always rejected. §3.8 puts graph among the bounded
                operations because its answer is *ordered*, not because
                it is continuable — there is no continuation to resume.

        Returns:
            A graph envelope, an absence when the package ships no
            api-graph document, or an error. An unknown symbol is a
            present answer with an empty neighbourhood: the graph
            declaring no relationships for a name is not the same as the
            document being missing.
        """
        if cursor:
            raise_stateless_cursor()
        if not _SYMBOL_PATTERN.match(symbol or ""):
            raise DiscoveryError(DiscoveryErrorCode.INVALID_INPUT)

        document_envelope = self.document(package, DOC_API_GRAPH)
        if not isinstance(document_envelope, DocumentEnvelope):
            return document_envelope

        try:
            graph = _ApiGraphSlice.model_validate(document_envelope.document)
        except ValidationError:
            return AbsentEnvelope(
                package=document_envelope.package,
                purl=document_envelope.purl,
                name=DOC_API_GRAPH,
                reason="api-graph.json declares no graph",
            )

        hops = depth or DEFAULT_GRAPH_DEPTH
        found = graph.neighbourhood(symbol, hops)
        return GraphEnvelope(
            package=document_envelope.package,
            purl=document_envelope.purl,
            symbol=symbol,
            matched=found.matched,
            cap=MAX_GRAPH_NODES,
            depth=hops,
            nodes=found.node_map(),
            edges=found.edge_list(),
            purl_mismatch=document_envelope.purl_mismatch,
        )

    @_as_envelope
    def api_index(
        self, package: str, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """§3.5 `api-index`: a capped routing view of the SDK manifest.

        api-index confirms presence; it can never prove absence — a
        symbol may be missing because it was capped or query-filtered.
        Existence is settled by introspecting the installed package.

        Args:
            package: Top-level import name.
            query: Case-insensitive substring filter over names/purposes,
                matched literally (§3.0).
            cursor: A continuation token. This surface is stateless, so
                any cursor is rejected (§3.5.1).

        Returns:
            An api-index envelope (entries carry type and purpose;
            signature and file only where the producer supplies them),
            an absent envelope when the package ships no manifest
            api_index, or an error envelope.
        """
        if cursor:
            raise_stateless_cursor()
        manifest_envelope = self.document(package, DOC_SDK_MANIFEST)
        if isinstance(manifest_envelope, ErrorEnvelope):
            return manifest_envelope
        if isinstance(manifest_envelope, AbsentEnvelope):
            return manifest_envelope
        if not isinstance(manifest_envelope, DocumentEnvelope):
            return ErrorEnvelope.from_code(
                DiscoveryErrorCode.METADATA_UNREADABLE, package=package
            )

        # Parse the publisher slice at the boundary; tolerate anything.
        try:
            manifest = _ManifestSlice.model_validate(manifest_envelope.document)
        except ValidationError:
            manifest = _ManifestSlice()
        if manifest.api_index is None:
            return AbsentEnvelope(
                package=manifest_envelope.package,
                purl=manifest_envelope.purl,
                name=DOC_SDK_MANIFEST,
                reason="sdk-manifest.json declares no api_index",
            )

        needle = (query or "").lower()
        # Scanned once for the whole view, not per entry. Only where
        # the package is locatable: a surface that cannot read the
        # source still serves the index, it just checks nothing.
        root = self._package_root(package)
        scan = _scan_source(root) if root is not None else None
        entries: dict[str, ApiIndexEntry] = {}
        for symbol, candidate in manifest.ordered_entries().items():
            if not candidate.matches(needle, symbol):
                continue
            entries[symbol] = ApiIndexEntry(
                type=candidate.type,
                purpose=candidate.purpose,
                signature=candidate.signature or None,
                file=candidate.file or None,
                signature_disputed=signature_disputed(
                    scan, symbol, candidate.signature or "", candidate.file or ""
                ),
                matched_member=candidate.matched_member(needle, symbol),
            )
        # NOTE: how many matched and how many the index holds cannot be
        # published. §4.1 reserves the envelope's top-level keys and
        # A consumer team reported that `truncated: true, cap: 25`
        # cannot distinguish 26 matches from 1,350, and that an empty
        # view reads as absence though this operation never proves
        # absence. We wrote it up as a proposal rather than routing
        # around it, because a surface that adds a key its peers do not
        # have produces consumers that work against one
        # implementation. Standard 0.9.0 added `matched`, so the count
        # is now the shared vocabulary and travels here.
        #
        # `reason` is still "free text for humans; consumers MUST NOT
        # branch on it", so it remains no slot an agent may act on.
        selected = len(entries)
        if selected > MAX_INDEX_ENTRIES:
            entries = dict(list(entries.items())[:MAX_INDEX_ENTRIES])
        return ApiIndexEnvelope(
            package=manifest_envelope.package,
            purl=manifest_envelope.purl,
            matched=selected,
            cap=MAX_INDEX_ENTRIES,
            entries=entries,
            purl_mismatch=manifest_envelope.purl_mismatch,
        )
