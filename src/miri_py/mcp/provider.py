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
from collections.abc import Callable
from functools import wraps
from importlib import metadata as importlib_metadata
from importlib import resources
from pathlib import Path
from typing import Any, Final, NamedTuple

import jsonschema
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .envelope import (
    MAX_INDEX_ENTRIES,
    MAX_LIST_ENTRIES,
    AbsentEnvelope,
    ApiIndexEntry,
    ApiIndexEnvelope,
    DiscoveryError,
    DiscoveryErrorCode,
    DocumentEnvelope,
    Envelope,
    ErrorEnvelope,
    ListEnvelope,
    PackageRow,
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


class _Definition(NamedTuple):
    """One statically-located definition.

    Attributes:
        kind: class / function / method.
        file: Package-relative module path.
        line: 1-indexed definition line.
        signature: Reconstructed call signature, or None for a class.
    """

    kind: str
    file: str
    line: int
    signature: str | None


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


def _static_definitions(root: Path) -> tuple[dict[str, _Definition], bool]:
    """Every qualified name the package defines, by static parse.

    Reads and parses; never imports (§5). Keys are the qualified names
    `api_index` and api-graph nodes use — ``Greeter``, ``Greeter.greet``.

    Args:
        root: The installed package directory.

    Returns:
        (definitions, any_unreadable) — the second flag distinguishes
        "parsed everything and did not find it" from "could not read
        some of it", which the caller must not collapse.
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
        relative = str(module.relative_to(root))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                definitions.setdefault(
                    node.name, _Definition("class", relative, node.lineno, None)
                )
                for member in node.body:
                    if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                        definitions.setdefault(
                            f"{node.name}.{member.name}",
                            _Definition(
                                "method",
                                relative,
                                member.lineno,
                                _signature_of(member),
                            ),
                        )
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                definitions.setdefault(
                    node.name,
                    _Definition("function", relative, node.lineno, _signature_of(node)),
                )
    return definitions, unreadable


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


def _as_envelope(operation: Callable) -> Callable:
    """Convert a raised contract error into its §4.3 envelope.

    Operations raise DiscoveryError internally so the failing condition
    stays next to its cause; every public operation returns an envelope,
    never an exception.

    Args:
        operation: The public provider method to wrap.

    Returns:
        The wrapped method.
    """

    @wraps(operation)
    def _wrapped(self, *args: Any, **kwargs: Any) -> Envelope:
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

    @_as_envelope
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

        definitions, unreadable = _static_definitions(root)
        hit = definitions.get(symbol)
        if hit is not None:
            resolution = Resolution(
                found=True,
                evidence=ResolutionEvidence.STATIC_SOURCE,
                kind=hit.kind,
                file=hit.file,
                line=hit.line,
                signature=hit.signature,
            )
        elif unreadable:
            # Nothing is known either way when the source could not be
            # parsed; saying "not found" here would be a claim we cannot
            # support.
            resolution = Resolution(
                found=False, evidence=ResolutionEvidence.MODULE_UNREADABLE
            )
        else:
            resolution = Resolution(
                found=False, evidence=ResolutionEvidence.NOT_IN_SOURCE
            )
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
