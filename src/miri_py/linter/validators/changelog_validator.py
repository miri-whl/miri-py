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
from ..models.results import LinterReport, PackageInfo, ValidationResult
from .base import BaseValidator

# The score a changelog must reach to be considered valid. Was a bare
# 50.0 in the expression it gates.
MINIMUM_VALID_SCORE: Final[float] = 50.0


class ChangelogFile(BaseModel):
    """Information about a detected changelog file."""

    path: Path = Field(..., description="Path to the changelog file")
    filename: str = Field(..., description="Filename of the changelog")
    format_type: str = Field(..., description="File format (md, rst, txt)")
    content: str = Field(..., description="Content of the changelog file")
    size_bytes: int = Field(..., description="File size in bytes")

    model_config = {"arbitrary_types_allowed": True}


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

    CHANGELOG_PATTERNS = [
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
    ]

    def find_changelog_files(self, package_path: Path) -> list[ChangelogFile]:
        """Find all potential changelog files in the package.

        Args:
            package_path: Path to the package directory

        Returns:
            List of detected changelog files
        """
        changelog_files: list[ChangelogFile] = []

        if not package_path.is_dir():
            return changelog_files

        # Check for changelog files in root directory
        for pattern in self.CHANGELOG_PATTERNS:
            changelog_path = package_path / pattern
            if changelog_path.exists():
                try:
                    content = changelog_path.read_text(encoding="utf-8")
                    changelog_files.append(
                        ChangelogFile(
                            path=changelog_path,
                            filename=pattern,
                            format_type=pattern.split(".")[-1].lower(),
                            content=content,
                            size_bytes=changelog_path.stat().st_size,
                        )
                    )
                except Exception:
                    # Skip files that can't be read
                    continue

        # Also check for case-insensitive matches
        for file_path in package_path.iterdir():
            if file_path.is_file():
                filename_lower = file_path.name.lower()
                if any(
                    pattern.lower() == filename_lower
                    for pattern in self.CHANGELOG_PATTERNS
                ):
                    if not any(cf.path == file_path for cf in changelog_files):
                        try:
                            content = file_path.read_text(encoding="utf-8")
                            changelog_files.append(
                                ChangelogFile(
                                    path=file_path,
                                    filename=file_path.name,
                                    format_type=file_path.suffix[1:].lower()
                                    if file_path.suffix
                                    else "txt",
                                    content=content,
                                    size_bytes=file_path.stat().st_size,
                                )
                            )
                        except Exception:
                            continue

        return changelog_files


class KeepChangelogValidator:
    """Validates changelog follows Keep a Changelog format."""

    REQUIRED_SECTIONS = [
        "Added",
        "Changed",
        "Deprecated",
        "Removed",
        "Fixed",
        "Security",
    ]
    VERSION_PATTERN = r"## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})"

    def validate_format(self, changelog_content: str) -> ChangelogValidationResult:
        """Validate changelog format compliance.

        Args:
            changelog_content: Content of the changelog file

        Returns:
            Validation result with format compliance details
        """
        result = ChangelogValidationResult(is_valid=True, score=100.0)

        # Check for "Keep a Changelog" header
        if "keep a changelog" not in changelog_content.lower():
            result.add_warning(
                "Changelog does not reference 'Keep a Changelog' standard"
            )
            result.score -= 10

        # Parse version entries
        version_entries = self._parse_version_entries(changelog_content)
        result.version_entries = version_entries

        if not version_entries:
            result.add_error("No version entries found in changelog")
            result.score -= 30
        else:
            # Validate version entry format
            for entry in version_entries:
                if not entry.date:
                    result.add_warning(f"Version {entry.version} missing release date")
                    result.score -= 5

                if not entry.changes:
                    result.add_warning(
                        f"Version {entry.version} has no categorized changes"
                    )
                    result.score -= 10

        return result

    def _parse_version_entries(self, content: str) -> list[VersionEntry]:
        """Parse version entries from changelog content.

        Args:
            content: Changelog content

        Returns:
            List of parsed version entries
        """
        entries = []
        lines = content.split("\n")
        current_entry = None
        current_section = None

        for line in lines:
            # Check for version header
            version_match = re.match(self.VERSION_PATTERN, line)
            if version_match:
                if current_entry:
                    entries.append(current_entry)

                current_entry = VersionEntry(
                    version=version_match.group(1), date=version_match.group(2)
                )
                current_section = None
                continue

            # Check for section headers
            if current_entry and line.startswith("### "):
                section_name = line[4:].strip()
                current_section = section_name
                if section_name not in current_entry.changes:
                    current_entry.changes[section_name] = []
                continue

            # Add content to current section
            if current_entry and current_section and line.strip().startswith("- "):
                change_item = line.strip()[2:]
                current_entry.changes[current_section].append(change_item)

                # Check for breaking changes
                if (
                    "breaking" in change_item.lower()
                    or "breaking change" in change_item.lower()
                ):
                    current_entry.has_breaking_changes = True

                # Check for migration guidance
                if (
                    "migration" in change_item.lower()
                    or "upgrade" in change_item.lower()
                ):
                    current_entry.migration_guidance = True

                # Check for MIRI upgrade notes
                if "miri" in change_item.lower() and (
                    "upgrade" in change_item.lower()
                    or "migration" in change_item.lower()
                ):
                    current_entry.miri_upgrade_notes = True

        # Add last entry
        if current_entry:
            entries.append(current_entry)

        return entries


