"""Wheel context: the facts check implementations consume.

One lazily-populated view over a wheel archive so every check reads the same
parsed state instead of re-opening the zip. Checks depend on this context and
the vendored definitions only — never on each other.

`WheelContext` is built in layers, one module each, so no file carries the
whole reader: `context_archive` (members, dist-info, RECORD),
`context_metadata` (the METADATA headers) and `context_packages` (the import
packages and what installs inside them). This module adds the
agent-metadata documents, the binary components and SBOMs, and the public
surface, and is still the one import path for the context: the names the
layers moved out (`DIST_INFO_SUFFIX`, `MIN_NESTED_PATH_SEGMENTS`) are
re-exported here, so no dotted path changed.
"""

from __future__ import annotations

import json
import re
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Final, NoReturn, cast

from pydantic import JsonValue

from miri_framework.engine.runner import LinterCapabilities
from miri_framework.json_types import JsonObject

from ....constants.mappings import FilesByName
from ....constants.metadata import AGENT_METADATA_DIR
from ....constants.metadata import DIST_INFO_SUFFIX as DIST_INFO_SUFFIX
from ....core.wheel_filename import WheelFilename
from .constants import (
    BINARY_COMPONENT_SUFFIXES,
    FILE_API_GRAPH,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    HEADER_AUTHOR,
    HEADER_LICENSE,
    HEADER_LICENSE_EXPRESSION,
    HEADER_REQUIRES_PYTHON,
    HEADER_SUMMARY,
    SBOMS_DIR_NAME,
    SCHEMA_API_GRAPH,
    SCHEMA_LIFECYCLE,
    SCHEMA_MIGRATION_GUIDE,
    SCHEMA_SDK_MANIFEST,
    SCHEMA_USAGE_PATTERNS,
)
from .context_packages import MIN_NESTED_PATH_SEGMENTS as MIN_NESTED_PATH_SEGMENTS
from .context_packages import ImportPackages
from .lint_report import ReportArtifact
from .shipped import ShippedDocuments
from .surface import PublicSurface
from .surface import of_archive as read_public_surface

# The agent-metadata documents with vendored schemas.
METADATA_SCHEMAS: Final[dict[str, str]] = {
    FILE_SDK_MANIFEST: SCHEMA_SDK_MANIFEST,
    FILE_USAGE_PATTERNS: SCHEMA_USAGE_PATTERNS,
    FILE_MIGRATION_GUIDE: SCHEMA_MIGRATION_GUIDE,
    FILE_API_GRAPH: SCHEMA_API_GRAPH,
    FILE_LIFECYCLE: SCHEMA_LIFECYCLE,
}


# The version an artifact block reports when neither METADATA nor the
# filename declares one.
VERSION_UNDECLARED: Final[str] = "unknown"


