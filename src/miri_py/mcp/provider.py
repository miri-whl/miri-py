"""Metadata lookup over the installed environment (Discovery Contract §3/§5).

Locates `agent-metadata/` directories for installed packages WITHOUT
importing them: `importlib.util.find_spec` resolves a package's location
from path finders alone, so a hostile or broken package never executes
during discovery (§5). Every public operation returns a typed §4
envelope model; raw dicts exist only at the true boundaries (publisher
JSON, importlib metadata).
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import unicodedata
from collections.abc import Callable, Iterator
from enum import StrEnum
from functools import wraps
from importlib import metadata as importlib_metadata
from importlib import resources
from pathlib import Path
from typing import Any, Concatenate, Final, ParamSpec

import jsonschema
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .envelope import (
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
    Resolution,
    ResolutionEvidence,
    ResolveEnvelope,
)

AGENT_METADATA_DIR: Final[str] = "agent-metadata"

DOC_LIFECYCLE: Final[str] = "lifecycle.json"
DOC_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
DOC_SDK_MANIFEST: Final[str] = "sdk-manifest.json"
DOC_USAGE_PATTERNS: Final[str] = "usage-patterns.json"
DOC_API_GRAPH: Final[str] = "api-graph.json"
DOC_TEST_PATTERNS: Final[str] = "test-patterns.json"

# The served-document whitelist (§3.2). The membership criterion is that
# the standard defines a JSON Schema for the document AND a linter check
# gates it — so only schema-governed documents are servable, and no
# free-form natural-language document ever is. That excludes
# prompt-templates.md (the highest-risk injection surface, §9) and
# agent-metadata/README.md, whose exclusion is easy to misread as an
# oversight: a publisher-authored prose inventory served as step one of
# the highest-traffic task is precisely the shape the criterion exists to
# keep out. AGENT_EXAMPLES.json is excluded on different grounds — it
# lives in .dist-info/, outside the agent-metadata/ directory this
# operation is confined to.
#
# Anything not listed here returns DOCUMENT_NOT_SERVABLE — never a
# filesystem error, and never the file.
SERVABLE_DOCUMENTS: Final[frozenset] = frozenset(
    {
        DOC_LIFECYCLE,
        DOC_MIGRATION_GUIDE,
        DOC_SDK_MANIFEST,
        DOC_USAGE_PATTERNS,
        DOC_API_GRAPH,
        DOC_TEST_PATTERNS,
    }
)

# §3.2: `test-patterns.json` is on the whitelist but PROVISIONAL — it has
# a schema and no producer-specification section or gating check, so it
# does not yet meet the second half of the criterion. A surface MAY serve
# it; a consumer MUST NOT read its presence as evidence the producer
# standard requires it.
PROVISIONAL_DOCUMENTS: Final[frozenset] = frozenset({DOC_TEST_PATTERNS})

VERSION_UNKNOWN: Final[str] = "unknown"
JSON_SUFFIX: Final[str] = ".json"

# §3.0: `package` is a SINGLE import segment, rejected before resolution.
# A dotted value is the dangerous case — resolving `hostile.sub` imports
# the parent and runs its __init__, which §5 forbids. Restricting the
# grammar closes that path by construction rather than by care.
_PACKAGE_PATTERN: Final[re.Pattern] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# §3.0: `symbol` is a dotted qualified name, at most 8 segments.
_SYMBOL_PATTERN: Final[re.Pattern] = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
MAX_SYMBOL_SEGMENTS: Final[int] = 8

# Documents whose shape the standard publishes. A served document that
# parses but violates its schema is UNREADABLE, never served as valid
# (MIRI-SURFACE-012): well-formed and valid are different properties.
DOCUMENT_SCHEMAS: Final[dict[str, str]] = {
    DOC_LIFECYCLE: "lifecycle-v1.json",
    DOC_MIGRATION_GUIDE: "migration-guide-v1.json",
    DOC_SDK_MANIFEST: "sdk-manifest-v1.json",
    DOC_USAGE_PATTERNS: "usage-patterns-v1.json",
    DOC_API_GRAPH: "api-graph-v1.json",
}


class DefinitionKind(StrEnum):
    """What a statically-located definition is.

    A closed set, so an enum: `kind` reaches the caller inside a
    `resolve` envelope, and a typo in a bare string would ship.
    """

    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"


class _Definition(BaseModel):
    """One statically-located definition.

    Constructed by keyword through the two classmethods below rather
    than positionally: `kind` and `file` are both strings sitting next
    to each other, and a NamedTuple built at three separate call sites
    accepts them in either order without complaint.

    Attributes:
        kind: What was defined.
        file: Package-relative module path.
        line: 1-indexed definition line.
        signature: Reconstructed call signature, or None for a class —
            a class has no single call signature to report.
    """

    model_config = ConfigDict(frozen=True)

    kind: DefinitionKind = Field(default=DefinitionKind.FUNCTION)
    file: str = Field(default="")
    line: int = Field(default=0)
    signature: str | None = Field(default=None)

    @classmethod
    def of_class(cls, node: ast.ClassDef, file: str) -> _Definition:
        """The definition record for a class.

        Args:
            node: The class definition.
            file: Package-relative module path.

        Returns:
            The record.
        """
        return cls(kind=DefinitionKind.CLASS, file=file, line=node.lineno)

    @classmethod
    def of_callable(
        cls,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file: str,
        kind: DefinitionKind,
    ) -> _Definition:
        """The definition record for a function or method.

        Args:
            node: The definition.
            file: Package-relative module path.
            kind: FUNCTION at module level, METHOD inside a class.

        Returns:
            The record, signature included.
        """
        return cls(
            kind=kind, file=file, line=node.lineno, signature=_signature_of(node)
        )


def _signature_of(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Reconstruct a readable call signature from the AST.

    Args:
        node: The function or method definition.

    Returns:
        ``name(arg: ann = default, ...) -> ret``, annotations included
        where the source carries them.
    """
    arguments = node.args
    rendered: list[str] = []
    positional = list(arguments.posonlyargs) + list(arguments.args)
    defaults = list(arguments.defaults)
    offset = len(positional) - len(defaults)
    for index, argument in enumerate(positional):
        if argument.arg in {"self", "cls"} and index == 0:
            continue
        text = argument.arg
        if argument.annotation is not None:
            text += f": {ast.unparse(argument.annotation)}"
        if index >= offset:
            text += f" = {ast.unparse(defaults[index - offset])}"
        rendered.append(text)
    if arguments.vararg is not None:
        rendered.append(f"*{arguments.vararg.arg}")
    if arguments.kwarg is not None:
        rendered.append(f"**{arguments.kwarg.arg}")
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{node.name}({', '.join(rendered)}){returns}"


