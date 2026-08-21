"""Metadata lookup over the installed environment.

Locates `agent-metadata/` directories for installed packages WITHOUT
importing them: `importlib.util.find_spec` resolves a package's location
from path finders alone, so a hostile or broken package never executes
during discovery. Documents are parsed at this boundary and returned as
dicts for the wire.
"""

from __future__ import annotations

import importlib.util
import json
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field

AGENT_METADATA_DIR: Final[str] = "agent-metadata"

FILE_LIFECYCLE: Final[str] = "lifecycle.json"
FILE_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
FILE_SDK_MANIFEST: Final[str] = "sdk-manifest.json"

# api_index answers are routing hints, not documentation dumps; cap them so
# a large surface cannot crowd out the agent's task context (the panel's
# token-bloat failure mode).
MAX_INDEX_ENTRIES: Final[int] = 25


class PackageMetadata(BaseModel):
    """One installed package's discovered MIRI metadata."""

    model_config = ConfigDict(frozen=True)

    package: str = Field(default="")
    distribution: str = Field(default="")
    version: str = Field(default="")
    documents: list[str] = Field(default_factory=list)


class MetadataProvider:
    """Read-only view of MIRI metadata across the installed environment."""

    def _metadata_dir(self, package: str) -> Path | None:
        """The package's agent-metadata directory, when it ships one.

        Args:
            package: Top-level import name.

        Returns:
            The directory path, or None (also for namespace packages and
            packages that cannot be located).
        """
        try:
            spec = importlib.util.find_spec(package)
        except (ImportError, ValueError):
            return None
        if spec is None or spec.origin is None:
            return None
        candidate = Path(spec.origin).parent / AGENT_METADATA_DIR
        return candidate if candidate.is_dir() else None

    def _installed_candidates(self) -> dict[str, str]:
        """Import-name → distribution-name candidates to probe.

        `packages_distributions()` covers normal installs; editable
        installs are invisible to it, so every distribution's normalized
        name (`miri-py` → `miri_py`) is added as a fallback candidate —
        probing is cheap and import-free.

        Returns:
            Candidate mapping of top-level import name to distribution.
        """
        candidates: dict[str, str] = {}
        for (
            package,
            distributions,
        ) in importlib_metadata.packages_distributions().items():
            if not package.startswith("_") and distributions:
                candidates.setdefault(package, distributions[0])
        for distribution in importlib_metadata.distributions():
            name = distribution.metadata.get("Name")
            if not name:
                continue
            guessed = name.replace("-", "_")
            candidates.setdefault(guessed, name)
        return candidates

    def list_packages(self) -> list[PackageMetadata]:
        """Installed packages that ship MIRI agent metadata.

        Returns:
            One entry per import name whose package directory carries an
            agent-metadata/ directory, with the documents present.
        """
        results: list[PackageMetadata] = []
        for package, distribution in sorted(self._installed_candidates().items()):
            directory = self._metadata_dir(package)
            if directory is None:
                continue
            try:
                version = importlib_metadata.version(distribution)
            except importlib_metadata.PackageNotFoundError:
                version = "unknown"
            results.append(
                PackageMetadata(
                    package=package,
                    distribution=distribution,
                    version=version,
                    documents=sorted(entry.name for entry in directory.glob("*.json")),
                )
            )
        return results

    def _load_document(self, package: str, basename: str) -> dict[str, Any] | None:
        """Load one metadata document for a package.

        Args:
            package: Top-level import name.
            basename: Document file name inside agent-metadata/.

        Returns:
            The parsed document, or None when absent or unparsable.
        """
        directory = self._metadata_dir(package)
        if directory is None:
            return None
        path = directory / basename
        if not path.is_file():
            return None
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return document if isinstance(document, dict) else None

    def lifecycle(self, package: str) -> dict[str, Any] | None:
        """The package's lifecycle document (support, advisories, updates).

        Args:
            package: Top-level import name.

        Returns:
            lifecycle.json as a dict, or None.
        """
        return self._load_document(package, FILE_LIFECYCLE)

    def migration_guide(self, package: str) -> dict[str, Any] | None:
        """The package's migration guide (breaking changes, deprecations).

        Args:
            package: Top-level import name.

        Returns:
            migration-guide.json as a dict, or None.
        """
        return self._load_document(package, FILE_MIGRATION_GUIDE)

    def api_index(
        self, package: str, query: str | None = None
    ) -> dict[str, Any] | None:
        """Routing hints from the package's SDK manifest api_index.

        Results are name→{type, purpose, file} hints capped at
        MAX_INDEX_ENTRIES — pointers into the real source, never a
        substitute for reading it.

        Args:
            package: Top-level import name.
            query: Case-insensitive substring filter over names/purposes.

        Returns:
            {"entries": {...}, "truncated": bool}, or None when the
            package ships no manifest.
        """
        manifest = self._load_document(package, FILE_SDK_MANIFEST)
        if manifest is None:
            return None
        index = manifest.get("api_index")
        if not isinstance(index, dict):
            return None
        needle = (query or "").lower()
        matches: dict[str, Any] = {}
        for name, entry in sorted(index.items()):
            if not isinstance(entry, dict):
                continue
            purpose = str(entry.get("purpose", ""))
            if needle and needle not in name.lower() and needle not in purpose.lower():
                continue
            matches[name] = {
                "type": entry.get("type", ""),
                "purpose": purpose,
                "file": entry.get("file", ""),
            }
        truncated = len(matches) > MAX_INDEX_ENTRIES
        if truncated:
            matches = dict(list(matches.items())[:MAX_INDEX_ENTRIES])
        return {"entries": matches, "truncated": truncated}
