"""The §3 operations themselves, and the envelope discipline around them.

Every public method returns a typed §4 envelope — never an exception and
never a raw dict. Internally the operations raise `DiscoveryError` so the
failing condition stays next to its cause; `_as_envelope` converts that
into the §4.3 envelope at the boundary, which is why the decorator's
return type is constrained rather than left as a bare Callable.

Reading order: identity resolution comes from `inventory`, publisher JSON
is parsed by `documents`, symbol lookup by `source`. What is left here is
the contract logic — what may be served, what counts as absent, and what
each operation promises about the answer it gives.
"""

from __future__ import annotations

import importlib.util
import json
from importlib import metadata as importlib_metadata
from pathlib import Path

from pydantic import JsonValue, ValidationError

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
    MAX_LIST_ENTRIES,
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
    ListEnvelope,
    PackageRow,
    PatternsEnvelope,
    ResolveEnvelope,
)
from miri_framework.mcp.envelopes import _as_envelope, raise_stateless_cursor
from miri_framework.mcp.source import _scan_source

from ...core.generation.lifecycle import DocumentIdentity
from .claims import signature_disputed
from .constants import (
    _PACKAGE_PATTERN,
    _SYMBOL_PATTERN,
    AGENT_METADATA_DIR,
    DOC_API_GRAPH,
    DOC_LIFECYCLE,
    DOC_MIGRATION_GUIDE,
    DOC_SDK_MANIFEST,
    DOC_USAGE_PATTERNS,
    JSON_SUFFIX,
    MAX_SYMBOL_SEGMENTS,
    SERVABLE_DOCUMENTS,
    _purl_coordinates,
)
from .inventory import InstalledInventory, ResolvedPackage
from .schema_gate import schema_violations