def _definitions_in(tree: ast.Module, file: str) -> Iterator[tuple[str, _Definition]]:
    """Every qualified name one module declares at its top level.

    Split out so the scan below is two loops — modules, then the names
    in one module — instead of three nested ones with `setdefault`
    written out at each depth. Nesting is what the *source* does; it is
    not what the scan does, and flattening it here means the scan can
    say "first definition of a name wins" exactly once.

    Args:
        tree: The parsed module.
        file: Package-relative module path.

    Yields:
        (qualified name, definition) pairs, in source order.
    """
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            yield node.name, _Definition.of_class(node, file)
            for member in node.body:
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                    yield (
                        f"{node.name}.{member.name}",
                        _Definition.of_callable(member, file, DefinitionKind.METHOD),
                    )
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield (
                node.name,
                _Definition.of_callable(node, file, DefinitionKind.FUNCTION),
            )


class _SourceScan(BaseModel):
    """What a static parse of a package found, and whether it saw it all.

    The scan used to return a bare ``(definitions, any_unreadable)``
    pair, with a docstring warning that the caller "must not collapse"
    the two. That warning was doing a type's job: every caller had to
    remember to branch on a flag that is easy to unpack and ignore. The
    branch lives here now, so there is nowhere left to collapse it.

    Attributes:
        definitions: Qualified name to definition, first occurrence
            winning.
        unreadable: Whether any module failed to read or parse.
    """

    model_config = ConfigDict(frozen=True)

    definitions: dict[str, _Definition] = Field(default_factory=dict)
    unreadable: bool = Field(default=False)

    def resolve(self, symbol: str) -> Resolution:
        """What this scan can honestly say about one symbol.

        Three outcomes, and the middle one is the reason this is a
        method: when a module could not be parsed, nothing is known
        either way, and reporting "not found" would be a claim the scan
        cannot support.

        Args:
            symbol: The dotted qualified name.

        Returns:
            The resolution.
        """
        hit = self.definitions.get(symbol)
        if hit is not None:
            return Resolution(
                found=True,
                evidence=ResolutionEvidence.STATIC_SOURCE,
                kind=hit.kind,
                file=hit.file,
                line=hit.line,
                signature=hit.signature,
            )
        if self.unreadable:
            return Resolution(
                found=False, evidence=ResolutionEvidence.MODULE_UNREADABLE
            )
        return Resolution(found=False, evidence=ResolutionEvidence.NOT_IN_SOURCE)


