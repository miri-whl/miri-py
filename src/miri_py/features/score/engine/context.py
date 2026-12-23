"""Wheel context: the facts check implementations consume.

One lazily-populated view over a wheel archive so every check reads the same
parsed state instead of re-opening the zip. Checks depend on this context and
the vendored definitions only — never on each other.
"""

from __future__ import annotations

import datetime
import email
import email.message
import json
import re
import zipfile
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any, Final

from miri_framework.documents import ShippedManifest
from miri_framework.json_types import JsonObject
from miri_framework.naming import same_distribution

from ....constants.mappings import FilesByName
from ....constants.metadata import AGENT_METADATA_DIR, DIST_INFO_SUFFIX
from ....core.wheel_filename import WheelFilename
from .constants import (
    BINARY_COMPONENT_SUFFIXES,
    EXAMPLES_DIR_NAME,
    FILE_API_GRAPH,
    FILE_EXT_PY,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    HEADER_AUTHOR,
    HEADER_HOME_PAGE,
    HEADER_LICENSE,
    HEADER_LICENSE_EXPRESSION,
    HEADER_NAME,
    HEADER_PROJECT_URL,
    HEADER_REQUIRES_PYTHON,
    HEADER_SUMMARY,
    HEADER_VERSION,
    METADATA_UNDECLARED,
    PROJECT_URL_HOME_LABELS,
    SBOMS_DIR_NAME,
    SCHEMA_API_GRAPH,
    SCHEMA_LIFECYCLE,
    SCHEMA_MIGRATION_GUIDE,
    SCHEMA_SDK_MANIFEST,
    SCHEMA_USAGE_PATTERNS,
)
from .lint_report import ReportArtifact
from .surface import PublicSurface
from .surface import of_archive as read_public_surface

# A member path names a file inside a directory only if it has both.
MIN_NESTED_PATH_SEGMENTS: Final[int] = 2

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


