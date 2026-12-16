"""Centralized version management for MIRI-py.

This module provides utilities for managing version consistency across
all project files and components.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .._version import package_version
from ..constants.files import FILE_PYPROJECT_TOML
from ..constants.metadata import (
    FIELD_GENERATED_AT,
    FIELD_MIRI_VERSION,
    MIRI_MANIFEST_FILE,
    MIRI_PATTERNS_FILE,
)
from .package_layout import find_metadata_directory
from .pyproject import PyprojectDocument
from .timestamps import utc_stamp

logger = logging.getLogger(__name__)


class VersionSource(StrEnum):
    """Where a version string was read from.

    A closed set, written as four bare literals across five
    construction sites.
    """

    TOML = "toml"
    PYTHON = "python"
    MARKDOWN = "markdown"
    JSON = "json"
    PLAIN = "plain"


# The Python files that conventionally declare a package's version.
PYTHON_VERSION_FILES: Final[frozenset[str]] = frozenset({"__init__.py", "conf.py"})

VERSION_FILENAME: Final[str] = "VERSION"
MARKDOWN_SUFFIX: Final[str] = ".md"
JSON_SUFFIX: Final[str] = ".json"

# How generated JSON documents are indented, everywhere.
JSON_INDENT: Final[int] = 2

# The three pattern tables were rebuilt as list literals on every call
# and recompiled by `re` on every match. They are fixed, so they are
# compiled once.
TOML_VERSION_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    # A project version at the start of a line.
    re.compile(r'^\s*version\s*=\s*["\']([^"\']+)["\']', re.MULTILINE | re.DOTALL),
    # A Poetry version under its own table header.
    re.compile(
        r'\[tool\.poetry\]\s*\n[^[]*version\s*=\s*["\']([^"\']+)["\']',
        re.MULTILINE | re.DOTALL,
    ),
)

PYTHON_VERSION_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r'__version__\s*=\s*["\']([^"\']+)["\']'),
    re.compile(r'version\s*=\s*["\']([^"\']+)["\']'),
    re.compile(r'VERSION\s*=\s*["\']([^"\']+)["\']'),
    re.compile(r'release\s*=\s*["\']([^"\']+)["\']'),  # Sphinx conf.py
)

MARKDOWN_VERSION_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"##\s*\[([^\]]+)\]"),  # ## [1.0.0]
    re.compile(r"##\s*([0-9]+\.[0-9]+\.[0-9]+)"),  # ## 1.0.0
    re.compile(r"Version\s+([0-9]+\.[0-9]+\.[0-9]+)"),  # Version 1.0.0
)

# The JSON keys a version can hide under, at any depth.
JSON_VERSION_KEYS: Final[frozenset[str]] = frozenset(
    {"version", "miri_version", "package_version"}
)


class VersionInfo(BaseModel):
    """One version string, and where it was found.

    Attributes:
        file_path: The file it was read from.
        version: The version string.
        location: Where in the file — a dotted key path, a JSON path, or
            a line number.
        source_type: Which reader found it. Declared `str` while every
            one of the five construction sites assigned a `VersionSource`
            member, so the enum existed and the field did not use it.
    """

    model_config = ConfigDict(frozen=True)

    file_path: Path
    version: str = Field(default="")
    location: str = Field(default="")
    source_type: VersionSource = Field(default=VersionSource.TOML)


class VersionConsistencyReport(BaseModel):
    """What every version-carrying file in the project says.

    Attributes:
        canonical_version: What the project actually is.
        found_versions: Every version found, with its location.
        inconsistencies: One message per version that disagrees.
        checked_files: The files that were read.
    """

    model_config = ConfigDict(frozen=True)

    canonical_version: str = Field(default="")
    found_versions: list[VersionInfo] = Field(default_factory=list)
    inconsistencies: list[str] = Field(default_factory=list)
    checked_files: list[Path] = Field(default_factory=list)

    @property
    def is_consistent(self) -> bool:
        """Whether every version found matches the canonical one.

        A stored field, passed in as `len(inconsistencies) == 0` by the
        one place that builds this — so it could be constructed saying
        "consistent" while listing disagreements. It derives from the
        list; it is read off the list.

        Returns:
            True when nothing disagrees.
        """
        return not self.inconsistencies


# Where this project states its version. A mutable class-level list of
# five bare literals, one of which restated `FILE_PYPROJECT_TOML` — a
# constant this module already imports and uses two methods below.
#
# `VERSION` was not among them, and it is the one file most likely to
# drift: nothing reads it any more (see `miri_py._version`), so nothing
# would notice it disagreeing with the declaration.
VERSION_LOCATIONS: Final[tuple[str, ...]] = (
    FILE_PYPROJECT_TOML,
    "VERSION",
    "src/miri_py/__init__.py",
    "docs/conf.py",
    "CHANGELOG.md",
    "README.md",
)


class VersionStamp(BaseModel):
    """The version and timestamp written into a generated document.

    Both keys are declared and required by both metadata schemas, so
    the stamp is the same shape for either file.

    Attributes:
        miri_version: The version of the tool that generated it.
        generated_at: When, in ISO-8601.
    """

    model_config = ConfigDict(frozen=True)

    miri_version: str = Field(default="")
    generated_at: str = Field(default="")

    @classmethod
    def now(cls, miri_version: str) -> VersionStamp:
        """A stamp for this moment.

        Args:
            miri_version: The version to record.

        Returns:
            The stamp.
        """
        # Was `isoformat()` with no `timespec`, so a document re-stamped
        # here carried microseconds where every document a builder wrote
        # carried seconds — two `generated_at` formats inside one
        # package's agent-metadata.
        return cls(
            miri_version=miri_version,
            generated_at=utc_stamp(),
        )

    def applied_to(self, document_path: Path) -> str:
        """Write this stamp into one generated JSON document.

        The document is edited in place rather than round-tripped
        through a model: it is a generated file with a declared key
        order, and re-serialising it from a model would move the
        stamped keys to the front of it.

        Args:
            document_path: The file to stamp.

        Returns:
            "" on success or when the file is absent, and a warning
            message when it could not be read or written.
        """
        if not document_path.exists():
            return ""
        try:
            document = json.loads(document_path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                return f"Warning: {document_path} is not a JSON object"
            document[FIELD_MIRI_VERSION] = self.miri_version
            document[FIELD_GENERATED_AT] = self.generated_at
            document_path.write_text(
                json.dumps(document, indent=JSON_INDENT) + "\n", encoding="utf-8"
            )
        except (OSError, json.JSONDecodeError) as error:
            return f"Warning: Could not update {document_path}: {error}"
        return ""


class VersionManager:
    """Centralized version management for MIRI-py."""

    VERSION_LOCATIONS: Final[tuple[str, ...]] = VERSION_LOCATIONS

    @classmethod
    def get_project_root(cls) -> Path:
        """Get the project root directory."""
        # The marker was a `VERSION` file, which is the second copy of
        # the number this project no longer keeps — see
        # `miri_py._version`. A project root is the directory holding
        # the declaration.
        current = Path(__file__).resolve().parent
        while current != current.parent:
            if (current / FILE_PYPROJECT_TOML).exists():
                return current
            current = current.parent

        # Fallback: assume we're in src/miri_py/core/
        return Path(__file__).resolve().parent.parent.parent.parent

    @classmethod
    def get_version(cls) -> str:
        """Get the canonical version.

        Installed distributions answer from package metadata; a
        development checkout answers from the `pyproject.toml`
        declaration the build stamps that metadata from. It read the
        repository's `VERSION` file, a second literal nothing kept in
        step with the declaration — see `miri_py._version`.

        Returns:
            The version string.
        """
        return package_version()

    @classmethod
    def get_miri_version(cls) -> str:
        """Get current MIRI version (alias for get_version)."""
        return cls.get_version()

    @classmethod
    def extract_version_from_file(cls, file_path: Path) -> list[VersionInfo]:
        """Extract version information from a specific file."""
        if not file_path.exists():
            return []

        extractor = cls._extractor_for(file_path)
        if extractor is None:
            return []

        return list(extractor(file_path, file_path.read_text()))

    @classmethod
    def _extractor_for(
        cls, file_path: Path
    ) -> Callable[[Path, str], list[VersionInfo]] | None:
        """Which reader knows how to find versions in this file.

        Args:
            file_path: The file to read.

        Returns:
            Its reader, or None when no reader claims the file.
        """
        if file_path.name == FILE_PYPROJECT_TOML:
            return cls._extract_from_toml
        if file_path.name == VERSION_FILENAME:
            return cls._extract_from_version_file
        if file_path.name in PYTHON_VERSION_FILES:
            return cls._extract_from_python
        if file_path.suffix == MARKDOWN_SUFFIX:
            return cls._extract_from_markdown
        if file_path.suffix == JSON_SUFFIX:
            return cls._extract_from_json
        return None

    @classmethod
    def _extract_from_version_file(
        cls, file_path: Path, content: str
    ) -> list[VersionInfo]:
        """The bare version string a `VERSION` file holds.

        Args:
            file_path: The file the content came from.
            content: Its text — the whole file is the version.

        Returns:
            One entry, or none when the file is empty.
        """
        declared = content.strip()
        if not declared:
            return []
        return [
            VersionInfo(
                file_path=file_path,
                version=declared,
                location=VERSION_FILENAME,
                source_type=VersionSource.PLAIN,
            )
        ]

    @classmethod
    def _extract_from_toml(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from TOML files.

        This walked `data["tool"]["poetry"]["version"]` behind a
        three-clause `in` chain, then `data["project"]["version"]`
        behind another, with a bare `except Exception` around both — so
        a pyproject declaring a non-string version raised inside
        `VersionInfo`, was swallowed as though the file had failed to
        parse, and the regex fallback answered instead.

        Args:
            file_path: The file the content came from.
            content: Its text.

        Returns:
            One entry per version the file declares. Falls back to
            regex only when the text is not valid TOML, which is what
            the fallback was for.
        """
        document = PyprojectDocument.parse(content)
        if document is None:
            return cls._toml_versions_by_regex(file_path, content)

        return [
            VersionInfo(
                file_path=file_path,
                version=declared.version,
                location=declared.location,
                source_type=VersionSource.TOML,
            )
            for declared in document.declared_versions()
        ]

    @classmethod
    def _toml_versions_by_regex(
        cls, file_path: Path, content: str
    ) -> list[VersionInfo]:
        """Read versions out of TOML that does not parse.

        Args:
            file_path: The file the content came from.
            content: Its text.

        Returns:
            One entry per pattern match.
        """
        return [
            VersionInfo(
                file_path=file_path,
                version=match.group(1),
                location=cls._line_of(content, match.start()),
                source_type=VersionSource.TOML,
            )
            for pattern in TOML_VERSION_PATTERNS
            for match in pattern.finditer(content)
        ]

    @classmethod
    def _extract_from_python(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from Python files.

        Args:
            file_path: The file the content came from.
            content: Its text.

        Returns:
            One entry per pattern match.
        """
        return cls._matches(
            file_path, content, PYTHON_VERSION_PATTERNS, VersionSource.PYTHON
        )

    @classmethod
    def _extract_from_markdown(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from Markdown files.

        Args:
            file_path: The file the content came from.
            content: Its text.

        Returns:
            One entry per pattern match. Note that a changelog states
            every release it has ever had, so this returns the project's
            history rather than its current version — see the audit
            note on `validate_version_consistency`.
        """
        return cls._matches(
            file_path, content, MARKDOWN_VERSION_PATTERNS, VersionSource.MARKDOWN
        )

    @classmethod
    def _matches(
        cls,
        file_path: Path,
        content: str,
        patterns: tuple[re.Pattern[str], ...],
        source: VersionSource,
    ) -> list[VersionInfo]:
        """Every version a pattern table finds in one file.

        The three regex readers each wrote this loop out, and each wrote
        `f"line {content[:match.start()].count(chr(10)) + 1}"` inline.

        Args:
            file_path: The file the content came from.
            content: Its text.
            patterns: What to look for.
            source: Which reader is asking.

        Returns:
            One entry per match.
        """
        return [
            VersionInfo(
                file_path=file_path,
                version=match.group(1),
                location=cls._line_of(content, match.start()),
                source_type=source,
            )
            for pattern in patterns
            for match in pattern.finditer(content)
        ]

    @staticmethod
    def _line_of(content: str, offset: int) -> str:
        """Which line an offset falls on, as a location string.

        Args:
            content: The text.
            offset: A character offset into it.

        Returns:
            "line N", counting from 1.
        """
        return f"line {content.count(chr(10), 0, offset) + 1}"

    @classmethod
    def _extract_from_json(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from JSON files."""
        versions = []
        try:
            data = json.loads(content)

            def find_versions(obj: JsonValue, path: str = "") -> None:
                if isinstance(obj, list):
                    for index, item in enumerate(obj):
                        find_versions(item, f"{path}[{index}]")
                    return
                if not isinstance(obj, dict):
                    return

                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    if key in JSON_VERSION_KEYS and isinstance(value, str):
                        versions.append(
                            VersionInfo(
                                file_path=file_path,
                                version=value,
                                location=current_path,
                                source_type=VersionSource.JSON,
                            )
                        )
                        continue
                    if isinstance(value, dict | list):
                        find_versions(value, current_path)

            find_versions(data)

        except json.JSONDecodeError:
            pass

        return versions

    @classmethod
    def validate_version_consistency(cls) -> VersionConsistencyReport:
        """Validate version consistency across all project files."""
        project_root = cls.get_project_root()
        canonical_version = cls.get_version()

        all_versions = []
        checked_files = []
        inconsistencies = []

        # Check all known version locations
        for location in cls.VERSION_LOCATIONS:
            file_path = project_root / location
            if file_path.exists():
                checked_files.append(file_path)
                versions = cls.extract_version_from_file(file_path)
                all_versions.extend(versions)

        # Check for inconsistencies
        for version_info in all_versions:
            if version_info.version != canonical_version:
                inconsistencies.append(
                    f"{version_info.file_path.name}: {version_info.location} "
                    f"has version '{version_info.version}' but expected '{canonical_version}'"
                )

        return VersionConsistencyReport(
            canonical_version=canonical_version,
            found_versions=all_versions,
            inconsistencies=inconsistencies,
            checked_files=checked_files,
        )

    @classmethod
    def update_metadata_files(cls, package_path: Path) -> None:
        """Re-stamp this package's generated metadata with the version.

        Two near-identical blocks, differing in which file they opened
        and which keys they wrote. The manifest half wrote `miri_version`
        and `generated_at`, both of which that schema declares and
        requires. The patterns half wrote `metadata.miri_version` and
        `metadata.updated_at` into a `metadata` block that
        `usage-patterns-v1` does not declare, nothing reads, and no
        generated document contains — while leaving `generated_at`,
        which that schema does require, untouched. It stamped a section
        it invented and skipped the one that exists.

        Args:
            package_path: The package whose metadata directory holds the
                two documents.
        """
        stamp = VersionStamp.now(cls.get_miri_version())
        metadata_dir = find_metadata_directory(package_path)

        for filename in (MIRI_MANIFEST_FILE, MIRI_PATTERNS_FILE):
            failure = stamp.applied_to(metadata_dir / filename)
            if failure:
                logger.warning("%s", failure)


def get_version() -> str:
    """Convenience function to get the current MIRI version."""
    return VersionManager.get_version()


def validate_version_consistency() -> VersionConsistencyReport:
    """Convenience function to validate version consistency."""
    return VersionManager.validate_version_consistency()
