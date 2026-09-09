"""Changelog validation and documentation standards validation for MIRI linter.

This module implements comprehensive changelog validation including:
- Changelog file detection and format validation
- Version consistency across project files
- Content quality assessment with MIRI-specific requirements
- Tool integration support (towncrier, bumpversion)
"""

import re
from pathlib import Path
from typing import Final

from pydantic import BaseModel, Field

from ...constants.mappings import ToolPresence
from ...core.models import AppConfig
from ..models.report import LinterReport
from ..models.results import PackageInfo, ValidationResult
from .base import BaseValidator
from .changelog_vocabulary import TOOL_SIGNATURES, ChangelogProse, Topic

# The score a changelog must reach to be considered valid. Was a bare
# 50.0 in the expression it gates.
MINIMUM_VALID_SCORE: Final[float] = 50.0

# Every layer here starts from a clean sheet and deducts.
PERFECT_SCORE: Final[float] = 100.0
NO_SCORE: Final[float] = 0.0

# What each shortcoming costs. Named so the relative weights are visible
# together: a missing changelog and an unparseable one cost the same, and
# both cost six times a missing release date.
PENALTY_NO_CHANGELOG: Final[float] = 30.0
PENALTY_NO_VERSION_ENTRIES: Final[float] = 30.0
PENALTY_NOT_KEEP_A_CHANGELOG: Final[float] = 10.0
PENALTY_ENTRY_WITHOUT_CHANGES: Final[float] = 10.0
PENALTY_ENTRY_WITHOUT_DATE: Final[float] = 5.0

# A wheel's changelog cannot be read yet, so it scores neither pass nor
# fail — see the warning raised alongside it.
SCORE_WHEEL_UNSUPPORTED: Final[float] = 50.0

# How far the overall score may exceed version consistency. A project
# whose versions disagree cannot score well on the strength of its prose.
VERSION_CONSISTENCY_HEADROOM: Final[float] = 20.0

# Average characters per change entry, and what each band is worth. A
# one-word entry says nothing; a sentence says something.
DESCRIPTION_DETAILED: Final[int] = 50
DESCRIPTION_ADEQUATE: Final[int] = 30
DESCRIPTION_TERSE: Final[int] = 15

QUALITY_DETAILED: Final[float] = 100.0
QUALITY_ADEQUATE: Final[float] = 75.0
QUALITY_TERSE: Final[float] = 50.0
QUALITY_BARE: Final[float] = 25.0

# Markdown prefixes the parser strips. `"### "` opens a section and
# `"- "` opens a change item; both were sliced by a bare index.
SECTION_PREFIX: Final[str] = "### "

# What a changelog with no suffix is recorded as, and the dot a
# suffix carries.
DEFAULT_CHANGELOG_FORMAT: Final[str] = "txt"
SUFFIX_DOT: Final[str] = "."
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


class ChangelogFile(BaseModel):
    """Information about a detected changelog file."""

    path: Path = Field(..., description="Path to the changelog file")
    filename: str = Field(..., description="Filename of the changelog")
    format_type: str = Field(..., description="File format (md, rst, txt)")
    content: str = Field(..., description="Content of the changelog file")
    size_bytes: int = Field(..., description="File size in bytes")

    model_config = {"arbitrary_types_allowed": True}


def description_quality(average_length: float) -> float:
    """What an average change-description length is worth.

    Args:
        average_length: Mean characters per change description.

    Returns:
        The quality score, in percent.
    """
    if average_length > DESCRIPTION_DETAILED:
        return QUALITY_DETAILED
    if average_length > DESCRIPTION_ADEQUATE:
        return QUALITY_ADEQUATE
    if average_length > DESCRIPTION_TERSE:
        return QUALITY_TERSE
    return QUALITY_BARE


class VersionEntry(BaseModel):
    """Information about a changelog version entry."""

    version: str = Field(..., description="Version number")
    date: str | None = Field(None, description="Release date")
    changes: dict[str, list[str]] = Field(
        default_factory=dict, description="Changes by category"
    )
    has_breaking_changes: bool = Field(False, description="Contains breaking changes")
    migration_guidance: bool = Field(False, description="Includes migration guidance")
    miri_upgrade_notes: bool = Field(
        False, description="Contains MIRI upgrade information"
    )

    def all_changes(self) -> list[str]:
        """Every change this entry lists, across its categories.

        Returns:
            The change descriptions, in category order.
        """
        return [change for changes in self.changes.values() for change in changes]

    def average_change_length(self) -> float:
        """Mean characters per change description.

        The caller was summing lengths across a nested comprehension and
        dividing by a `max(total, 1)` guard, which is this entry's own
        arithmetic rather than the assessor's.

        Returns:
            The mean, or zero when the entry lists no changes.
        """
        changes = self.all_changes()
        if not changes:
            return 0.0
        return sum(len(change) for change in changes) / len(changes)


