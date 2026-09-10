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
import zipfile
from functools import cached_property
from pathlib import Path
from typing import Any, Final

from ...constants.mappings import FilesByName
from ...constants.metadata import AGENT_METADATA_DIR, DIST_INFO_SUFFIX
from .constants import (
    BINARY_COMPONENT_SUFFIXES,
    EXAMPLES_DIR_NAME,
    FILE_API_GRAPH,
    FILE_EXT_PY,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    HEADER_NAME,
    HEADER_VERSION,
    SBOMS_DIR_NAME,
    SCHEMA_API_GRAPH,
    SCHEMA_LIFECYCLE,
    SCHEMA_MIGRATION_GUIDE,
    SCHEMA_SDK_MANIFEST,
    SCHEMA_USAGE_PATTERNS,
)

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


class WheelContext:
    """Read-only, cached view over one wheel archive."""

    def __init__(
        self,
        wheel_path: Path,
        previous_wheel: WheelContext | None = None,
        network_allowed: bool = False,
    ):
        """Bind the context to one wheel file; nothing is read until asked.

        Args:
            wheel_path: The wheel archive to analyze.
            previous_wheel: Context over the prior release's wheel, when the
                run has the previous-release capability.
            network_allowed: Whether this run holds the network capability.
                Checks with a normative offline fallback (MIRI-PY-009) branch
                on it; they must never touch the network when it is False.
        """
        self.wheel_path = wheel_path
        self.previous_wheel = previous_wheel
        self.network_allowed = network_allowed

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
    def record_paths(self) -> set | None:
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
    def agent_metadata_files(self) -> FilesByName:
        """agent-metadata/ member paths keyed by basename (first found)."""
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
    def has_agent_metadata_dir(self) -> bool:
        """Whether any agent-metadata/ directory exists in the package."""
        return bool(self.agent_metadata_files) or any(
            f"/{AGENT_METADATA_DIR}/" in name
            or name.startswith(f"{AGENT_METADATA_DIR}/")
            for name in self.names
        )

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
    def has_binary_components(self) -> bool:
        """Whether the wheel bundles non-Python compiled components.

        Returns:
            True when any member carries a binary-extension suffix — the
            trigger for the PEP 770 SBOM requirement (MIRI-PY-024).
        """
        return any(name.endswith(BINARY_COMPONENT_SUFFIXES) for name in self.names)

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
    def package_import_name(self) -> str:
        """The import name of the package this wheel ships.

        The top-level directory that holds an `__init__.py` and is not
        the dist-info. MIRI-PY-014 needs it to answer the standard's
        "never imports the package it ships in" clause.

        Returns:
            The import name, or "" when the wheel ships no importable
            package — a namespace-only or data-only wheel.
        """
        for name in self.names:
            parts = name.split("/")
            if len(parts) == MIN_NESTED_PATH_SEGMENTS and parts[-1] == "__init__.py":
                top = parts[0]
                if not top.endswith(DIST_INFO_SUFFIX):
                    return top
        return ""

    @cached_property
    def example_files(self) -> list[str]:
        """Python example member paths under any examples/ directory.

        Returns:
            Member paths of .py files (excluding __init__.py) inside an
            examples/ directory anywhere in the package.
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
