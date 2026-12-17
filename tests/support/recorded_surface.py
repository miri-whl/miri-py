"""A Discovery Contract surface built from recordings, not from our own.

Consumer Conformance §6 clause 2: *the reference consumer and the
reference surface MUST NOT share the code under test*, and where they do,
the suite drives the consumer against recorded fixture responses instead
of a live surface. Our consumer defaults to `MetadataProvider` — the very
surface this project also ships — so driving it live made every consumer
result depend on our surface being right. The tests still passed, which
is exactly the problem: a shared bug would have been invisible to both.

This module is that replacement. It answers the §3 operations from:

* **recordings** (`tests/fixtures/consumption/recordings/*.json`) for
  every envelope decision — served, absent, or error, and with what
  identity. Those are authored from §3 and §4, never captured from our
  provider, so a provider that decided wrongly cannot teach the consumer
  the same mistake.
* **the upstream fixture pack** for publisher bytes. A document's body is
  the *package's* data, not the surface's answer, so taking it from the
  vendored fixture is not circular — it is the same input a third party
  would use.
* **the contract's own derivation rules** for the two projected
  operations, re-implemented here from §3.5 and §3.6.

The independence is mechanically checkable, which is how §6 says to check
it ("detectable via import graph analysis"): this module imports no
`miri_py` code except the §4 envelope models it must speak, and a test
pins that.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

from miri_py.features.consume.engine.envelope import (
    AbsentEnvelope,
    ApiIndexEntry,
    ApiIndexEnvelope,
    DiscoveryErrorCode,
    DocumentEnvelope,
    Envelope,
    ErrorEnvelope,
    GraphEnvelope,
    ListEnvelope,
    PackageRow,
    PatternsEnvelope,
    Resolution,
    ResolutionEvidence,
    ResolveEnvelope,
)

FIXTURE_ROOT: Final[Path] = (
    Path(__file__).resolve().parents[1] / "fixtures" / "consumption"
)
# Deliberately OUTSIDE the vendored fixture tree. `sync_fixtures.py` owns
# that directory exclusively and rmtree's it on every sync — which
# silently deleted these recordings the first time it ran after they were
# written. Authored content does not live in a directory a sync script is
# the sole writer of.
RECORDINGS_ROOT: Final[Path] = FIXTURE_ROOT.parent / "recordings"
METADATA_ROOT: Final[Path] = FIXTURE_ROOT / "metadata"
SOURCE_ROOT: Final[Path] = FIXTURE_ROOT / "src"

# §3.5: the routing view is capped and the cap is declared on the wire.
MAX_INDEX_ENTRIES: Final[int] = 25
MAX_LIST_ENTRIES: Final[int] = 100
# §3.7/§3.8. Restated here rather than imported from the surface under
# test: §6.2 forbids the reference consumer and the surface sharing code,
# and a cap is exactly the kind of value where agreeing by construction
# would hide a disagreement.
MAX_PATTERN_ENTRIES: Final[int] = 10
MAX_GRAPH_NODES: Final[int] = 50
DEFAULT_GRAPH_DEPTH: Final[int] = 1

JSON_SUFFIX: Final[str] = ".json"


class RecordedDocument(BaseModel):
    """What the recording says one document request answers with.

    Attributes:
        body: An authored body, carried inline. The vendored fixture pack
            supplies real publisher bytes for the packages it covers, but
            it cannot supply a case it does not contain — and it is owned
            by `sync_fixtures.py`, which rmtree's it on every run, so a
            case authored *into* it would not survive. Inline bodies keep
            authored data in the recording, which is ours. Takes
            precedence over `body_file`.
    """

    model_config = ConfigDict(frozen=True)

    outcome: str = Field(default="absent")
    body_file: str = Field(default="")
    body: dict[str, Any] | None = Field(default=None)
    error_code: str = Field(default="")
    reason: str = Field(default="")
    why: str = Field(default="")

    def is_served(self) -> bool:
        """Whether the surface returns the document.

        Returns:
            True for a §4.1 served response.
        """
        return self.outcome == "served"

    def is_error(self) -> bool:
        """Whether the surface declines with a coded failure.

        Returns:
            True for a §4.3 error response.
        """
        return self.outcome == "error"


class Recording(BaseModel):
    """One variant's complete recorded surface behaviour."""

    model_config = ConfigDict(frozen=True)

    variant: str = Field(default="")
    # Which vendored metadata pack supplies publisher bytes. Defaults to
    # the variant's own. An authored variant that only overrides one
    # document borrows the rest rather than duplicating a package's real
    # metadata into a recording, where it would drift from the pack on
    # the next sync.
    metadata_variant: str = Field(default="")
    package: str = Field(default="")
    distribution_name: str = Field(default="")
    version: str = Field(default="")
    source_tree: str = Field(default="")
    purl: str = Field(default="")
    purl_mismatch: str = Field(default="")
    notes: list[str] = Field(default_factory=list)
    documents: dict[str, RecordedDocument] = Field(default_factory=dict)

    @classmethod
    def load(cls, variant: str) -> Recording:
        """Read one variant's recording.

        Args:
            variant: The fixture variant name.

        Returns:
            The parsed recording.
        """
        raw = json.loads((RECORDINGS_ROOT / f"{variant}.json").read_text())
        return cls.model_validate(raw)

    def document_for(self, name: str) -> RecordedDocument:
        """The recorded answer for one document name.

        Args:
            name: A servable document name.

        Returns:
            Its recorded response. A name the recording does not mention
            is an absence, which is the honest default: the recording
            enumerates the whole §3.2 whitelist, so an unmentioned name
            is one no variant ships.
        """
        return self.documents.get(name, RecordedDocument())