class QualityMetrics(BaseModel):
    """Changelog content quality metrics."""

    has_date: bool = Field(False, description="Version entry has release date")
    has_categorized_changes: bool = Field(
        False, description="Changes are properly categorized"
    )
    change_description_quality: float = Field(
        0.0, description="Quality score of change descriptions (0-100)"
    )
    breaking_changes_documented: bool = Field(
        False, description="Breaking changes are documented"
    )
    migration_guidance_provided: bool = Field(
        False, description="Migration guidance is provided"
    )

    # MIRI-specific requirements
    miri_upgrade_path_documented: bool = Field(
        False, description="MIRI upgrade path is documented"
    )
    metadata_schema_changes: bool = Field(
        False, description="Metadata schema changes noted"
    )
    agent_compatibility_notes: bool = Field(
        False, description="Agent compatibility information provided"
    )


class MIRIUpgradeAnalysis(BaseModel):
    """Analysis of MIRI-specific upgrade documentation."""

    has_version_migration_guide: bool = Field(
        False, description="Has version migration guide"
    )
    metadata_schema_changes_documented: bool = Field(
        False, description="Metadata schema changes documented"
    )
    breaking_api_changes_explained: bool = Field(
        False, description="Breaking API changes explained"
    )
    agent_compatibility_maintained: bool = Field(
        False, description="Agent compatibility maintained"
    )
    upgrade_automation_provided: bool = Field(
        False, description="Upgrade automation provided"
    )


class BreakingChangeIssue(BaseModel):
    """Information about breaking change documentation issues."""

    change_description: str = Field(
        ..., description="Description of the breaking change"
    )
    missing_migration_guide: bool = Field(
        False, description="Missing migration guidance"
    )
    impact_assessment: str = Field("", description="Impact assessment")
    severity: str = Field("medium", description="Issue severity")


class ChangelogValidationResult(ValidationResult):
    """Results from changelog validation."""

    changelog_files: list[ChangelogFile] = Field(
        default_factory=list, description="Found changelog files"
    )
    version_entries: list[VersionEntry] = Field(
        default_factory=list, description="Parsed version entries"
    )
    quality_metrics: QualityMetrics | None = Field(
        None, description="Content quality assessment"
    )
    miri_upgrade_analysis: MIRIUpgradeAnalysis | None = Field(
        None, description="MIRI upgrade analysis"
    )
    breaking_change_issues: list[BreakingChangeIssue] = Field(
        default_factory=list, description="Breaking change issues"
    )
    version_consistency_score: float = Field(
        0.0, description="Version consistency score (0-100)"
    )
    tool_integration_detected: dict[str, bool] = Field(
        default_factory=dict, description="Detected changelog tools"
    )


class ChangelogDetector:
    """Detects and validates changelog files in packages."""

    # A tuple, not a frozenset: these are scanned in order and every
    # match is appended in that order, so which changelog a reader sees
    # first is this sequence's to decide.
    CHANGELOG_PATTERNS: Final[tuple[str, ...]] = (
        "CHANGELOG.md",
        "CHANGELOG.rst",
        "CHANGELOG.txt",
        "HISTORY.md",
        "HISTORY.rst",
        "HISTORY.txt",
        "NEWS.md",
        "NEWS.rst",
        "NEWS.txt",
        "RELEASES.md",
        "RELEASES.rst",
        "CHANGES.md",
        "CHANGES.rst",
    )

    def _read_changelog(self, path: Path) -> ChangelogFile | None:
        """One changelog file, read from disk.

        Both scans below built this record inline, and they disagreed on
        one detail: the first derived the format from the pattern with
        `split(".")[-1]` and the second from `path.suffix`. Same answer
        for every shipped pattern, and two places to change it.

        Args:
            path: The file to read.

        Returns:
            The record, or None when the file cannot be read.
        """
        try:
            content = path.read_text(encoding="utf-8")
            size = path.stat().st_size
        except OSError:
            return None

        return ChangelogFile(
            path=path,
            filename=path.name,
            format_type=(
                path.suffix[len(SUFFIX_DOT) :].lower()
                if path.suffix
                else DEFAULT_CHANGELOG_FORMAT
            ),
            content=content,
            size_bytes=size,
        )

    def find_changelog_files(self, package_path: Path) -> list[ChangelogFile]:
        """Find all potential changelog files in the package.

        Args:
            package_path: Path to the package directory

        Returns:
            List of detected changelog files, exact-name matches first.
        """
        if not package_path.is_dir():
            return []

        found: list[ChangelogFile] = []
        seen: set[Path] = set()

        for pattern in self.CHANGELOG_PATTERNS:
            candidate = package_path / pattern
            if not candidate.exists():
                continue
            entry = self._read_changelog(candidate)
            if entry is None:
                continue
            found.append(entry)
            seen.add(candidate)

        # Names that differ from a pattern only by case. Membership
        # against a prepared set, rather than an `any()` over the
        # patterns inside an `any()` over what was already found.
        known = {pattern.lower() for pattern in self.CHANGELOG_PATTERNS}
        for candidate in package_path.iterdir():
            if not candidate.is_file():
                continue
            if candidate.name.lower() not in known:
                continue
            if candidate in seen:
                continue
            entry = self._read_changelog(candidate)
            if entry is None:
                continue
            found.append(entry)
            seen.add(candidate)

        return found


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


