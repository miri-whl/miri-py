"""Changelog validation and documentation standards validation for MIRI linter.

This module implements comprehensive changelog validation including:
- Changelog file detection and format validation
- Version consistency across project files
- Content quality assessment with MIRI-specific requirements
- Tool integration support (towncrier, bumpversion)
"""

from pathlib import Path
from typing import Final

from ...constants.mappings import ToolPresence
from ...core.models import AppConfig
from ..models.report import LinterReport
from ..models.results import PackageInfo
from .base import BaseValidator
from .changelog_analysis import (
    ChangelogQualityAnalyzer,
    KeepChangelogValidator,
    VersionConsistencyValidator,
)
from .changelog_models import (
    NO_SCORE,
    PERFECT_SCORE,
    ChangelogFile,
    ChangelogValidationResult,
)
from .changelog_vocabulary import TOOL_SIGNATURES

# The score a changelog must reach to be considered valid. Was a bare
# 50.0 in the expression it gates.
MINIMUM_VALID_SCORE: Final[float] = 50.0


# What each shortcoming costs. Named so the relative weights are visible
# together: a missing changelog and an unparseable one cost the same, and
# both cost six times a missing release date.
PENALTY_NO_CHANGELOG: Final[float] = 30.0

# A wheel's changelog cannot be read yet, so it scores neither pass nor
# fail — see the warning raised alongside it.
SCORE_WHEEL_UNSUPPORTED: Final[float] = 50.0

# How far the overall score may exceed version consistency. A project
# whose versions disagree cannot score well on the strength of its prose.
VERSION_CONSISTENCY_HEADROOM: Final[float] = 20.0


# What a changelog with no suffix is recorded as, and the dot a
# suffix carries.
DEFAULT_CHANGELOG_FORMAT: Final[str] = "txt"
SUFFIX_DOT: Final[str] = "."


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
        contents: dict[str, str] = {}

        return {
            signature.name: any(
                signature.declared_in(
                    _read_once(contents, package_path / filename, filename)
                )
                for filename in signature.config_files
            )
            for signature in TOOL_SIGNATURES
        }


# LinterReport declares `changelog_result: "ChangelogValidationResult"` as a
# forward reference, because importing this module from results.py would be
# circular. The rebuild belongs here, in the module that *defines* the missing
# name: model_rebuild() resolves forward references against the calling
# module's globals, so wherever it runs must have the name in scope. It used to
# run in linter/main.py, which worked only as long as main.py happened to
# import ChangelogValidationResult for something else — moving that method out
# let the import go, and the model stopped building.
LinterReport.model_rebuild()


# Re-exported so the dotted paths callers and tests already use keep
# resolving after the split. `main.py`, `models/report.py`,
# `linting/rule_execution.py` and five test modules import these from
# here.
__all__ = [
    "ChangelogDetector",
    "ChangelogFile",
    "ChangelogValidationResult",
    "ChangelogValidator",
]


def _read_once(cache: dict[str, str], path: Path, key: str) -> str:
    """A config file's text, read at most once per detection pass.

    `pyproject.toml` is named by more than one tool signature, so
    without the cache it is opened once per tool.

    Args:
        cache: What has already been read, keyed by file name.
        path: Where the file is.
        key: Its name, as the cache keys it.

    Returns:
        The text, or an empty string when the file is absent or
        unreadable — either way it declares no tool.
    """
    if key in cache:
        return cache[key]

    try:
        cache[key] = path.read_text()
    except OSError:
        cache[key] = ""

    return cache[key]