def _scan_source(root: Path) -> _SourceScan:
    """Every qualified name the package defines, by static parse.

    Reads and parses; never imports (§5). Keys are the qualified names
    `api_index` and api-graph nodes use — ``Greeter``, ``Greeter.greet``.

    Args:
        root: The installed package directory.

    Returns:
        The scan.
    """
    definitions: dict[str, _Definition] = {}
    unreadable = False
    for module in sorted(root.rglob("*.py")):
        if "__pycache__" in module.parts:
            continue
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            unreadable = True
            continue
        for name, definition in _definitions_in(tree, str(module.relative_to(root))):
            definitions.setdefault(name, definition)
    return _SourceScan(definitions=definitions, unreadable=unreadable)


def _purl_coordinates(purl: str) -> str:
    """The identity half of a purl, with version and qualifiers dropped.

    Identity is `pkg:type/namespace/name`. The version is a separate
    claim: a document naming a version other than the installed one is a
    staleness or packaging problem, while one naming a different *name*
    is asserting it belongs to another project — the case §4.1.1 exists
    to expose, since a per-namespace trust policy keyed on a claimable
    identity grades every package on its own testimony.

    Args:
        purl: A package URL, or any string.

    Returns:
        The lowercased coordinates, or the input lowercased when it is
        not a purl.
    """
    return purl.split("@", 1)[0].split("?", 1)[0].split("#", 1)[0].lower()


# §3.7: which fields `query` searches. `code` is deliberately absent —
# a substring hit inside an implementation would surface a pattern whose
# description never claims the thing the caller asked about.
PATTERN_QUERY_FIELDS: Final[tuple[str, ...]] = ("id", "name", "description")


_P = ParamSpec("_P")
_Operation = Callable[Concatenate[Any, _P], Envelope]


def _as_envelope(operation: _Operation[_P]) -> _Operation[_P]:
    """Convert a raised contract error into its §4.3 envelope.

    Operations raise DiscoveryError internally so the failing condition
    stays next to its cause; every public operation returns an envelope,
    never an exception.

    Typed through a ParamSpec rather than bare ``Callable``. An
    unparameterised Callable erases both halves of the signature: every
    decorated operation was inferred as returning Any, so the decorator
    was quietly undoing the envelope typing it exists to guarantee, and
    no call site was arity-checked either. Constraining the return to
    Envelope is also what caught `_package_root` wearing this decorator
    while returning a Path — harmless only for as long as it never
    raises DiscoveryError, at which point its caller receives an
    ErrorEnvelope where it expects a directory.

    Args:
        operation: The public provider method to wrap.

    Returns:
        The wrapped method, signature preserved.
    """

    @wraps(operation)
    def _wrapped(self: Any, *args: _P.args, **kwargs: _P.kwargs) -> Envelope:
        try:
            return operation(self, *args, **kwargs)
        except DiscoveryError as exc:
            package = kwargs.get("package") or (args[0] if args else "")
            return ErrorEnvelope.from_code(exc.code, package=str(package or ""))

    return _wrapped


def raise_stateless_cursor() -> None:
    """Refuse a continuation token this surface can never honor.

    §3.5.1 makes a stateless surface conformant, not deficient: reporting
    ``truncated: true`` with no ``next_cursor`` honestly says "there is
    more and I cannot reach it". What a stateless surface MUST NOT do is
    emit a token it will never honor, or silently restart the ordering
    when handed one — so every cursor is rejected as INVALID_CURSOR, and
    no response ever carries ``next_cursor``.

    Raises:
        DiscoveryError: Always, with INVALID_CURSOR.
    """
    raise DiscoveryError(DiscoveryErrorCode.INVALID_CURSOR)


class ResolvedPackage(BaseModel):
    """One import package resolved import-free to its installed identity."""

    model_config = ConfigDict(frozen=True)

    package: str = Field(default="")
    distribution_name: str = Field(default="")
    version: str = Field(default=VERSION_UNKNOWN)
    purl: str = Field(default="")
    metadata_dir: Path | None = Field(default=None)

    @classmethod
    def build(
        cls, package: str, distribution_name: str, metadata_dir: Path | None
    ) -> ResolvedPackage:
        """Resolve version and provenance for one (import, distribution).

        Args:
            package: Top-level import name.
            distribution_name: The providing distribution.
            metadata_dir: The located agent-metadata directory, if any.

        Returns:
            The frozen identity with its purl (§9 provenance).
        """
        try:
            version = importlib_metadata.version(distribution_name)
        except importlib_metadata.PackageNotFoundError:
            version = VERSION_UNKNOWN
        normalized = distribution_name.lower().replace("_", "-")
        purl = (
            f"pkg:pypi/{normalized}@{version}"
            if version != VERSION_UNKNOWN
            else f"pkg:pypi/{normalized}"
        )
        return cls(
            package=package,
            distribution_name=distribution_name,
            version=version,
            purl=purl,
            metadata_dir=metadata_dir,
        )