class WheelContext:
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

    @cached_property
    def archive(self) -> zipfile.ZipFile | None:
        """The open archive, or None when the file is not a readable zip."""
        try:
            return zipfile.ZipFile(self.wheel_path)
        except (zipfile.BadZipFile, OSError):
            return None

    @cached_property
    def names(self) -> list[str]:
        """All member names, empty when the archive is unreadable."""
        return self.archive.namelist() if self.archive else []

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
        return self.agent_metadata_json(basename)

    def read_text(self, member: str) -> str | None:
        """Read one archive member as UTF-8 text.

        Args:
            member: Archive member path.

        Returns:
            The decoded content, or None when absent or undecodable.
        """
        if self.archive is None or member not in self.names:
            return None
        try:
            return self.archive.read(member).decode("utf-8")
        except (UnicodeDecodeError, KeyError):
            return None

    @cached_property
    def dist_info_dirs(self) -> list[str]:
        """Top-level *.dist-info directory names found in the archive."""
        found = {
            name.split("/", 1)[0]
            for name in self.names
            if name.split("/", 1)[0].endswith(DIST_INFO_SUFFIX)
        }
        return sorted(found)

    @cached_property
    def dist_info(self) -> str | None:
        """The single dist-info directory, or None when absent/ambiguous."""
        return self.dist_info_dirs[0] if len(self.dist_info_dirs) == 1 else None

    @cached_property
    def metadata_headers(self) -> email.message.Message | None:
        """Parsed METADATA headers, or None when missing/unparsable."""
        if self.dist_info is None:
            return None
        text = self.read_text(f"{self.dist_info}/METADATA")
        if text is None:
            return None
        try:
            return email.message_from_string(text)
        except Exception:
            return None

    def report_artifact(self) -> ReportArtifact:
        """What the wheel says it is, as the report's artifact block.

        Identity comes from METADATA, falling back to the filename only
        when the wheel does not declare its own. A name that is not a
        PEP 427 wheel name yields no fallback rather than a guess:
        reading component one as a version is how an interpreter tag
        became a version elsewhere. The rest of the block is METADATA
        quoted back. This replaces five `declared_*` properties that
        existed only for `miri score` to copy out one at a time.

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

    def _homepage(self) -> str:
        """Where the wheel says it lives.

        `Home-page` is the older spelling; a modern wheel declares
        `Project-URL: Label, https://…` instead and may carry several,
        so the first recognised label wins.

        Returns:
            The URL, or "" when METADATA declares none.
        """
        home = self._header(HEADER_HOME_PAGE)
        if home:
            return home

        headers = self.metadata_headers
        if headers is None:
            return ""
        entries: dict[str, str] = {}
        for raw in headers.get_all(HEADER_PROJECT_URL) or []:
            label, separator, url = str(raw).partition(",")
            if separator:
                entries.setdefault(label.strip().lower(), url.strip())
        for label in PROJECT_URL_HOME_LABELS:
            if label in entries:
                return entries[label]
        return next(iter(entries.values()), "")

    def _header(self, name: str) -> str:
        """One METADATA header, as text.

        Args:
            name: The header name.

        Returns:
            Its value with surrounding whitespace removed, or "" when
            the header is absent or the wheel has no METADATA. Core
            metadata writes "UNKNOWN" for an undeclared field, which is
            not a value and is treated as absent.
        """
        headers = self.metadata_headers
        if headers is None:
            return ""
        value = str(headers.get(name) or "").strip()
        return "" if value.upper() == METADATA_UNDECLARED else value

    @cached_property
    def declared_name(self) -> str | None:
        """The Name header from METADATA."""
        headers = self.metadata_headers
        return headers.get(HEADER_NAME) if headers else None

    @cached_property
    def declared_version(self) -> str | None:
        """The Version header from METADATA."""
        headers = self.metadata_headers
        return headers.get(HEADER_VERSION) if headers else None

    @cached_property
    def record_paths(self) -> set[str] | None:
        """Paths listed in RECORD, or None when RECORD is missing/unreadable."""
        if self.dist_info is None:
            return None
        text = self.read_text(f"{self.dist_info}/RECORD")
        if text is None:
            return None
        paths = set()
        for line in text.splitlines():
            if line.strip():
                paths.add(line.split(",", 1)[0])
        return paths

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

    def agent_metadata_json(self, basename: str) -> tuple:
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

        def _reject_constant(value: str) -> Any:
            """Reject NaN/Infinity, which RFC 8259 forbids."""
            raise ValueError(f"non-RFC-8259 constant: {value}")

        try:
            return json.loads(text, parse_constant=_reject_constant), None
        except ValueError as exc:
            return None, str(exc)

    @cached_property
    def manifest(self) -> ShippedManifest | None:
        """The shipped `sdk-manifest.json`; None when absent or not an object."""
        document, _error = self.agent_metadata_json(FILE_SDK_MANIFEST)
        return ShippedManifest.read(document)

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

    @cached_property
    def import_name_candidates(self) -> tuple[str, ...]:
        """Every top-level import name this wheel ships.

        dist-info's `top_level.txt` when present (it also covers
        single-module and namespace layouts), else the top-level
        directories carrying an `__init__.py`.

        Returns:
            The candidates, in file order; empty for a data-only wheel.
        """
        if self.dist_info is not None:
            text = self.read_text(f"{self.dist_info}/top_level.txt")
            if text:
                names = tuple(
                    line.strip() for line in text.splitlines() if line.strip()
                )
                if names:
                    return names
        found: list[str] = []
        for name in self.names:
            parts = name.split("/")
            if len(parts) == MIN_NESTED_PATH_SEGMENTS and parts[-1] == "__init__.py":
                top = parts[0]
                if not top.endswith(DIST_INFO_SUFFIX) and top not in found:
                    found.append(top)
        return tuple(found)

    @cached_property
    def package_import_name(self) -> str:
        """The import name of the MAIN package this wheel ships.

        A wheel may legitimately ship several top-level packages —
        miri-py itself ships `miri_py` and `miri_framework` since the
        Stage B2 split, which is how the single-package assumption here
        got caught: `top_level.txt` sorts alphabetically, the first
        entry became `miri_framework`, and MIRI-PY-014 demanded the
        quickstart import the engine rather than the product. The main
        package is the candidate whose name matches the wheel's own
        declared distribution name (PEP 503-normalized); only when none
        matches does the first candidate stand.

        Returns:
            The import name, or "" when the wheel ships no importable
            package — a namespace-only or data-only wheel.
        """
        candidates = self.import_name_candidates
        if not candidates:
            return ""
        declared = self.declared_name
        if declared is not None:
            for candidate in candidates:
                if same_distribution(candidate, declared):
                    return candidate
        return candidates[0]

    @cached_property
    def example_files(self) -> list[str]:
        """Python example members anywhere in the ARCHIVE, placed or not.

        The docstring used to say "in the package" and the code has never
        meant it: this walks every member, so an example routed through
        the `.data` scheme — which installs to the environment root,
        detached from the package — counts the same as one that installs
        beside the code.

        That breadth is right for the substance lenses, which measure
        teaching value where the files lie so a producer learns both that
        the location orphans their work AND that the work is good. It is
        wrong for a check that gates conformance, and
        `discoverable_example_files` is what those use.

        Returns:
            Member paths of .py files (excluding __init__.py) under any
            examples/ directory in the archive.
        """
        found = []
        for name in self.names:
            parts = name.split("/")
            if (
                EXAMPLES_DIR_NAME in parts[:-1]
                and parts[-1].endswith(FILE_EXT_PY)
                and parts[-1] != "__init__.py"
            ):
                found.append(name)
        return sorted(found)

    @cached_property
    def import_package_roots(self) -> tuple[str, ...]:
        """Prefixes a member must carry to install inside the package.

        Returns:
            One `name/` per shipped import name; empty for a data-only
            wheel, where nothing is reachable.
        """
        return tuple(f"{name}/" for name in self.import_name_candidates)

    def within_import_package(self, member: str) -> bool:
        """Whether a member installs where the package can open it.

        The checklist states this once, under *Reachability*: a path a
        check requires is relative to an installed import package, and
        a member installing outside every import package — including
        anything routed through the PEP 427 `.data` scheme — does not
        satisfy it, whatever the archive or `RECORD` say.

        It is a method rather than a filtered list because the rule
        governs `MIRI-PY-006`, `014`, `015`, `037` and `038`, and every
        one of them was free to re-derive it. Three did, and two got it
        wrong. One predicate is the implementation of "stated once".

        **Known tension, deliberately not resolved here.** The clause
        gives an operational test — `importlib.resources.files(pkg)`
        resolving — and then a blanket gloss excluding anything under
        `.data`. They disagree for two of the five PEP 427 keys:
        `.data/purelib/` and `.data/platlib/` install *into* site-
        packages, so `pkg-1.0.data/purelib/mypkg/x.py` arrives at
        `mypkg/x.py` and the operational test resolves it. The gloss
        still excludes it.

        This implements the gloss, because it is the normative sentence
        and a reference implementation that scored a wheel differently
        from the written clause would break exactly the interop the
        conformance contract exists to provide. The cost is a wheel
        built `Root-Is-Purelib: false` with a pure package relocated to
        `.data/purelib/`: every reachability check fails on a package
        that imports perfectly after install. No wheel in the corpus is
        built that way, so this is latent — but it is a false negative
        waiting on a build backend, not a design choice.

        `standards-contribution/reachability-data-scheme.md` puts it to
        the committee. Do not "fix" this predicate without that answer:
        changing it silently is the divergence, not the fix.

        Args:
            member: An archive member path.

        Returns:
            True when the member sits under a shipped import package.
        """
        roots = self.import_package_roots
        return bool(roots) and member.startswith(roots)

    @cached_property
    def discoverable_example_files(self) -> list[str]:
        """The examples that install ATTACHED to an import package.

        A check that can be satisfied by a file nobody can open is not
        measuring what it says it measures. `MIRI-PY-014` is a MUST worth
        5 points requiring a quickstart to be present; before this, a
        wheel whose `examples/quickstart.py` sat in `.data/data/` passed
        it, having shipped a quickstart that installs to `<venv>/examples/`
        where `importlib.resources` cannot reach it and no consumer will
        look. Two wheels built from one source tree, one of them working,
        scored identically — which is the whole failure of a summary
        number, since a reader compares the number before reading
        anything else.

        Returns:
            The subset of `example_files` under a shipped import package.
        """
        return [name for name in self.example_files if self.within_import_package(name)]

    def dist_info_text(self, basename: str) -> str | None:
        """Read a custom .dist-info member as text.

        Args:
            basename: The member basename inside the dist-info directory.

        Returns:
            The decoded content, or None when absent.
        """
        if self.dist_info is None:
            return None
        return self.read_text(f"{self.dist_info}/{basename}")

    @cached_property
    def newest_member_timestamp(self) -> datetime.datetime | None:
        """The newest zip member timestamp, as a naive UTC-ish datetime.

        Returns:
            The maximum member date_time; None for unreadable archives or
            for reproducible builds (all members share one fixed timestamp,
            e.g. SOURCE_DATE_EPOCH), where wall-clock comparison is
            meaningless. Zip timestamps carry no timezone; callers must
            apply tolerance.
        """
        if self.archive is None:
            return None
        stamps = set()
        for info in self.archive.infolist():
            try:
                stamps.add(datetime.datetime(*info.date_time))
            except ValueError:
                continue
        if not stamps:
            return None
        if len(stamps) == 1 and len(self.names) > 1:
            return None  # reproducible build: fixed timestamps
        return max(stamps)