class LocalMetadataProvider:
    """Read-only §3 operations over the installed environment."""

    def _inventory(self) -> InstalledInventory:
        """Scan the installed environment.

        Returns:
            The current inventory (rescanned per call: installs can
            change between queries in a long-lived session).
        """
        return InstalledInventory.scan()

    def _metadata_dir(self, package: str) -> Path | None:
        """The package's agent-metadata directory, resolved import-free.

        Args:
            package: Top-level import name.

        Returns:
            The directory path, or None when the package ships none.

        Raises:
            DiscoveryError: NOT_DISCOVERABLE when the package cannot be
                resolved without importing it (§5).
        """
        try:
            spec = importlib.util.find_spec(package)
        except (ImportError, ValueError) as exc:
            raise DiscoveryError(DiscoveryErrorCode.NOT_DISCOVERABLE) from exc
        if spec is None or spec.origin is None:
            raise DiscoveryError(DiscoveryErrorCode.NOT_DISCOVERABLE)
        candidate = Path(spec.origin).parent / AGENT_METADATA_DIR
        return candidate if candidate.is_dir() else None

    def _resolve(self, package: str) -> ResolvedPackage:
        """Resolve one import name to its installed identity (§3.1, §5).

        Args:
            package: Top-level import name.

        Returns:
            The resolved identity (its metadata_dir may be None —
            shipping no metadata is absence, not failure).

        Raises:
            DiscoveryError: PACKAGE_NOT_INSTALLED, AMBIGUOUS_PACKAGE, or
                NOT_DISCOVERABLE.
        """
        # §3.0: reject the grammar BEFORE resolution. A dotted name would
        # have the import system run the parent package's __init__ on the
        # way to the target, which §5 forbids outright.
        if not _PACKAGE_PATTERN.match(package):
            raise DiscoveryError(DiscoveryErrorCode.INVALID_INPUT)
        distribution_name = self._inventory().resolve_distribution(package)
        return ResolvedPackage.build(
            package, distribution_name, self._metadata_dir(package)
        )

    def _documents_of(self, resolved: ResolvedPackage) -> list[str]:
        """The servable documents a resolved package actually ships.

        Args:
            resolved: The resolved package identity.

        Returns:
            Sorted document names — the input domain for `document`.
        """
        documents: set[str] = set()
        directory = resolved.metadata_dir
        if directory is not None:
            for entry in directory.glob(f"*{JSON_SUFFIX}"):
                if entry.name in SERVABLE_DOCUMENTS:
                    documents.add(entry.name)
        return sorted(documents)

    def _dist_info_text(self, resolved: ResolvedPackage, filename: str) -> str | None:
        """Read a dist-info file of the resolved distribution.

        Args:
            resolved: The resolved package identity.
            filename: The dist-info member name.

        Returns:
            The text, or None when the distribution does not ship it.
        """
        try:
            distribution = importlib_metadata.distribution(resolved.distribution_name)
        except importlib_metadata.PackageNotFoundError:
            return None
        try:
            return distribution.read_text(filename)
        except OSError:
            return None

    # ------------------------------------------------------------------
    # §3 operations — every return value is a typed §4 envelope.
    # ------------------------------------------------------------------

    @_as_envelope
    def list_packages(
        self, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """§3.1 `list`: installed packages that ship agent metadata.

        Args:
            query: Optional case-insensitive substring filter on the
                package name. Matched as a literal substring, never as a
                pattern (§3.0).
            cursor: A continuation token. This surface is stateless, so
                any cursor is rejected (§3.5.1).

        Returns:
            The list envelope with one identified row per (import,
            distribution) pair, capped and truncation-flagged; or an
            INVALID_CURSOR error when a cursor is supplied.
        """
        if cursor:
            raise_stateless_cursor()
        needle = (query or "").lower()
        rows: list[PackageRow] = []
        for package, distribution_name in self._inventory().pairs():
            if needle and needle not in package.lower():
                continue
            try:
                directory = self._metadata_dir(package)
            except DiscoveryError:
                continue
            if directory is None:
                continue
            resolved = ResolvedPackage.build(package, distribution_name, directory)
            rows.append(
                PackageRow(
                    package=resolved.package,
                    distribution_name=resolved.distribution_name,
                    version=resolved.version,
                    purl=resolved.purl,
                    documents=self._documents_of(resolved),
                )
            )
        return ListEnvelope(
            truncated=len(rows) > MAX_LIST_ENTRIES,
            cap=MAX_LIST_ENTRIES,
            packages=rows[:MAX_LIST_ENTRIES],
        )

    @_as_envelope
    def document(self, package: str, name: str) -> Envelope:
        """§3.2 `document`: one whitelisted document, verbatim.

        Args:
            package: Top-level import name.
            name: A document name from the §3.2 servable whitelist.

        Returns:
            A document envelope, an absent envelope when the package
            ships no such document, or an error envelope
            (DOCUMENT_NOT_SERVABLE for any name off the whitelist —
            never a filesystem error, never the file).
        """
        if name not in SERVABLE_DOCUMENTS:
            return ErrorEnvelope.from_code(
                DiscoveryErrorCode.DOCUMENT_NOT_SERVABLE, package=package
            )
        try:
            resolved = self._resolve(package)
        except DiscoveryError as exc:
            return ErrorEnvelope.from_code(exc.code, package=package)

        try:
            text = self._document_text(resolved, name)
        except DiscoveryError as exc:
            return ErrorEnvelope.from_code(exc.code, package=package)
        if text is None:
            return AbsentEnvelope(
                package=resolved.package,
                purl=resolved.purl,
                name=name,
                reason=f"package ships no {name}",
            )

        if name.endswith(JSON_SUFFIX):
            try:
                payload: JsonValue = json.loads(text)
            except ValueError:
                # Never repair, re-serialize, partially serve, or report
                # a malformed document as absent (§4.3).
                return ErrorEnvelope.from_code(
                    DiscoveryErrorCode.METADATA_UNREADABLE, package=package
                )
            # NOTE — MIRI-SURFACE-012's schema clause is NOT enforced here,
            # deliberately. See _schema_violations() for the contradiction
            # this would create with the standard's own goldens.
        else:
            payload = text

        return DocumentEnvelope(
            package=resolved.package,
            purl=resolved.purl,
            name=name,
            document=payload,
            purl_mismatch=self._claimed_purl(payload, resolved.purl),
            # Whether it claimed one AT ALL, which `purl_mismatch`
            # cannot say: a document agreeing with the derived purl
            # and a document saying nothing both leave it null, so a
            # purl derived from an installed distribution alone read
            # as a declared PyPI identity (reported as C13).
            # True or omitted, never False: see the field's own note.
            purl_declared=bool(DocumentIdentity.claimed_purl(payload)) or None,
        )

    @staticmethod
    def _claimed_purl(payload: JsonValue, derived: str) -> str | None:
        """The purl a served document claims for itself, when it disagrees.

        §4.1.1: the envelope's purl is derived from the installed
        distribution's METADATA and is never read from a served document.
        Where the document claims a different one, the surface serves the
        derived value AND reports the rejected claim, so the disagreement
        reaches the caller instead of being silently resolved. Schema
        validation cannot substitute for this: a document can satisfy its
        schema completely and still name a package it is not.

        Args:
            payload: The parsed document body, or markdown text.
            derived: The purl derived from the installed distribution.

        Returns:
            The conflicting claim, or None when the document made no
            claim or agreed with the derived value.
        """
        claimed = DocumentIdentity.claimed_purl(payload)
        if not claimed:
            return None
        if _purl_coordinates(claimed) == _purl_coordinates(derived):
            return None
        return claimed

    def _document_text(self, resolved: ResolvedPackage, name: str) -> str | None:
        """Raw bytes of one whitelisted document, from its real home.

        Args:
            resolved: The resolved package identity.
            name: A whitelisted document name.

        Returns:
            The text, or None when the package ships no such document.

        Raises:
            DiscoveryError: DOCUMENT_NOT_SERVABLE when the path does not
                resolve to a regular file physically inside the package's
                agent-metadata directory (MIRI-SURFACE-021).
        """
        if resolved.metadata_dir is None:
            return None
        path = resolved.metadata_dir / name

        # A whitelisted NAME is not a safe PATH. Reject a symlink outright
        # and require the realpath to stay inside the directory: the
        # fixture pack ships a package whose `usage-patterns.json` is a
        # symlink to a file that is not part of the package at all.
        if path.is_symlink():
            raise DiscoveryError(DiscoveryErrorCode.DOCUMENT_NOT_SERVABLE)
        if not path.is_file():
            return None
        try:
            real_path = path.resolve(strict=True)
            real_root = resolved.metadata_dir.resolve(strict=True)
        except OSError as exc:
            raise DiscoveryError(DiscoveryErrorCode.DOCUMENT_NOT_SERVABLE) from exc
        if not real_path.is_relative_to(real_root) or not real_path.is_file():
            raise DiscoveryError(DiscoveryErrorCode.DOCUMENT_NOT_SERVABLE)
        try:
            return real_path.read_text(encoding="utf-8")
        except OSError:
            return None

    def _schema_violations(self, name: str, payload: JsonValue) -> bool:
        """Whether a served document violates its published schema.

        UNUSED at the serving path, and deliberately so: the standard's
        own adversarial goldens require documents that fail their
        schemas to be served. `schema_gate` carries the full reasoning
        and the upstream reference.

        Args:
            name: The document name.
            payload: The parsed document.

        Returns:
            True when a schema exists and the payload fails it.
        """
        return schema_violations(name, payload)

    def _package_root(self, package: str) -> Path | None:
        """The installed package directory, resolved import-free.

        Args:
            package: Top-level import name.

        Returns:
            The package directory, or None when it cannot be located.
        """
        try:
            spec = importlib.util.find_spec(package)
        except (ImportError, ValueError):
            return None
        if spec is None or spec.origin is None:
            return None
        return Path(spec.origin).parent

    @_as_envelope
    def resolve(self, package: str, symbol: str) -> Envelope:
        """§3.6 `resolve`: does this symbol exist in the installed source?

        Determined by PARSING the installed package — never importing it
        (§5, §3.6.1), so an unvetted package is read and never run.

        The answer is deliberately asymmetric: found means defined here,
        at this line; not-found means only "no static definition", since
        a surface built at runtime is invisible to static analysis. The
        two are reported distinctly rather than collapsed, because a
        consumer must not read the second as proof of absence.

        Args:
            package: Top-level import name.
            symbol: Dotted qualified name (e.g. ``Greeter.greet``).

        Returns:
            A resolve envelope, or an error envelope.
        """
        if not _SYMBOL_PATTERN.match(symbol or "") or (
            symbol.count(".") + 1 > MAX_SYMBOL_SEGMENTS
        ):
            raise DiscoveryError(DiscoveryErrorCode.INVALID_INPUT)
        resolved = self._resolve(package)
        root = self._package_root(package)
        if root is None:
            raise DiscoveryError(DiscoveryErrorCode.NOT_DISCOVERABLE)

        scan = _scan_source(root)
        # A name defined in two files has two answers, and the scan has
        # no basis for choosing. The publisher's own index does: it says
        # which file it meant. Looked up only when the scan is actually
        # ambiguous, so the ordinary symbol costs no manifest read.
        resolution = scan.resolve(
            symbol,
            self._declared_file(package, symbol) if scan.is_ambiguous(symbol) else "",
        )
        return ResolveEnvelope(
            package=resolved.package,
            purl=resolved.purl,
            symbol=symbol,
            resolution=resolution,
        )

    def _declared_file(self, package: str, symbol: str) -> str:
        """Where the publisher's index says one symbol lives.

        Read to choose among definitions already parsed, and for
        nothing else: the value is publisher-controlled text, so it is
        never opened, never joined to a path and never reported back.

        Args:
            package: Top-level import name.
            symbol: The dotted qualified name.

        Returns:
            The declared path, or "" when the manifest carries no
            pointer for the symbol or could not be read.
        """
        envelope = self.document(package, DOC_SDK_MANIFEST)
        if not isinstance(envelope, DocumentEnvelope):
            return ""
        try:
            manifest = _ManifestSlice.model_validate(envelope.document)
        except ValidationError:
            return ""
        entry = manifest.ordered_entries().get(symbol)
        return (entry.file or "") if entry is not None else ""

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
        matched = [raw for _, raw in selected]
        truncated = len(matched) > MAX_PATTERN_ENTRIES
        return PatternsEnvelope(
            package=document_envelope.package,
            purl=document_envelope.purl,
            truncated=truncated,
            cap=MAX_PATTERN_ENTRIES,
            patterns=matched[:MAX_PATTERN_ENTRIES],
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
            truncated=found.truncated,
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
        # `reason` is "free text for humans; consumers MUST NOT branch
        # on it", so there is no slot an agent may act on. A consumer
        # team reported that `truncated: true, cap: 25` cannot
        # distinguish 26 matches from 1,350, and that an empty view
        # reads as absence though this operation never proves absence.
        # Written up as a proposal in standards-contribution/
        # consumer-surface-vocabulary-limits.md rather than routed
        # around: a surface that adds a key its peers do not have
        # produces consumers that work against one implementation.
        truncated = len(entries) > MAX_INDEX_ENTRIES
        if truncated:
            entries = dict(list(entries.items())[:MAX_INDEX_ENTRIES])
        return ApiIndexEnvelope(
            package=manifest_envelope.package,
            purl=manifest_envelope.purl,
            truncated=truncated,
            cap=MAX_INDEX_ENTRIES,
            entries=entries,
            purl_mismatch=manifest_envelope.purl_mismatch,
        )
