"""Centralized version management for MIRI-py.

This module provides utilities for managing version consistency across
all project files and components.
"""

import json
import re
import tomllib
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, Field, JsonValue

from ..constants.files import FILE_PYPROJECT_TOML
from ..constants.metadata import MIRI_MANIFEST_FILE, MIRI_PATTERNS_FILE
from .package_layout import find_metadata_directory


class VersionSource(StrEnum):
    """Where a version string was read from.

    A closed set, written as four bare literals across five
    construction sites.
    """

    TOML = "toml"
    PYTHON = "python"
    MARKDOWN = "markdown"
    JSON = "json"


# The Python files that conventionally declare a package's version.
PYTHON_VERSION_FILES: Final[frozenset[str]] = frozenset({"__init__.py", "conf.py"})

MARKDOWN_SUFFIX: Final[str] = ".md"
JSON_SUFFIX: Final[str] = ".json"


class VersionInfo(BaseModel):
    """Version information from a specific file."""

    file_path: Path = Field(..., description="Path to the file")
    version: str = Field(..., description="Version string found")
    location: str = Field(..., description="Location within file (line, key, etc.)")
    source_type: str = Field(..., description="Type of file (toml, python, json, etc.)")


class VersionConsistencyReport(BaseModel):
    """Report of version consistency across project files."""

    canonical_version: str = Field(..., description="Version from VERSION file")
    found_versions: list[VersionInfo] = Field(
        default_factory=list, description="All versions found"
    )
    inconsistencies: list[str] = Field(
        default_factory=list, description="Inconsistency issues"
    )
    is_consistent: bool = Field(..., description="Whether all versions match")
    checked_files: list[Path] = Field(
        default_factory=list, description="Files that were checked"
    )