class VersionConsistencyValidator:
    """Validates version consistency across project files."""

    VERSION_LOCATIONS = [
        "pyproject.toml",
        "setup.py",
        "__init__.py",
        "_version.py",
        "CHANGELOG.md",
        "docs/conf.py",
    ]

    def extract_versions(self, package_path: Path) -> dict[str, str]:
        """Extract version strings from all common locations.

        Args:
            package_path: Path to the package directory

        Returns:
            Dictionary mapping file paths to version strings
        """
        versions = {}

        for location in self.VERSION_LOCATIONS:
            file_path = package_path / location
            if file_path.exists():
                try:
                    version = self._extract_version_from_file(file_path)
                    if version:
                        versions[location] = version
                except Exception:
                    continue

        return versions

    def _extract_version_from_file(self, file_path: Path) -> str | None:
        """Extract version string from a specific file.

        Args:
            file_path: Path to the file

        Returns:
            Version string if found, None otherwise
        """
        try:
            content = file_path.read_text(encoding="utf-8")

            if file_path.name == "pyproject.toml":
                # Extract from pyproject.toml: version = "1.0.0"
                match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
                return match.group(1) if match else None

            elif file_path.name == "setup.py":
                # Extract from setup.py: version="1.0.0"
                match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
                return match.group(1) if match else None

            elif file_path.name in ["__init__.py", "_version.py"]:
                # Extract from Python files: __version__ = "1.0.0"
                match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', content)
                return match.group(1) if match else None

            elif file_path.name.endswith(".md"):
                # Extract from changelog: ## [1.0.0] - 2023-01-01
                match = re.search(r"## \[([^\]]+)\]", content)
                return match.group(1) if match else None

            elif file_path.name == "conf.py":
                # Extract from Sphinx conf.py: version = "1.0.0"
                match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
                return match.group(1) if match else None

        except Exception:
            pass

        return None

    def validate_consistency(
        self, versions: dict[str, str]
    ) -> ChangelogValidationResult:
        """Validate all versions are consistent.

        Args:
            versions: Dictionary of file paths to version strings

        Returns:
            Validation result with consistency analysis
        """
        result = ChangelogValidationResult(is_valid=True, score=100.0)

        if not versions:
            result.add_error("No version information found in any standard locations")
            result.score = 0.0
            return result

        # Check if all versions are the same
        unique_versions = set(versions.values())

        if len(unique_versions) == 1:
            result.version_consistency_score = 100.0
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

        # Calculate change description quality
        if latest_entry.changes:
            total_changes = sum(
                len(changes) for changes in latest_entry.changes.values()
            )
            avg_length = sum(
                len(change)
                for changes in latest_entry.changes.values()
                for change in changes
            ) / max(total_changes, 1)

            # Score based on description length and detail
            if avg_length > 50:
                metrics.change_description_quality = 100.0
            elif avg_length > 30:
                metrics.change_description_quality = 75.0
            elif avg_length > 15:
                metrics.change_description_quality = 50.0
            else:
                metrics.change_description_quality = 25.0

        # Check for MIRI-specific content
        all_change_text = " ".join(
            " ".join(changes) for changes in latest_entry.changes.values()
        ).lower()

        if "metadata" in all_change_text and (
            "schema" in all_change_text or "format" in all_change_text
        ):
            metrics.metadata_schema_changes = True

        if "agent" in all_change_text or "ai" in all_change_text:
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
        content_lower = changelog_content.lower()

        return MIRIUpgradeAnalysis(
            has_version_migration_guide="migration" in content_lower
            and "guide" in content_lower,
            metadata_schema_changes_documented="metadata" in content_lower
            and "schema" in content_lower,
            breaking_api_changes_explained="breaking" in content_lower
            and "api" in content_lower,
            agent_compatibility_maintained="agent" in content_lower
            and "compatible" in content_lower,
            upgrade_automation_provided="upgrade" in content_lower
            and ("script" in content_lower or "automation" in content_lower),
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
        result = ChangelogValidationResult(is_valid=True, score=100.0)

        # Handle wheel files by extracting them
        if self._is_wheel_file(package_path):
            # For now, skip wheel file extraction - focus on source directories
            result.add_warning(
                "Changelog validation for wheel files not yet implemented"
            )
            result.score = 50.0
            return result

        if not self._is_source_directory(package_path):
            result.add_error("Package path is not a valid directory")
            result.score = 0.0
            return result

        # 1. Detect changelog files
        changelog_files = self.changelog_detector.find_changelog_files(package_path)
        result.changelog_files = changelog_files

        if not changelog_files:
            result.add_error("No changelog file found (CHANGELOG-001)")
            result.score -= 30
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
        if result.version_consistency_score < 100:
            result.score = min(result.score, result.version_consistency_score + 20)

        # 5. Check for tool integration
        result.tool_integration_detected = self._detect_changelog_tools(package_path)

        # Final validation status
        result.is_valid = (
            result.score >= MINIMUM_VALID_SCORE and not result.has_critical_errors()
        )

        return result

    def _detect_changelog_tools(self, package_path: Path) -> ToolPresence:
        """Detect changelog management tools in the project.

        Args:
            package_path: Path to the package directory

        Returns:
            Dictionary of detected tools
        """
        tools = {"towncrier": False, "bumpversion": False, "setuptools_scm": False}

        # Check for towncrier
        if (package_path / "pyproject.toml").exists():
            try:
                content = (package_path / "pyproject.toml").read_text()
                if "towncrier" in content:
                    tools["towncrier"] = True
            except Exception:
                pass

        # Check for bumpversion
        bumpversion_files = [".bumpversion.cfg", "setup.cfg", "pyproject.toml"]
        for filename in bumpversion_files:
            file_path = package_path / filename
            if file_path.exists():
                try:
                    content = file_path.read_text()
                    if "bumpversion" in content or "bump2version" in content:
                        tools["bumpversion"] = True
                        break
                except Exception:
                    continue

        # Check for setuptools_scm
        if (package_path / "pyproject.toml").exists():
            try:
                content = (package_path / "pyproject.toml").read_text()
                if "setuptools_scm" in content or "setuptools-scm" in content:
                    tools["setuptools_scm"] = True
            except Exception:
                pass

        return tools


# LinterReport declares `changelog_result: "ChangelogValidationResult"` as a
# forward reference, because importing this module from results.py would be
# circular. The rebuild belongs here, in the module that *defines* the missing
# name: model_rebuild() resolves forward references against the calling
# module's globals, so wherever it runs must have the name in scope. It used to
# run in linter/main.py, which worked only as long as main.py happened to
# import ChangelogValidationResult for something else — moving that method out
# let the import go, and the model stopped building.
LinterReport.model_rebuild()
