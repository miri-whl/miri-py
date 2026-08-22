"""Metadata lookup over the installed environment (Discovery Contract §3/§5).

Locates `agent-metadata/` directories for installed packages WITHOUT
importing them: `importlib.util.find_spec` resolves a package's location
from path finders alone, so a hostile or broken package never executes
during discovery (§5). Every public operation returns a typed §4
envelope model; raw dicts exist only at the true boundaries (publisher
JSON, importlib metadata).
"""

from __future__ import annotations

import importlib.util
import json
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Final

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
)

AGENT_METADATA_DIR: Final[str] = "agent-metadata"

DOC_LIFECYCLE: Final[str] = "lifecycle.json"
DOC_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
DOC_SDK_MANIFEST: Final[str] = "sdk-manifest.json"
DOC_README: Final[str] = "agent-metadata/README.md"
DOC_AGENT_EXAMPLES: Final[str] = "AGENT_EXAMPLES.json"

# The served-document whitelist (§3.2). prompt-templates.md is NEVER
# servable (highest-risk injection surface, §9); anything not listed here
# returns DOCUMENT_NOT_SERVABLE — never a filesystem error.
SERVABLE_DOCUMENTS: Final[frozenset] = frozenset(
    {
        DOC_LIFECYCLE,
        DOC_MIGRATION_GUIDE,
        DOC_SDK_MANIFEST,
        "usage-patterns.json",
        "api-graph.json",
        DOC_README,
        DOC_AGENT_EXAMPLES,
    }
)

VERSION_UNKNOWN: Final[str] = "unknown"
JSON_SUFFIX: Final[str] = ".json"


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
            if (directory / "README.md").is_file():
                documents.add(DOC_README)
        if self._dist_info_text(resolved, DOC_AGENT_EXAMPLES) is not None:
            documents.add(DOC_AGENT_EXAMPLES)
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

    def list_packages(self, query: str | None = None) -> Envelope:
        """§3.1 `list`: installed packages that ship agent metadata.

        Args:
            query: Optional case-insensitive substring filter on the
                package name.

        Returns:
            The list envelope with one identified row per (import,
            distribution) pair, capped and truncation-flagged.
        """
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

        text = self._document_text(resolved, name)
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
        else:
            payload = text

        return DocumentEnvelope(
            package=resolved.package,
            purl=resolved.purl,
            name=name,
            document=payload,
        )

    def _document_text(self, resolved: ResolvedPackage, name: str) -> str | None:
        """Raw bytes of one whitelisted document, from its real home.

        Args:
            resolved: The resolved package identity.
            name: A whitelisted document name.

        Returns:
            The text, or None when the package ships no such document.
        """
        if name == DOC_AGENT_EXAMPLES:
            return self._dist_info_text(resolved, DOC_AGENT_EXAMPLES)
        if resolved.metadata_dir is None:
            return None
        relative = "README.md" if name == DOC_README else name
        path = resolved.metadata_dir / relative
        if not path.is_file():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None

    def lifecycle(self, package: str) -> Envelope:
        """§3.3 `lifecycle`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Exactly what `document(package, "lifecycle.json")` returns.
        """
        return self.document(package, DOC_LIFECYCLE)

    def migration_guide(self, package: str) -> Envelope:
        """§3.4 `migration-guide`: named shorthand for `document`.

        Args:
            package: Top-level import name.

        Returns:
            Exactly what `document(package, "migration-guide.json")` returns.
        """
        return self.document(package, DOC_MIGRATION_GUIDE)

    def api_index(self, package: str, query: str | None = None) -> Envelope:
        """§3.5 `api-index`: a capped routing view of the SDK manifest.

        api-index confirms presence; it can never prove absence — a
        symbol may be missing because it was capped or query-filtered.
        Existence is settled by introspecting the installed package.

        Args:
            package: Top-level import name.
            query: Case-insensitive substring filter over names/purposes.

        Returns:
            An api-index envelope (entries carry type and purpose;
            signature and file only where the producer supplies them),
            an absent envelope when the package ships no manifest
            api_index, or an error envelope.
        """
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
        )