class RecordedSurface:
    """The §3 operations, answered from a recording.

    Exposes the same call shape the consumer already uses, so swapping it
    in is a constructor argument rather than a change to the consumer —
    which matters: a consumer altered to be testable would no longer be
    the consumer under test.
    """

    def __init__(self, variant: str) -> None:
        """Bind to one fixture variant's recording.

        Args:
            variant: The fixture variant name.
        """
        self.recording = Recording.load(variant)
        self._definitions: dict[str, tuple[str, str, int]] | None = None

    # ---- §3.1 -----------------------------------------------------------

    def list_packages(
        self, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """§3.1 `list`: the installed packages that ship agent metadata.

        Args:
            query: Case-insensitive substring filter on the package name.
            cursor: A continuation token; this surface is stateless.

        Returns:
            The list envelope, or an INVALID_CURSOR error.
        """
        if cursor:
            return ErrorEnvelope.from_code(DiscoveryErrorCode.INVALID_CURSOR)
        needle = (query or "").lower()
        rows: list[PackageRow] = []
        if not needle or needle in self.recording.package.lower():
            rows.append(
                PackageRow(
                    package=self.recording.package,
                    distribution_name=self.recording.distribution_name,
                    version=self.recording.version,
                    purl=self.recording.purl,
                    documents=sorted(
                        name
                        for name, entry in self.recording.documents.items()
                        if entry.is_served()
                    ),
                )
            )
        return ListEnvelope(
            matched=len(rows),
            cap=MAX_LIST_ENTRIES,
            packages=rows[:MAX_LIST_ENTRIES],
        )

    # ---- §3.2 / §3.3 / §3.4 ---------------------------------------------

    def document(self, package: str, name: str) -> Envelope:
        """§3.2 `document`: one whitelisted document, verbatim.

        Args:
            package: Top-level import name.
            name: A document name from the §3.2 servable whitelist.

        Returns:
            A document, absent, or error envelope, exactly as recorded.
        """
        recorded = self.recording.document_for(name)
        if recorded.is_error():
            return ErrorEnvelope.from_code(
                DiscoveryErrorCode(recorded.error_code), package=package
            )
        if not recorded.is_served():
            return AbsentEnvelope(
                package=package,
                purl=self.recording.purl,
                name=name,
                reason=recorded.reason or f"package ships no {name}",
            )
        return DocumentEnvelope(
            package=package,
            purl=self.recording.purl,
            name=name,
            document=(
                recorded.body
                if recorded.body is not None
                else self._body(recorded.body_file or name)
            ),
            purl_mismatch=self.recording.purl_mismatch or None,
        )

    def lifecycle(self, package: str) -> Envelope:
        """§3.3 `lifecycle`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Whatever `document(package, "lifecycle.json")` returns.
        """
        return self.document(package, "lifecycle.json")

    def migration_guide(self, package: str) -> Envelope:
        """§3.4 `migration-guide`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Whatever `document(package, "migration-guide.json")` returns.
        """
        return self.document(package, "migration-guide.json")

    # ---- §3.5 -----------------------------------------------------------

    def api_index(
        self, package: str, query: str | None = None, cursor: str | None = None
    ) -> Envelope:
        """§3.5 `api-index`: a capped routing view of the manifest.

        Derived here from the manifest the recording serves, applying the
        contract's own rules — literal substring filter, cap, truncation
        flag — rather than calling our surface for them.

        Args:
            package: Top-level import name.
            query: Case-insensitive literal substring filter.
            cursor: A continuation token; this surface is stateless.

        Returns:
            The index envelope, an absence when the package ships no
            manifest api_index, or an error.
        """
        if cursor:
            return ErrorEnvelope.from_code(DiscoveryErrorCode.INVALID_CURSOR)
        manifest_envelope = self.document(package, "sdk-manifest.json")
        if not isinstance(manifest_envelope, DocumentEnvelope):
            return manifest_envelope

        manifest = manifest_envelope.document
        raw_index = manifest.get("api_index") if isinstance(manifest, dict) else None
        if not isinstance(raw_index, dict):
            return AbsentEnvelope(
                package=package,
                purl=self.recording.purl,
                name="sdk-manifest.json",
                reason="sdk-manifest.json declares no api_index",
            )

        needle = (query or "").lower()
        entries: dict[str, ApiIndexEntry] = {}
        for symbol, raw in sorted(raw_index.items()):
            # Publisher data is a true boundary: a value that is not an
            # entry object is skipped, never coerced.
            if not isinstance(raw, dict):
                continue
            purpose = str(raw.get("purpose", ""))
            if (
                needle
                and needle not in symbol.lower()
                and needle not in purpose.lower()
            ):
                continue
            entries[symbol] = ApiIndexEntry(
                type=str(raw.get("type", "")),
                purpose=purpose,
                signature=raw.get("signature") or None,
                file=raw.get("file") or None,
            )
        selected = len(entries)
        if selected > MAX_INDEX_ENTRIES:
            entries = dict(list(entries.items())[:MAX_INDEX_ENTRIES])
        return ApiIndexEnvelope(
            package=package,
            purl=self.recording.purl,
            matched=selected,
            cap=MAX_INDEX_ENTRIES,
            entries=entries,
            purl_mismatch=self.recording.purl_mismatch or None,
        )

    # ---- §3.7 -----------------------------------------------------------

    def patterns(
        self,
        package: str,
        category: str | None = None,
        complexity: str | None = None,
        query: str | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """§3.7 `patterns`: a filtered projection of the usage patterns.

        Derived from the recording independently of our surface, applying
        the contract's own rules: exact category/complexity match, a
        literal substring `query` over id/name/description only, id
        ordering, and the cap.

        `code` is excluded from `query` deliberately — a hit inside an
        implementation would surface a pattern whose description never
        claims the thing the caller asked for.

        Args:
            package: Top-level import name.
            category: Exact category filter.
            complexity: Exact complexity filter.
            query: Literal substring filter over id, name, description.
            cursor: A continuation token; this surface is stateless.

        Returns:
            The patterns envelope, an absence when the package ships no
            usage-patterns array, or an error.
        """
        if cursor:
            return ErrorEnvelope.from_code(DiscoveryErrorCode.INVALID_CURSOR)
        document = self.document(package, "usage-patterns.json")
        if not isinstance(document, DocumentEnvelope):
            return document

        body = document.document
        raw = body.get("patterns") if isinstance(body, dict) else None
        if not isinstance(raw, list):
            return AbsentEnvelope(
                package=package,
                purl=self.recording.purl,
                name="usage-patterns.json",
                reason="usage-patterns.json declares no patterns",
            )

        needle = (query or "").lower()
        matched: list[Any] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            if category is not None and entry.get("category") != category:
                continue
            if complexity is not None and entry.get("complexity") != complexity:
                continue
            if needle and not any(
                needle in str(entry.get(field, "")).lower()
                for field in ("id", "name", "description")
            ):
                continue
            matched.append(entry)

        matched.sort(key=lambda entry: str(entry.get("id", "")).casefold())
        return PatternsEnvelope(
            package=package,
            purl=self.recording.purl,
            matched=len(matched),
            cap=MAX_PATTERN_ENTRIES,
            patterns=matched[:MAX_PATTERN_ENTRIES],
            purl_mismatch=self.recording.purl_mismatch or None,
        )

    # ---- §3.8 -----------------------------------------------------------

    def graph(
        self,
        package: str,
        symbol: str,
        depth: int | None = None,
        cursor: str | None = None,
    ) -> Envelope:
        """§3.8 `graph`: the declared neighbourhood of one symbol.

        Breadth-first from `symbol`, out to `depth` hops, bounded by the
        node cap — and where the two disagree the cap wins, because the
        cap bounds the answer while depth only bounds the walk.

        An unknown symbol is a present answer with an empty
        neighbourhood: the graph declaring no relationships for a name is
        not the document being absent, and is not evidence the symbol
        does not exist.

        Args:
            package: Top-level import name.
            symbol: The dotted qualified name to walk from.
            depth: Hops to walk; one by default.
            cursor: A continuation token; this surface is stateless.

        Returns:
            The graph envelope, an absence when the package ships no
            api-graph, or an error.
        """
        if cursor:
            return ErrorEnvelope.from_code(DiscoveryErrorCode.INVALID_CURSOR)
        document = self.document(package, "api-graph.json")
        if not isinstance(document, DocumentEnvelope):
            return document

        body = document.document if isinstance(document.document, dict) else {}
        nodes = body.get("nodes")
        edges = body.get("edges")
        if not isinstance(nodes, dict):
            return AbsentEnvelope(
                package=package,
                purl=self.recording.purl,
                name="api-graph.json",
                reason="api-graph.json declares no graph",
            )

        pairs = [
            (str(edge.get("from", "")), str(edge.get("to", "")))
            for edge in (edges if isinstance(edges, list) else [])
            if isinstance(edge, dict)
        ]
        neighbours: dict[str, list[str]] = {}
        for source, target in pairs:
            if not source or not target:
                continue
            # Undirected: §3.8 asks for a neighbourhood, and what a
            # symbol relates to includes what relates to it.
            neighbours.setdefault(source, []).append(target)
            neighbours.setdefault(target, []).append(source)

        hops = DEFAULT_GRAPH_DEPTH if depth is None else depth
        # The whole walk, then the cap, which is what the real surface
        # does. Breaking at the cap meant the reachable count was never
        # known, and §3.5.1 requires it from standard 0.9.0.
        reached: dict[str, Any] = {}
        frontier = [symbol] if symbol in nodes else []
        for _ in range(max(hops, 0) + 1):
            nxt: list[str] = []
            for name in frontier:
                if name in reached or name not in nodes:
                    continue
                reached[name] = nodes[name]
                nxt.extend(sorted(neighbours.get(name, [])))
            if not nxt:
                break
            frontier = nxt

        # Breadth-first order is the answer's order, so the cap keeps
        # the nearest nodes. `matched` reports the whole walk.
        kept = {name: reached[name] for name in list(reached)[:MAX_GRAPH_NODES]}
        return GraphEnvelope(
            package=package,
            purl=self.recording.purl,
            symbol=symbol,
            matched=len(reached),
            cap=MAX_GRAPH_NODES,
            depth=hops,
            nodes=kept,
            edges=[
                {"from": source, "to": target}
                for source, target in pairs
                if source in kept and target in kept
            ],
            purl_mismatch=self.recording.purl_mismatch or None,
        )

    # ---- §3.6 -----------------------------------------------------------

    def resolve(self, package: str, symbol: str) -> Envelope:
        """§3.6 `resolve`: existence settled from the installed source.

        Parses; never imports. The asymmetry is the contract's: a located
        definition is `static-source` and is strong evidence, while
        finding none is `not-in-source` and refutes nothing, because a
        surface assembled at runtime is invisible to a parse.

        Args:
            package: Top-level import name.
            symbol: A dotted qualified name.

        Returns:
            The resolve envelope.
        """
        found = self._static_definitions().get(symbol)
        if found is None:
            return ResolveEnvelope(
                package=package,
                purl=self.recording.purl,
                symbol=symbol,
                resolution=Resolution(
                    found=False, evidence=ResolutionEvidence.NOT_IN_SOURCE
                ),
            )
        kind, file, line = found
        return ResolveEnvelope(
            package=package,
            purl=self.recording.purl,
            symbol=symbol,
            resolution=Resolution(
                found=True,
                evidence=ResolutionEvidence.STATIC_SOURCE,
                kind=kind,
                file=file,
                line=line,
            ),
        )

    # ---- internals ------------------------------------------------------

    def _body(self, filename: str) -> Any:
        """The publisher's bytes for one served document.

        Args:
            filename: The file within the variant's metadata directory.

        Returns:
            The parsed JSON body, or the raw text for a non-JSON
            document. Taken from the vendored fixture pack: this is the
            *package's* data, which a third-party surface would read from
            the same place, so it is not part of what §6 firewalls.
        """
        pack = self.recording.metadata_variant or self.recording.variant
        path = METADATA_ROOT / pack / filename
        text = path.read_text(encoding="utf-8")
        return json.loads(text) if filename.endswith(JSON_SUFFIX) else text

    def _static_definitions(self) -> dict[str, tuple[str, str, int]]:
        """Every qualified name the fixture source defines.

        Written from §3.6's rule rather than reused from our provider —
        sharing that scan would put the thing under test on both sides of
        the comparison.

        Returns:
            Qualified name → (kind, package-relative file, line).
        """
        if self._definitions is not None:
            return self._definitions

        definitions: dict[str, tuple[str, str, int]] = {}
        root = SOURCE_ROOT / self.recording.source_tree
        for module in sorted(root.rglob("*.py")):
            tree = ast.parse(module.read_text(encoding="utf-8"))
            relative = str(module.relative_to(root))
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    definitions.setdefault(node.name, ("class", relative, node.lineno))
                    for member in node.body:
                        if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                            definitions.setdefault(
                                f"{node.name}.{member.name}",
                                ("method", relative, member.lineno),
                            )
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    definitions.setdefault(
                        node.name, ("function", relative, node.lineno)
                    )
        self._definitions = definitions
        return definitions
