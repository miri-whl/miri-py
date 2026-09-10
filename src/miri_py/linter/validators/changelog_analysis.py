"""The three analyses a changelog is put through.

Split out of `changelog_validator.py` along with the models it returns.
Each of these takes a read changelog and answers one question —
does it follow Keep a Changelog, do its versions agree with the
package's, and is it any good — and `ChangelogValidator` composes the
three.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from .changelog_models import (
    NO_SCORE,
    PERFECT_SCORE,
    ChangelogValidationResult,
    MIRIUpgradeAnalysis,
    QualityMetrics,
    VersionEntry,
    description_quality,
)
from .changelog_vocabulary import ChangelogProse, Topic

PENALTY_NO_VERSION_ENTRIES: Final[float] = 30.0
PENALTY_NOT_KEEP_A_CHANGELOG: Final[float] = 10.0
PENALTY_ENTRY_WITHOUT_CHANGES: Final[float] = 10.0
PENALTY_ENTRY_WITHOUT_DATE: Final[float] = 5.0
# Markdown prefixes the parser strips. `"### "` opens a section and
# `"- "` opens a change item; both were sliced by a bare index.
SECTION_PREFIX: Final[str] = "### "
MARKDOWN_SUFFIX: Final[str] = ".md"
# How each kind of file states a version. Three filenames share the
# same expression, which is why the dispatch is a mapping rather than
# a chain that spelled it out once per branch.
ASSIGNMENT_VERSION: Final[re.Pattern[str]] = re.compile(
    r"""version\s*=\s*["'](?P<version>[^"']+)["']"""
)
DUNDER_VERSION: Final[re.Pattern[str]] = re.compile(
    r"""__version__\s*=\s*["'](?P<version>[^"']+)["']"""
)
MARKDOWN_VERSION: Final[re.Pattern[str]] = re.compile(r"## \[(?P<version>[^\]]+)\]")
VERSION_PATTERN_BY_FILENAME: Final[dict[str, re.Pattern[str]]] = {
    "pyproject.toml": ASSIGNMENT_VERSION,
    "setup.py": ASSIGNMENT_VERSION,
    "conf.py": ASSIGNMENT_VERSION,
    "__init__.py": DUNDER_VERSION,
    "_version.py": DUNDER_VERSION,
}
CHANGE_ITEM_PREFIX: Final[str] = "- "


class KeepChangelogValidator:
    """Validates changelog follows Keep a Changelog format."""

    # The section headings "Keep a Changelog" defines. A frozenset:
    # the question asked of it is membership, and nothing adds to it at
    # runtime.
    #
    # NOTHING READS THIS. `validate_format` checks the header, the
    # version entries, their dates and whether they carry changes — it
    # never checks that a section is one of these. Naming the vocabulary
    # without checking against it is why that gap is invisible. Left
    # declared rather than deleted because implementing the check would
    # change scores, which is a decision rather than a cleanup.
    REQUIRED_SECTIONS: Final[frozenset[str]] = frozenset(
        {
            "Added",
            "Changed",
            "Deprecated",
            "Removed",
            "Fixed",
            "Security",
        }
    )
    # A Keep-a-Changelog version heading: `## [1.2.3] - 2026-01-31`.
    # Compiled once at class definition rather than re-read from a
    # string on every line of every changelog.
    VERSION_PATTERN: Final[re.Pattern[str]] = re.compile(
        r"## \[(?P<version>\d+\.\d+\.\d+)\] - (?P<date>\d{4}-\d{2}-\d{2})"
    )

    def validate_format(self, changelog_content: str) -> ChangelogValidationResult:
        """Validate changelog format compliance.

        Args:
            changelog_content: Content of the changelog file

        Returns:
            Validation result with format compliance details
        """
        result = ChangelogValidationResult(is_valid=True, score=PERFECT_SCORE)

        # Check for "Keep a Changelog" header
        if "keep a changelog" not in changelog_content.lower():
            result.add_warning(
                "Changelog does not reference 'Keep a Changelog' standard"
            )
            result.score -= PENALTY_NOT_KEEP_A_CHANGELOG

        # Parse version entries
        version_entries = self._parse_version_entries(changelog_content)
        result.version_entries = version_entries

        if not version_entries:
            result.add_error("No version entries found in changelog")
            result.score -= PENALTY_NO_VERSION_ENTRIES
            return result

        for entry in version_entries:
            if not entry.date:
                result.add_warning(f"Version {entry.version} missing release date")
                result.score -= PENALTY_ENTRY_WITHOUT_DATE

            if not entry.changes:
                result.add_warning(
                    f"Version {entry.version} has no categorized changes"
                )
                result.score -= PENALTY_ENTRY_WITHOUT_CHANGES

        return result

    def _parse_version_entries(self, content: str) -> list[VersionEntry]:
        """Parse version entries from changelog content.

        Args:
            content: Changelog content

        Returns:
            List of parsed version entries
        """
        entries: list[VersionEntry] = []
        lines = content.split("\n")
        # Unannotated, mypy narrowed these to None and called every
        # branch that uses them unreachable — they are rebound inside
        # the loop.
        current_entry: VersionEntry | None = None
        current_section: str | None = None

        for line in lines:
            # Check for version header
            version_match = self.VERSION_PATTERN.match(line)
            if version_match:
                if current_entry:
                    entries.append(current_entry)

                current_entry = VersionEntry(
                    version=version_match.group("version"),
                    date=version_match.group("date"),
                )
                current_section = None
                continue

            # Check for section headers
            if current_entry and line.startswith(SECTION_PREFIX):
                section_name = line[len(SECTION_PREFIX) :].strip()
                current_section = section_name
                if section_name not in current_entry.changes:
                    current_entry.changes[section_name] = []
                continue

            # Add content to current section
            if (
                current_entry
                and current_section
                and line.strip().startswith(CHANGE_ITEM_PREFIX)
            ):
                change_item = line.strip()[len(CHANGE_ITEM_PREFIX) :]
                current_entry.changes[current_section].append(change_item)

                # Lowercased once. This was six `.lower()` calls on the
                # same string, one per comparison.
                #
                # The breaking-change test also read `"breaking" or
                # "breaking change"`; any text containing the second
                # contains the first, so that arm could never decide
                # anything.
                change = ChangelogProse.of(change_item)

                if change.mentions(Topic.BREAKING):
                    current_entry.has_breaking_changes = True

                if change.mentions_any(Topic.MIGRATION, Topic.UPGRADE):
                    current_entry.migration_guidance = True

                if change.mentions(Topic.MIRI) and change.mentions_any(
                    Topic.UPGRADE, Topic.MIGRATION
                ):
                    current_entry.miri_upgrade_notes = True

        # Add last entry
        if current_entry:
            entries.append(current_entry)

        return entries


class VersionConsistencyValidator:
    """Validates version consistency across project files."""

    # Scanned in order; each hit keys the returned mapping by its own
    # name, so nothing collides. A tuple because the scan order is the
    # declaration's to state.
    VERSION_LOCATIONS: Final[tuple[str, ...]] = (
        "pyproject.toml",
        "setup.py",
        "__init__.py",
        "_version.py",
        "CHANGELOG.md",
        "docs/conf.py",
    )

    def extract_versions(self, package_path: Path) -> dict[str, str]:
        """Extract version strings from all common locations.

        Args:
            package_path: Path to the package directory

        Returns:
            Dictionary mapping file paths to version strings
        """
        versions: dict[str, str] = {}

        # `_extract_version_from_file` already answers None for a file it
        # cannot read, so the try/except that wrapped this call was
        # catching nothing it raises.
        for location in self.VERSION_LOCATIONS:
            file_path = package_path / location
            if not file_path.exists():
                continue
            version = self._extract_version_from_file(file_path)
            if not version:
                continue
            versions[location] = version

        return versions

    def _extract_version_from_file(self, file_path: Path) -> str | None:
        """The version a file declares, if it declares one.

        This was a five-branch `elif` chain in which three branches ran
        the same expression — `pyproject.toml`, `setup.py` and `conf.py`
        all state a version as `version = "..."`. Three copies of one
        derivation, and a fourth branch testing membership of a list
        literal. The mapping below is that dispatch as data.

        Args:
            file_path: Path to the file

        Returns:
            Version string if found, None otherwise
        """
        pattern = VERSION_PATTERN_BY_FILENAME.get(file_path.name)
        if pattern is None and file_path.suffix == MARKDOWN_SUFFIX:
            pattern = MARKDOWN_VERSION
        if pattern is None:
            return None

        try:
            content = file_path.read_text(encoding="utf-8")
        except OSError:
            return None

        match = pattern.search(content)
        return match.group("version") if match else None

    def validate_consistency(
        self, versions: dict[str, str]
    ) -> ChangelogValidationResult:
        """Validate all versions are consistent.

        Args:
            versions: Dictionary of file paths to version strings

        Returns:
            Validation result with consistency analysis
        """
        result = ChangelogValidationResult(is_valid=True, score=PERFECT_SCORE)

        if not versions:
            result.add_error("No version information found in any standard locations")
            result.score = NO_SCORE
            return result

        # Check if all versions are the same
        unique_versions = set(versions.values())

        if len(unique_versions) == 1:
            result.version_consistency_score = PERFECT_SCORE
            result.add_suggestion(
                "All version numbers are consistent across project files"
            )
        else:
            result.is_valid = False
            result.version_consistency_score = 0.0
            result.add_error(f"Version inconsistency detected: {dict(versions)}")

            # Provide specific guidance
            most_common_version = max(
                unique_versions, key=lambda v: list(versions.values()).count(v)
            )
            inconsistent_files = [
                file
                for file, version in versions.items()
                if version != most_common_version
            ]

            result.add_suggestion(
                f"Update version in {', '.join(inconsistent_files)} to match {most_common_version}"
            )

        return result


class ChangelogQualityAnalyzer:
    """Analyzes changelog content quality with MIRI-specific requirements."""

    def assess_entry_completeness(
        self, version_entries: list[VersionEntry]
    ) -> QualityMetrics:
        """Assess quality of changelog version entries.

        Args:
            version_entries: List of version entries to analyze

        Returns:
            Quality metrics for the changelog
        """
        if not version_entries:
            return QualityMetrics()

        # Analyze the most recent entry (first in list)
        latest_entry = version_entries[0]

        metrics = QualityMetrics(
            has_date=bool(latest_entry.date),
            has_categorized_changes=bool(latest_entry.changes),
            breaking_changes_documented=latest_entry.has_breaking_changes,
            migration_guidance_provided=latest_entry.migration_guidance,
            miri_upgrade_path_documented=latest_entry.miri_upgrade_notes,
        )

        if latest_entry.changes:
            metrics.change_description_quality = description_quality(
                latest_entry.average_change_length()
            )

        prose = ChangelogProse.joining(latest_entry.all_changes())

        if prose.mentions(Topic.METADATA) and prose.mentions_any(
            Topic.SCHEMA, Topic.FORMAT
        ):
            metrics.metadata_schema_changes = True

        if prose.mentions_any(Topic.AGENT, Topic.AI):
            metrics.agent_compatibility_notes = True

        return metrics

    def check_miri_upgrade_documentation(
        self, changelog_content: str
    ) -> MIRIUpgradeAnalysis:
        """Validate MIRI upgrade path documentation.

        Args:
            changelog_content: Full changelog content

        Returns:
            Analysis of MIRI upgrade documentation
        """
        prose = ChangelogProse.of(changelog_content)

        return MIRIUpgradeAnalysis(
            has_version_migration_guide=prose.mentions(Topic.MIGRATION, Topic.GUIDE),
            metadata_schema_changes_documented=prose.mentions(
                Topic.METADATA, Topic.SCHEMA
            ),
            breaking_api_changes_explained=prose.mentions(Topic.BREAKING, Topic.API),
            agent_compatibility_maintained=prose.mentions(
                Topic.AGENT, Topic.COMPATIBLE
            ),
            upgrade_automation_provided=(
                prose.mentions(Topic.UPGRADE)
                and prose.mentions_any(Topic.SCRIPT, Topic.AUTOMATION)
            ),
        )