class WheelContext(ImportPackages):
    """Read-only, cached view over one wheel archive."""

    def __init__(
        self,
        wheel_path: Path,
        previous_wheel: WheelContext | None = None,
        network_allowed: bool = False,
        execution_allowed: bool = False,
    ):
        """Bind the context to one wheel file; nothing is read until asked.

        Args:
            wheel_path: The wheel archive to analyze.
            previous_wheel: Context over the prior release's wheel, when the
                run has the previous-release capability.
            network_allowed: Whether this run holds the network capability.
                Checks with a normative offline fallback (MIRI-PY-009) branch
                on it; they must never touch the network when it is False.
            execution_allowed: Whether this run may execute wheel code.
                MIRI-PY-036 branches on it: its reverse-direction clause is
                a pure static comparison the standard says needs no
                capability, so the check is handed the artifact either way
                and decides for itself which half it can answer.
        """
        self.wheel_path = wheel_path
        self.previous_wheel = previous_wheel
        self.network_allowed = network_allowed
        self.execution_allowed = execution_allowed

    @classmethod
    def from_capabilities(
        cls,
        wheel_path: Path,
        capabilities: LinterCapabilities,
        previous_wheel: WheelContext | None = None,
    ) -> WheelContext:
        """The context for a wheel judged with one run's capabilities.

        Args:
            wheel_path: The wheel archive to analyze.
            capabilities: What the run may do; a check reads from the
                context whether it may use the network or execute code.
            previous_wheel: Context over the prior release's wheel, when the
                run has one.

        Returns:
            The context, allowed what the run is allowed.
        """
        return cls(
            wheel_path,
            previous_wheel=previous_wheel,
            network_allowed=capabilities.network,
            execution_allowed=capabilities.execution,
        )

    def document(self, basename: str) -> tuple[JsonObject | None, str | None]:
        """One agent-metadata document — the ArtifactContext protocol.

        The engine and its operators see every artifact through
        `miri_framework.artifact.ArtifactContext`; this is the wheel's
        implementation, delegating to `agent_metadata_json`.

        Args:
            basename: The document's file name under agent-metadata/.

        Returns:
            The (document, error) pair with absent and unreadable kept
            distinct.
        """
        document, error = self.agent_metadata_json(basename)
        # The protocol promises an object, and a wheel may ship any JSON
        # value. It is handed on as written: the schema operator has to
        # see a list to report that it isn't an object.
        return cast("JsonObject | None", document), error

    def report_artifact(self) -> ReportArtifact:
        """What the wheel says it is, as the report's artifact block.

        Identity comes from METADATA, falling back to the filename only
        when the wheel does not declare its own. A name that is not a
        PEP 427 wheel name yields no fallback rather than a guess:
        reading component one as a version is how an interpreter tag
        became a version elsewhere. The file's own name and the SHA-256
        of its bytes say which file was judged. The rest of the block is
        METADATA quoted back. This replaces five `declared_*` properties
        that existed only for `miri score` to copy out one at a time.

        Returns:
            The artifact block.
        """
        filename = WheelFilename.of(self.wheel_path)
        fallback_name = filename.distribution if filename else self.wheel_path.stem
        fallback_version = filename.version if filename else VERSION_UNDECLARED
        return ReportArtifact(
            name=self.declared_name or fallback_name,
            import_name=self.package_import_name,
            version=self.declared_version or fallback_version,
            # The bytes and the name they were scored under, as
            # lint-report-v1 names them: two reports carrying one digest
            # judged one file, whatever their versions say.
            sha256=self.sha256,
            filename=self.wheel_path.name,
            summary=self._header(HEADER_SUMMARY),
            author=self._header(HEADER_AUTHOR),
            # Core metadata 2.4 spells this `License-Expression`; earlier
            # versions spell it `License`, and a wheel may carry either.
            license=(
                self._header(HEADER_LICENSE_EXPRESSION) or self._header(HEADER_LICENSE)
            ),
            requires_python=self._header(HEADER_REQUIRES_PYTHON),
            homepage=self._homepage(),
        )

    @cached_property
    def archive_agent_metadata_files(self) -> FilesByName:
        """agent-metadata/ member paths ANYWHERE in the archive.

        The broad view, for diagnosis only: it answers "did the producer
        write this document at all", which is what separates *absent*
        from *orphaned* and so decides which remedy a report prescribes.
        Conformance reads `agent_metadata_files` instead.

        Returns:
            Member paths keyed by basename (first found).
        """
        files: dict[str, str] = {}
        for name in self.names:
            parts = name.split("/")
            if (
                len(parts) >= MIN_NESTED_PATH_SEGMENTS
                and AGENT_METADATA_DIR in parts[:-1]
                and parts[-1]
            ):
                files.setdefault(parts[-1], name)
        return files

    @cached_property
    def agent_metadata_files(self) -> FilesByName:
        """The agent-metadata documents a consumer can actually open.

        `MIRI-PY-006` says it plainly — "No `agent-metadata/` directory
        exists under any import package" — and this used to walk every
        archive member, so a wheel routing `agent-metadata/` through the
        PEP 427 `.data` scheme satisfied it and the twenty points behind
        it. Those documents install to `<venv>/agent-metadata/`, detached,
        where `importlib.resources` cannot reach them: the consumer the
        whole directory exists for sees nothing. Same failure as
        `discoverable_example_files`, same fix.

        Returns:
            The subset of `archive_agent_metadata_files` under a shipped
            import package.
        """
        roots = tuple(f"{name}/" for name in self.import_name_candidates)
        if not roots:
            return {}
        return {
            basename: name
            for basename, name in self.archive_agent_metadata_files.items()
            if name.startswith(roots)
        }

    @cached_property
    def has_agent_metadata_dir(self) -> bool:
        """Whether a reachable agent-metadata/ directory exists.

        Returns:
            True when at least one document installs attached to an
            import package.
        """
        return bool(self.agent_metadata_files)

    def agent_metadata_json(self, basename: str) -> tuple[JsonValue, str | None]:
        """Parse one agent-metadata JSON document strictly (RFC 8259).

        NaN/Infinity constants are rejected.

        Args:
            basename: Document basename (e.g. FILE_SDK_MANIFEST).

        Returns:
            A (parsed, error) pair: (document, None) on success,
            (None, message) on parse failure, (None, None) when absent.
        """
        member = self.agent_metadata_files.get(basename)
        if member is None:
            return None, None
        text = self.read_text(member)
        if text is None:
            return None, "file is not valid UTF-8"

        def _reject_constant(value: str) -> NoReturn:
            """Reject NaN/Infinity, which RFC 8259 forbids."""
            raise ValueError(f"non-RFC-8259 constant: {value}")

        try:
            return json.loads(text, parse_constant=_reject_constant), None
        except ValueError as exc:
            return None, str(exc)

    @cached_property
    def shipped(self) -> ShippedDocuments:
        """The agent-metadata documents, each read once into its model."""
        return ShippedDocuments(self)

    @cached_property
    def has_binary_components(self) -> bool:
        """Whether the wheel bundles non-Python compiled components.

        Returns:
            True when any member carries a binary-extension suffix — the
            trigger for the PEP 770 SBOM requirement (MIRI-PY-024).
        """
        return any(name.endswith(BINARY_COMPONENT_SUFFIXES) for name in self.names)

    @cached_property
    def bundled_component_names(self) -> frozenset[str]:
        """The library names the wheel actually carries, lowercased.

        MIRI-PY-024 clause 2 asks whether an SBOM covers the components
        that are *here*, so the check needs the inventory as names, not
        as paths. A shared object is conventionally
        `lib<name>-<version>.so` or `<name>.<abi>.so`, so the stem up to
        the first version-ish separator is the name a component
        identifier would carry.

        Returns:
            Lowercased candidate names for every binary member.
        """
        names: set[str] = set()
        for member in self.names:
            if not member.endswith(BINARY_COMPONENT_SUFFIXES):
                continue
            stem = PurePosixPath(member).name
            for suffix in BINARY_COMPONENT_SUFFIXES:
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
                    break
            # `libgreet-2.1` -> `libgreet`, `_speedups.abi3` -> `_speedups`
            base = re.split(r"[-.]", stem)[0].lower()
            if base:
                names.add(base)
                names.add(base.removeprefix("lib"))
        return frozenset(name for name in names if name)

    @cached_property
    def sbom_files(self) -> list[str]:
        """PEP 770 SBOM member paths under .dist-info/sboms/.

        Returns:
            Member paths of files (not directory entries) in the sboms/
            directory; empty when absent or when there is no dist-info.
        """
        if self.dist_info is None:
            return []
        prefix = f"{self.dist_info}/{SBOMS_DIR_NAME}/"
        return [
            name
            for name in self.names
            if name.startswith(prefix) and not name.endswith("/")
        ]

    @cached_property
    def described_package_root(self) -> str:
        """The import package prefix `sdk-manifest.json` describes.

        The manifest sits inside the package it describes, so the
        document's own location names it. A wheel shipping none, or
        shipping the manifest outside every import package, describes
        nothing this linter can compare against.

        Returns:
            `greetlib/`, or the empty string when no shipped package
            carries a manifest.
        """
        if self.archive is None or self.dist_info is None:
            return ""
        suffix = f"/{AGENT_METADATA_DIR}/{FILE_SDK_MANIFEST}"
        for name in self.names:
            if name.endswith(suffix):
                return f"{name.split('/', 1)[0]}/"
        return ""

    @cached_property
    def public_surface(self) -> PublicSurface:
        """Every public definition the described package's sources carry.

        Decided from the wheel alone: the sources are in the archive, so
        the population needs no import and no execution. `MIRI-PY-036`
        compares it against `api_index` in the reverse direction and
        `MIRI-PY-043` asks whether a bare-name index can reach all of
        it, and both read this one walk rather than each re-deriving
        "what counts as public" (Agent Metadata §5.4).

        Conservative on purpose. A file that will not parse lands in
        `unread`, so a caller reading a clean result as proof has to
        consult `fully_read` first.

        Returns:
            The surface, empty for a wheel whose manifest describes no
            shipped package.
        """
        archive = self.archive
        root = self.described_package_root
        if archive is None or not root:
            return PublicSurface()
        return read_public_surface(archive, self.names, root)

    @cached_property
    def definitions_the_index_cannot_reach(self) -> int:
        """Public definitions the wheel ships that `api_index` cannot name.

        `api_index` keyed by bare symbol name keeps one entry for a name
        defined in two modules. The rest are unreachable through the
        index, and nothing in the document records that they exist.
        0.8.0 opened the key space to dotted names for exactly this, so
        the count is what a bare-name index loses rather than a defect
        the format now forces.

        Derived from `public_surface`, which is also what `MIRI-PY-036`
        reads. It used to walk the archive itself, and a second walk is
        how the same reachability rule came to have four spellings in
        this codebase.

        Returns:
            How many public definitions are shadowed by a same-named
            one elsewhere in the described package.
        """
        return self.public_surface.shadowed_count
