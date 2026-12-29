"""Which packages are installed, and who each one claims to be.

Identity resolution kept apart from the operations that consume it: an
import name is not a distribution name, and the mapping between them is
many-to-one and ambiguous in both directions. `InstalledInventory` scans
that mapping once; `ResolvedPackage` is one settled answer, carrying the
derived purl every envelope is stamped with.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from miri_framework.mcp.envelope import (
    AbsentEnvelope,
    DiscoveryError,
    DiscoveryErrorCode,
    DocumentEnvelope,
    PackageRow,
    Resolution,
    ResolveEnvelope,
)

from .....core.lifecycle import DocumentIdentity
from .....core.naming import normalize_name
from .constants import VERSION_UNKNOWN, _purl_coordinates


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

    def row(self, documents: list[str]) -> PackageRow:
        """This package as one §3.1 `list` row.

        Args:
            documents: The servable documents it ships.

        Returns:
            The identified row.
        """
        return PackageRow(
            package=self.package,
            distribution_name=self.distribution_name,
            version=self.version,
            purl=self.purl,
            documents=documents,
        )

    def ships_no(self, name: str) -> AbsentEnvelope:
        """The §4.2 answer for a document this package does not ship.

        Args:
            name: The document's filename.

        Returns:
            The absence, identified.
        """
        return AbsentEnvelope(
            package=self.package,
            purl=self.purl,
            name=name,
            reason=f"package ships no {name}",
        )

    def serving(self, name: str, payload: JsonValue) -> DocumentEnvelope:
        """One of this package's documents, stamped with its derived purl.

        Args:
            name: The document's filename.
            payload: The parsed document body, or markdown text.

        Returns:
            The document, with any purl it wrongly claims reported.
        """
        return DocumentEnvelope(
            package=self.package,
            purl=self.purl,
            name=name,
            document=payload,
            purl_mismatch=self.rejected_claim(payload),
        )

    def resolving(self, symbol: str, resolution: Resolution) -> ResolveEnvelope:
        """What this package's source says about one symbol.

        Args:
            symbol: The dotted qualified name that was looked up.
            resolution: What the scan found.

        Returns:
            The §3.6 answer, identified.
        """
        return ResolveEnvelope(
            package=self.package,
            purl=self.purl,
            symbol=symbol,
            resolution=resolution,
        )

    def rejected_claim(self, payload: JsonValue) -> str | None:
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

        Returns:
            The conflicting claim, or None when the document made no
            claim or agreed with the derived value.
        """
        claimed = DocumentIdentity.claimed_purl(payload)
        if not claimed:
            return None
        if _purl_coordinates(claimed) == _purl_coordinates(self.purl):
            return None
        return claimed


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

        Held against a fingerprint of the import path. Every operation
        resolves the package first, so one brief scanned ten times, and
        `packages_distributions()` stats every file of every installed
        distribution: 183,600 stat calls and 25 of 28 seconds, which is
        most of the eleven-second answers the field reported. Reading
        the fingerprint costs 30 microseconds against 0.29 seconds to
        redo the scan.

        The entry is keyed on the fingerprint rather than simply kept,
        because the MCP server holds one provider for a whole session
        and a package can be installed under it. Adding or removing a
        distribution writes its `.dist-info` into a path directory,
        which changes that directory's mtime — exactly the granularity
        this inventory depends on.

        Returns:
            The frozen inventory.
        """
        fingerprint = _import_path_fingerprint()
        cached = _INVENTORIES.get(fingerprint)
        if cached is not None:
            return cached
        candidates: dict[str, tuple[str, ...]] = {}
        for (
            package,
            distributions,
        ) in importlib_metadata.packages_distributions().items():
            if not package.startswith("_") and distributions:
                candidates[package] = tuple(sorted(set(distributions)))
        for distribution in importlib_metadata.distributions():
            # `Distribution.name` reads the same header. The
            # `PackageMetadata` protocol does not declare `.get`, so
            # reaching through `.metadata` typed as an error while
            # working by accident on the email.Message behind it.
            name = distribution.name
            if not name:
                continue
            guessed = name.replace("-", "_")
            candidates.setdefault(guessed, (name,))
        inventory = cls(candidates=candidates)
        # One entry. A session sees one environment, and an unbounded
        # cache in a long-lived server is a leak rather than a saving.
        _INVENTORIES.clear()
        _INVENTORIES[fingerprint] = inventory
        return inventory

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

    def import_names(self, distribution: str) -> tuple[str, ...]:
        """The names to import, for someone who gave a distribution's name.

        The fallback candidate `scan` guesses from a distribution's name
        (`python-dateutil` → `python_dateutil`) need not exist, so each
        name is looked up, without importing it.

        Args:
            distribution: The name as given, in any PEP 503 spelling.

        Returns:
            The importable names that distribution provides, sorted.
            Empty when the given name can itself be imported, or when no
            installed distribution has it.
        """
        wanted = normalize_name(distribution)
        names = tuple(
            package
            for package, provider in self.pairs()
            if normalize_name(provider) == wanted and _is_importable(package)
        )
        return () if distribution in names else names


#: The inventory for the import path as last seen, by fingerprint.
_INVENTORIES: dict[tuple[tuple[str, int], ...], InstalledInventory] = {}


def _import_path_fingerprint() -> tuple[tuple[str, int], ...]:
    """A cheap token that changes when the installed set can have.

    Returns:
        Each existing import-path directory with its modification
        time. A path entry that cannot be stat-ed is dropped rather
        than raising: the scan below tolerates it too.
    """
    seen: list[tuple[str, int]] = []
    for entry in sys.path:
        if not entry:
            continue
        try:
            seen.append((entry, os.stat(entry).st_mtime_ns))
        except OSError:
            continue
    return tuple(seen)


def _is_importable(package: str) -> bool:
    """Whether a top-level name can be found, without importing it.

    Args:
        package: The name.

    Returns:
        False for a dotted name too: finding one imports its parent.
    """
    if not package.isidentifier():
        return False
    try:
        return importlib.util.find_spec(package) is not None
    except (ImportError, ValueError):
        return False