class ChangelogValidator(BaseValidator[ChangelogValidationResult]):
    """MIRI Linter changelog validation implementation."""

    def __init__(self, config: AppConfig) -> None:
        """Initialize the changelog validator.

        Args:
            config: Application configuration
        """
        super().__init__(config)
        self.changelog_detector = ChangelogDetector()
        self.format_validator = KeepChangelogValidator()
        self.version_validator = VersionConsistencyValidator()
        self.quality_analyzer = ChangelogQualityAnalyzer()

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> ChangelogValidationResult:
        """Comprehensive changelog validation.

        Args:
            package_path: Path to the package directory or wheel file
            package_info: Package information

        Returns:
            Complete changelog validation results
        """
        result = ChangelogValidationResult(is_valid=True, score=PERFECT_SCORE)

        # Handle wheel files by extracting them
        if self._is_wheel_file(package_path):
            # For now, skip wheel file extraction - focus on source directories
            result.add_warning(
                "Changelog validation for wheel files not yet implemented"
            )
            result.score = SCORE_WHEEL_UNSUPPORTED
            return result

        if not self._is_source_directory(package_path):
            result.add_error("Package path is not a valid directory")
            result.score = NO_SCORE
            return result

        # 1. Detect changelog files
        changelog_files = self.changelog_detector.find_changelog_files(package_path)
        result.changelog_files = changelog_files

        if not changelog_files:
            result.add_error("No changelog file found (CHANGELOG-001)")
            result.score -= PENALTY_NO_CHANGELOG
        else:
            result.add_suggestion("Changelog file detected")

        # 2. Validate format for primary changelog
        if changelog_files:
            primary_changelog = changelog_files[0]  # Use first found changelog
            format_result = self.format_validator.validate_format(
                primary_changelog.content
            )

            # Merge format validation results
            result.version_entries = format_result.version_entries
            result.absorb(format_result)
            result.score = min(result.score, format_result.score)

            # 3. Assess content quality
            if result.version_entries:
                result.quality_metrics = (
                    self.quality_analyzer.assess_entry_completeness(
                        result.version_entries
                    )
                )
                result.miri_upgrade_analysis = (
                    self.quality_analyzer.check_miri_upgrade_documentation(
                        primary_changelog.content
                    )
                )

        # 4. Check version consistency
        versions = self.version_validator.extract_versions(package_path)
        consistency_result = self.version_validator.validate_consistency(versions)

        result.version_consistency_score = consistency_result.version_consistency_score
        result.absorb(consistency_result)

        # Adjust overall score based on version consistency
        if result.version_consistency_score < PERFECT_SCORE:
            result.score = min(
                result.score,
                result.version_consistency_score + VERSION_CONSISTENCY_HEADROOM,
            )

        # 5. Check for tool integration
        result.tool_integration_detected = self._detect_changelog_tools(package_path)

        # Final validation status
        result.is_valid = (
            result.score >= MINIMUM_VALID_SCORE and not result.has_critical_errors()
        )

        return result

    def _detect_changelog_tools(self, package_path: Path) -> ToolPresence:
        """Which changelog-management tools the project configures.

        Three blocks did this, one per tool, each opening a file and
        searching it — and `pyproject.toml` was opened by all three.
        Which files a tool declares itself in is `TOOL_SIGNATURES`; this
        reads each file once.

        Args:
            package_path: The project root.

        Returns:
            Whether each known tool was detected.
        """
        detected: ToolPresence = {
            signature.name: False for signature in TOOL_SIGNATURES
        }
        contents: dict[str, str] = {}

        for signature in TOOL_SIGNATURES:
            for filename in signature.config_files:
                if filename not in contents:
                    path = package_path / filename
                    if not path.exists():
                        continue
                    try:
                        contents[filename] = path.read_text()
                    except OSError:
                        continue
                if signature.declared_in(contents.get(filename, "")):
                    detected[signature.name] = True
                    break

        return detected


# LinterReport declares `changelog_result: "ChangelogValidationResult"` as a
# forward reference, because importing this module from results.py would be
# circular. The rebuild belongs here, in the module that *defines* the missing
# name: model_rebuild() resolves forward references against the calling
# module's globals, so wherever it runs must have the name in scope. It used to
# run in linter/main.py, which worked only as long as main.py happened to
# import ChangelogValidationResult for something else — moving that method out
# let the import go, and the model stopped building.
LinterReport.model_rebuild()