class VersionManager:
    """Centralized version management for MIRI-py."""

    VERSION_LOCATIONS = [
        "pyproject.toml",
        "src/miri_py/__init__.py",
        "docs/conf.py",
        "CHANGELOG.md",
        "README.md",
    ]

    @classmethod
    def get_project_root(cls) -> Path:
        """Get the project root directory."""
        # Start from this file and go up until we find VERSION file
        current = Path(__file__).parent
        while current != current.parent:
            if (current / "VERSION").exists():
                return current
            current = current.parent

        # Fallback: assume we're in src/miri_py/core/
        return Path(__file__).parent.parent.parent.parent

    @classmethod
    def get_version(cls) -> str:
        """Get the canonical version.

        Installed distributions answer from package metadata; a development
        checkout answers from the repository's VERSION file. Never requires
        repo files when running from an installed wheel.

        Returns:
            The version string.

        Raises:
            FileNotFoundError: When neither distribution metadata nor a
                VERSION file is available.
        """
        from importlib.metadata import PackageNotFoundError, version

        try:
            return version("miri-py")
        except PackageNotFoundError:
            pass
        version_file = cls.get_project_root() / "VERSION"
        if not version_file.exists():
            raise FileNotFoundError(f"VERSION file not found at {version_file}")
        return version_file.read_text().strip()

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
        if file_path.name in PYTHON_VERSION_FILES:
            return cls._extract_from_python
        if file_path.suffix == MARKDOWN_SUFFIX:
            return cls._extract_from_markdown
        if file_path.suffix == JSON_SUFFIX:
            return cls._extract_from_json
        return None

    @classmethod
    def _extract_from_toml(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from TOML files."""
        versions = []
        try:
            data = tomllib.loads(content)

            # Poetry version
            if (
                "tool" in data
                and "poetry" in data["tool"]
                and "version" in data["tool"]["poetry"]
            ):
                versions.append(
                    VersionInfo(
                        file_path=file_path,
                        version=data["tool"]["poetry"]["version"],
                        location="tool.poetry.version",
                        source_type=VersionSource.TOML,
                    )
                )

            # Project version (PEP 621)
            if "project" in data and "version" in data["project"]:
                versions.append(
                    VersionInfo(
                        file_path=file_path,
                        version=data["project"]["version"],
                        location="project.version",
                        source_type=VersionSource.TOML,
                    )
                )

        except Exception:
            # If TOML parsing fails, try regex fallback for project version only
            version_patterns = [
                r'^\s*version\s*=\s*["\']([^"\']+)["\']',  # Project version at start of line
                r'\[tool\.poetry\]\s*\n[^[]*version\s*=\s*["\']([^"\']+)["\']',  # Poetry version
            ]

            for pattern in version_patterns:
                matches = re.finditer(pattern, content, re.MULTILINE | re.DOTALL)
                for match in matches:
                    versions.append(
                        VersionInfo(
                            file_path=file_path,
                            version=match.group(1),
                            location=f"line {content[:match.start()].count(chr(10)) + 1}",
                            source_type=VersionSource.TOML,
                        )
                    )

        return versions

    @classmethod
    def _extract_from_python(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from Python files."""
        versions = []

        # Common Python version patterns
        patterns = [
            r'__version__\s*=\s*["\']([^"\']+)["\']',
            r'version\s*=\s*["\']([^"\']+)["\']',
            r'VERSION\s*=\s*["\']([^"\']+)["\']',
            r'release\s*=\s*["\']([^"\']+)["\']',  # Sphinx conf.py
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, content)
            for match in matches:
                versions.append(
                    VersionInfo(
                        file_path=file_path,
                        version=match.group(1),
                        location=f"line {content[:match.start()].count(chr(10)) + 1}",
                        source_type=VersionSource.PYTHON,
                    )
                )

        return versions

    @classmethod
    def _extract_from_markdown(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from Markdown files."""
        versions = []

        # Changelog version patterns
        patterns = [
            r"##\s*\[([^\]]+)\]",  # ## [1.0.0]
            r"##\s*([0-9]+\.[0-9]+\.[0-9]+)",  # ## 1.0.0
            r"Version\s+([0-9]+\.[0-9]+\.[0-9]+)",  # Version 1.0.0
        ]

        for pattern in patterns:
            matches = re.finditer(pattern, content)
            for match in matches:
                versions.append(
                    VersionInfo(
                        file_path=file_path,
                        version=match.group(1),
                        location=f"line {content[:match.start()].count(chr(10)) + 1}",
                        source_type=VersionSource.MARKDOWN,
                    )
                )

        return versions

    @classmethod
    def _extract_from_json(cls, file_path: Path, content: str) -> list[VersionInfo]:
        """Extract version from JSON files."""
        versions = []
        try:
            data = json.loads(content)

            # Common JSON version locations
            version_keys = ["version", "miri_version", "package_version"]

            def find_versions(obj: JsonValue, path: str = "") -> None:
                if isinstance(obj, list):
                    for index, item in enumerate(obj):
                        find_versions(item, f"{path}[{index}]")
                    return
                if not isinstance(obj, dict):
                    return

                for key, value in obj.items():
                    current_path = f"{path}.{key}" if path else key
                    if key in version_keys and isinstance(value, str):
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
            is_consistent=len(inconsistencies) == 0,
            checked_files=checked_files,
        )

    @classmethod
    def update_metadata_files(cls, package_path: Path) -> None:
        """Update all MIRI metadata files with current version."""
        miri_version = cls.get_miri_version()

        # Update sdk-manifest.json
        manifest_file = find_metadata_directory(package_path) / MIRI_MANIFEST_FILE
        if manifest_file.exists():
            try:
                with manifest_file.open() as f:
                    manifest = json.load(f)

                manifest["miri_version"] = miri_version
                manifest["generated_at"] = datetime.now().isoformat()

                with manifest_file.open("w") as f:
                    json.dump(manifest, f, indent=2)

            except (OSError, json.JSONDecodeError) as e:
                print(f"Warning: Could not update {manifest_file}: {e}")

        # Update usage-patterns.json
        patterns_file = find_metadata_directory(package_path) / MIRI_PATTERNS_FILE
        if patterns_file.exists():
            try:
                with patterns_file.open() as f:
                    patterns = json.load(f)

                if "metadata" not in patterns:
                    patterns["metadata"] = {}

                patterns["metadata"]["miri_version"] = miri_version
                patterns["metadata"]["updated_at"] = datetime.now().isoformat()

                with patterns_file.open("w") as f:
                    json.dump(patterns, f, indent=2)

            except (OSError, json.JSONDecodeError) as e:
                print(f"Warning: Could not update {patterns_file}: {e}")


def get_version() -> str:
    """Convenience function to get the current MIRI version."""
    return VersionManager.get_version()


def validate_version_consistency() -> VersionConsistencyReport:
    """Convenience function to validate version consistency."""
    return VersionManager.validate_version_consistency()
