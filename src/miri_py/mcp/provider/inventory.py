"""Which packages are installed, and who each one claims to be.

Identity resolution kept apart from the operations that consume it: an
import name is not a distribution name, and the mapping between them is
many-to-one and ambiguous in both directions. `InstalledInventory` scans
that mapping once; `ResolvedPackage` is one settled answer, carrying the
derived purl every envelope is stamped with.
"""

from __future__ import annotations

import os
import sys
from importlib import metadata as importlib_metadata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from miri_framework.mcp.envelope import DiscoveryError, DiscoveryErrorCode

from .constants import VERSION_UNKNOWN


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