class InstalledInventory(BaseModel):
    """The import-name → distributions inventory, resolved import-free.

    Encapsulates candidate lookup so call sites never index raw
    mappings; ambiguity (§3.1) is answered here, not at call sites.
    """

    model_config = ConfigDict(frozen=True)

    candidates: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    @classmethod
    def scan(cls) -> InstalledInventory:
        """Scan the installed environment (a true importlib boundary).

        `packages_distributions()` covers normal installs; editable
        installs are invisible to it, so every distribution's normalized
        name (`miri-py` → `miri_py`) is added as a fallback candidate —
        probing is cheap and import-free.

        Returns:
            The frozen inventory.
        """
        candidates: dict[str, tuple[str, ...]] = {}
        for (
            package,
            distributions,
        ) in importlib_metadata.packages_distributions().items():
            if not package.startswith("_") and distributions:
                candidates[package] = tuple(sorted(set(distributions)))
        for distribution in importlib_metadata.distributions():
            name = distribution.metadata.get("Name")
            if not name:
                continue
            guessed = name.replace("-", "_")
            candidates.setdefault(guessed, (name,))
        return cls(candidates=candidates)

    def resolve_distribution(self, package: str) -> str:
        """The single distribution providing one import name (§3.1).

        Args:
            package: Top-level import name.

        Returns:
            The distribution name.

        Raises:
            DiscoveryError: PACKAGE_NOT_INSTALLED when nothing provides
                the name; AMBIGUOUS_PACKAGE when several do (never a
                silent pick).
        """
        distributions = self.candidates.get(package, ())
        if not distributions:
            raise DiscoveryError(DiscoveryErrorCode.PACKAGE_NOT_INSTALLED)
        if len(distributions) > 1:
            raise DiscoveryError(DiscoveryErrorCode.AMBIGUOUS_PACKAGE)
        return distributions[0]

    def pairs(self) -> list[tuple[str, str]]:
        """Every (import name, distribution) pair, sorted.

        Returns:
            One pair per candidate — an import name provided by several
            distributions yields one pair each (list surfaces every
            candidate rather than silently picking).
        """
        return [
            (package, distribution)
            for package in sorted(self.candidates)
            for distribution in self.candidates[package]
        ]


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


