"""The `.data/` tree and its relationship to package data: PEP 427

The `.data/` tree and its relationship to package data: PEP 427
gives `.data/` a fixed set of subdirectory names, and mixing it with
in-package data is a portability trap.

Split out of a single 1686-line module whose methods reached nesting
depth 11. A mixin rather than a free function per check: every check
takes the same two arguments and returns the same type, and the mixin
keeps that contract visible while letting the validator stay one object
to the dispatch table.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

from ....wheel_filename import WheelFilename
from ...models import RuleCategory, RuleSeverity, ValidationIssue
from ..config import (
    DATA_EXTENSIONS_KEY,
    REQUIRED_SHEBANG_KEY,
    VALID_SUBDIRECTORIES_KEY,
    ValidatorConfig,
)
from ..identity import CheckIdentity
from .archive import WheelArchive
from .data_tree import VALID_SUBDIRECTORIES

logger = logging.getLogger(__name__)

# Extensions the file-types check recognises as data. A set literal
# inside the check before, so a second check could recognise a different
# list without anything noticing.
DATA_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".conf",
        ".txt",
        ".md",
        ".rst",
        ".html",
        ".css",
        ".js",
        ".xml",
        ".csv",
        ".tsv",
        ".sql",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".svg",
        ".ico",
        ".ttf",
        ".woff",
        ".woff2",
    }
)

# What counts as documentation, wherever it is shipped. Matched
# case-insensitively against the whole member name, which is why the
# README and CHANGELOG entries are lowercase here.
DOC_PATTERNS: Final[tuple[str, ...]] = (
    ".md",
    ".rst",
    ".txt",
    "readme",
    "changelog",
    "docs/",
    "examples/",
)

# A wheel filename has at least distribution, version, python, abi and
# platform tags.
WHEEL_NAME_PARTS: Final[int] = 5

# The scheme subdirectory whose contents install system-wide.
SCHEME_DATA: Final[str] = "data"

# The scheme subdirectory holding installable scripts.
SCHEME_SCRIPTS: Final[str] = "scripts"

# Shebangs the installer rewrites to the target interpreter. Anything
# else is a literal path that will not survive installation.
INSTALLER_SHEBANGS: Final[tuple[str, ...]] = ("#!python", "#!pythonw")

# Files that usually belong inside the package rather than in .data/data.
PACKAGE_SPECIFIC_PATTERNS: Final[tuple[tuple[str, str], ...]] = (
    ("examples/", "example files"),
    ("docs/", "documentation files"),
    ("config/", "configuration files"),
    ("templates/", "template files"),
    ("static/", "static assets"),
    (".md", "markdown documentation"),
    (".rst", "reStructuredText documentation"),
    ("readme", "readme files"),
    ("changelog", "changelog files"),
)


class DataDirectoryChecks:
    """The `.data/` tree and its relationship to package data: PEP 427"""

    def _check_data_directory_structure(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check .data subdirectories against the five PEP 427 names.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per invalid subdirectory. It used to be one per
            *file* inside an invalid subdirectory — the loop walked
            members and reported about directories, so three files under
            one bad name produced three identical findings.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-030",
            name="Data Directory Structure",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        valid = config.strings(VALID_SUBDIRECTORIES_KEY, VALID_SUBDIRECTORIES)
        data = WheelArchive.read(wheel_path).data_tree()

        return [
            identity.issue(
                message=(
                    f"Invalid subdirectory '{name}' in .data directory. "
                    f"Valid subdirectories: {', '.join(valid)}"
                ),
                file_path=str(wheel_path),
                context={"invalid_subdir": name, "valid_subdirs": list(valid)},
            )
            for name in data.subdirectories()
            if name not in valid
        ]

    def _check_data_scripts_validation(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check scripts in .data/scripts/ carry an installer shebang.

        `#!python` is rewritten to the target interpreter at install
        time; a literal path is not, so the script breaks in any
        environment but the one that built it.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per script whose first line is neither empty nor a
            recognised shebang. An empty first line is left alone, as it
            was before: a script with no shebang at all is a different
            problem from one with the wrong shebang.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-031",
            name="Data Directory Scripts Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        accepted = config.strings(REQUIRED_SHEBANG_KEY, INSTALLER_SHEBANGS)
        archive = WheelArchive.read(wheel_path)

        findings: list[ValidationIssue] = []
        for entry in archive.data_tree().files_under(SCHEME_SCRIPTS):
            first_line = archive.first_line_of(entry.name)
            if not first_line or first_line.startswith(accepted):
                continue
            findings.append(
                identity.issue(
                    message=(
                        f"Script '{entry.name}' should start with '#!python' "
                        "or '#!pythonw' for proper installation"
                    ),
                    file_path=str(wheel_path),
                    line_number=1,
                    context={"script_file": entry.name, "first_line": first_line},
                )
            )
        return findings

    def _check_data_directory_empty(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check for .data directories that declare no files.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per empty directory.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-032",
            name="Data Directory Content Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
        data = WheelArchive.read(wheel_path).data_tree()

        return [
            identity.issue(
                message=(
                    f"Empty .data directory '{directory}' should be omitted "
                    "from wheel"
                ),
                file_path=str(wheel_path),
                context={"empty_data_dir": directory},
            )
            for directory in data.empty_directories()
        ]

    def _check_data_directory_naming(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check the .data directory is named for the distribution.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per misnamed directory. A filename that does not
            parse as a wheel name yields nothing: the expected name
            cannot be derived, and guessing would report every wheel.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-033",
            name="Data Directory Naming Convention",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        filename = WheelFilename.of(wheel_path)
        if filename is None:
            return []

        expected = filename.data_directory()
        data = WheelArchive.read(wheel_path).data_tree()

        return [
            identity.issue(
                message=(f"Data directory '{directory}' should be named '{expected}'"),
                file_path=str(wheel_path),
                context={"actual": directory, "expected": expected},
            )
            for directory in data.directories()
            if directory != expected
        ]

    def _check_data_file_permissions(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check scripts in .data/scripts/ are marked executable.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per non-executable script. Members whose archive
            records no permissions at all are skipped: a zero
            `external_attr` is an absence of evidence, not evidence of a
            non-executable file, and many build backends write nothing.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-034",
            name="Data Directory File Permissions",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        archive = WheelArchive.read(wheel_path)

        return [
            identity.issue(
                message=(f"Script '{entry.name}' may need executable permissions"),
                file_path=str(wheel_path),
                context={
                    "script_file": entry.name,
                    "permissions": oct(archive.modes.get(entry.name, 0)),
                },
            )
            for entry in archive.data_tree().files_under(SCHEME_SCRIPTS)
            if archive.declares_mode(entry.name)
            and not archive.is_executable(entry.name)
        ]

    def _check_data_directory_purpose(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check .data/data/ for files that belong in the package instead.

        `.data/data/` installs to a system-level scheme path. Files a
        package reads at runtime — its own docs, templates, config —
        belong inside the package as package_data, where they travel with
        the import.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            At most one issue, summarising what was found.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-053",
            name="Data Directory Purpose Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
        data = WheelArchive.read(wheel_path).data_tree()

        misplaced = [
            (entry.name, description)
            for entry in data.files_under(SCHEME_DATA)
            for pattern, description in PACKAGE_SPECIFIC_PATTERNS
            if pattern in entry.name.lower()
        ]
        # One description per file: the original broke out of the pattern
        # loop on the first match, so a file matching two patterns was
        # counted once.
        first_match: dict[str, str] = {}
        for name, description in misplaced:
            first_match.setdefault(name, description)

        if not first_match:
            return []

        pairs = list(first_match.items())
        descriptions = {description for _, description in pairs}
        return [
            identity.issue(
                message=(
                    f"Found {len(pairs)} package-specific files in .data "
                    f"directory ({', '.join(descriptions)}) - consider using "
                    "package_data instead"
                ),
                file_path=str(wheel_path),
                context={
                    "potentially_misplaced": pairs[:5],
                    "total_count": len(pairs),
                },
            )
        ]

    def _check_package_data_structure(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Report data files shipped inside packages (package_data).

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            At most one issue, counting each file once. It used to test
            every file against every package directory, so a file in a
            nested package was counted once per ancestor.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-050",
            name="Package Data Structure Detection",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
        data_files = WheelArchive.read(wheel_path).package_tree().data_files()
        if not data_files:
            return []

        names = [member.name for member in data_files]
        return [
            identity.issue(
                message=(
                    f"Found {len(names)} package data files in package "
                    "directories (setuptools package_data approach)"
                ),
                file_path=str(wheel_path),
                context={"package_data_files": names[:5], "total_count": len(names)},
            )
        ]

    def _check_mixed_data_approaches(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Report a wheel using both package_data and a .data directory.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            At most one issue. The package-data half of this test was a
            byte-identical copy of `_check_package_data_structure`'s
            derivation, differing only in short-circuiting to a bool.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-051",
            name="Mixed Data Approaches Detection",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        archive = WheelArchive.read(wheel_path)
        has_data_directory = not archive.data_tree().is_empty
        has_package_data = archive.package_tree().ships_package_data

        if not (has_data_directory and has_package_data):
            return []

        return [
            identity.issue(
                message=(
                    "Package uses both setuptools package_data and PEP 427 "
                    ".data directory - consider consolidating"
                ),
                file_path=str(wheel_path),
                context={
                    "has_data_directory": has_data_directory,
                    "has_package_data": has_package_data,
                },
            )
        ]

    def _check_package_data_file_types(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Report recognised data file types shipped inside packages.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            At most one issue, summarising the extensions found.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-052",
            name="Package Data File Types",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        recognised = config.name_set(DATA_EXTENSIONS_KEY, DATA_EXTENSIONS)
        counts = {
            suffix: number
            for suffix, number in (
                WheelArchive.read(wheel_path).package_tree().data_suffixes().items()
            )
            if suffix in recognised
        }
        if not counts:
            return []

        total = sum(counts.values())
        return [
            identity.issue(
                message=(
                    f"Found {total} non-Python files "
                    f"({', '.join(sorted(counts))}) in package directories - "
                    "ensure they're declared in package_data"
                ),
                file_path=str(wheel_path),
                context={"file_types": sorted(counts), "total_count": total},
            )
        ]

    def _check_documentation_location_consistency(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Report documentation split between packages and .data.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            At most one issue, raised only when both locations hold docs.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-054",
            name="Documentation Location Consistency",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
        archive = WheelArchive.read(wheel_path)

        def _is_documentation(name: str) -> bool:
            lowered = name.lower()
            return any(pattern in lowered for pattern in DOC_PATTERNS)

        package_docs = [
            member.name
            for member in archive.package_tree().files
            if _is_documentation(member.name)
        ]
        data_docs = [
            entry.name
            for entry in archive.data_tree().entries
            if _is_documentation(entry.name)
        ]

        if not (package_docs and data_docs):
            return []

        return [
            identity.issue(
                message=(
                    f"Documentation found in both package directories "
                    f"({len(package_docs)} files) and .data directory "
                    f"({len(data_docs)} files) - choose one consistent location"
                ),
                file_path=str(wheel_path),
                context={
                    "package_docs": package_docs[:3],
                    "data_docs": data_docs[:3],
                },
            )
        ]