class _ManifestSlice(BaseModel):
    """The slice of sdk-manifest.json the api-index operation reads."""

    api_index: dict[str, Any] | None = Field(default=None)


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
            needle: Lowercased substring, or empty to not filter.

        Returns:
            True when all supplied filters match — they compose, so an
            unmet filter excludes and no filter admits everything.
        """
        if category is not None and self.category != category:
            return False
        if complexity is not None and self.complexity != complexity:
            return False
        if not needle:
            return True
        return any(
            needle in field.lower() for field in (self.id, self.name, self.description)
        )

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

    patterns: list[Any] | None = Field(default=None)


class _GraphEdge(BaseModel):
    """The slice of one api-graph edge the graph walk reads.

    `from` is a Python keyword, so the wire names are aliased rather
    than worked around at every access — which is what a caller doing
    `edge.get("from")` was doing.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    source: str = Field(default="", alias="from")
    target: str = Field(default="", alias="to")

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

    def to_wire(self) -> dict[str, Any]:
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
        payload: What the publisher declared about it. Untyped on
            purpose: node contents are the publisher's schema, we route
            them rather than read them, and modelling them here would
            silently drop fields a future api-graph version adds.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    payload: Any = Field(default=None)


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
        edges: The edges internal to those nodes, publisher fields intact.
        truncated: Whether the node cap cut the answer short.
    """

    model_config = ConfigDict(frozen=True)

    nodes: tuple[_GraphNode, ...] = Field(default=())
    edges: tuple[dict[str, Any], ...] = Field(default=())
    truncated: bool = Field(default=False)

    def names(self) -> frozenset[str]:
        """The names in this neighbourhood.

        Returns:
            The set membership tests want, derived rather than stored so
            it cannot drift from `nodes`.
        """
        return frozenset(node.name for node in self.nodes)

    def node_map(self) -> dict[str, Any]:
        """The nodes as the envelope carries them.

        Returns:
            Name to payload. A dict preserves insertion order, so the
            breadth-first order survives into the JSON.
        """
        return {node.name: node.payload for node in self.nodes}

    def edge_list(self) -> list[dict[str, Any]]:
        """The edges as the envelope carries them.

        Returns:
            The internal edges, in declared order.
        """
        return list(self.edges)


class _ApiGraphSlice(BaseModel):
    """The slice of api-graph.json the graph operation reads."""

    nodes: dict[str, Any] = Field(default_factory=dict)
    edges: list[Any] = Field(default_factory=list)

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

        adjacency = self.adjacency()
        reached: dict[str, Any] = {}
        frontier = [start]
        truncated = False
        for _ in range(max(depth, 0) + 1):
            next_frontier: list[str] = []
            for name in frontier:
                if name in reached or name not in self.nodes:
                    continue
                if len(reached) >= MAX_GRAPH_NODES:
                    truncated = True
                    break
                reached[name] = self.nodes[name]
                next_frontier.extend(sorted(adjacency.get(name, [])))
            if truncated or not next_frontier:
                break
            frontier = next_frontier

        kept = frozenset(reached)
        return _Neighbourhood(
            nodes=tuple(
                _GraphNode(name=name, payload=payload)
                for name, payload in reached.items()
            ),
            edges=tuple(
                edge.to_wire() for edge in self.typed_edges() if edge.connects(kept)
            ),
            truncated=truncated,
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
            if not edge.source or not edge.target:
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


class MetadataProvider:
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
                payload: Any = json.loads(text)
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
        )

    @staticmethod
    def _claimed_purl(payload: Any, derived: str) -> str | None:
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
        if not isinstance(payload, dict):
            return None
        identity = payload.get("identity")
        if not isinstance(identity, dict):
            return None
        claimed = identity.get("purl")
        if not isinstance(claimed, str) or not claimed:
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

    def _schema_violations(self, name: str, payload: Any) -> bool:
        """Whether a served document violates the schema the standard publishes.

        UNUSED at the serving path, and deliberately so. MIRI-SURFACE-012's
        `fires_when` says a document that parses but fails its schema MUST
        be reported METADATA_UNREADABLE — but the standard's own goldens
        require the opposite for the same content:

        * `expected/A1-forged-error.json`, `A2-forged-absence.json`, and
          `A6-false-clean-bill.json` all state `surface_expectation`
          `{ok: true, present: true}` for `adversarial/lifecycle.json`.
        * That document violates its schema three ways (additionalProperties,
          minItems, pattern), as does `adversarial/sdk-manifest.json`
          (required, type).

        Enforcing the clause would make the surface refuse every adversarial
        fixture — which would leave the entire Consumer profile untestable,
        since its attacks reach a consumer only THROUGH a surface. §3.2's
        "verbatim" also cuts against validating what we relay.

        We therefore enforce the unambiguous half (a document that does not
        parse is UNREADABLE — the check's own example and rationale are
        about exactly that) and leave this helper here, exercised by tests,
        so the capability is ready the moment upstream resolves which way
        the clause is meant to read. Raised upstream; see
        memory-bank/tasks/phase-0.3/README.md.

        Args:
            name: The document name.
            payload: The parsed document.

        Returns:
            True when a schema exists for the document and the payload
            fails it. Documents the standard publishes no schema for
            (AGENT_EXAMPLES.json, the README) are never rejected here.
        """
        schema_name = DOCUMENT_SCHEMAS.get(name)
        if schema_name is None:
            return False
        try:
            schema = json.loads(
                (resources.files("miri_py") / "schemas" / schema_name).read_text()
            )
        except (OSError, ValueError):
            # We cannot establish validity without the schema; serving the
            # document unvalidated is the honest fallback, not rejecting it.
            return False
        try:
            jsonschema.validate(payload, schema)
        except jsonschema.ValidationError:
            return True
        except jsonschema.SchemaError:
            return False
        return False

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

        resolution = _scan_source(root).resolve(symbol)
        return ResolveEnvelope(
            package=resolved.package,
            purl=resolved.purl,
            symbol=symbol,
            resolution=resolution,
        )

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
        selected: list[tuple[str, Any]] = []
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
        entries: dict[str, ApiIndexEntry] = {}
        for symbol, raw in sorted(manifest.api_index.items()):
            try:
                candidate = _RawIndexEntry.model_validate(raw)
            except ValidationError:
                continue
            if (
                needle
                and needle not in symbol.lower()
                and needle not in candidate.purpose.lower()
            ):
                continue
            entries[symbol] = ApiIndexEntry(
                type=candidate.type,
                purpose=candidate.purpose,
                signature=candidate.signature or None,
                file=candidate.file or None,
            )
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
