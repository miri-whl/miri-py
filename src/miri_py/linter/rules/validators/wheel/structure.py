"""Shape of the archive itself: is it a zip, does it carry exactly one

Shape of the archive itself: is it a zip, does it carry exactly one
`.dist-info/`, is there Python in it, is it a sane size.

Split out of a single 1686-line module whose methods reached nesting
depth 11. A mixin rather than a free function per check: every check
takes the same two arguments and returns the same type, and the mixin
keeps that contract visible while letting the validator stay one object
to the dispatch table.
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path
from typing import Final

from ....wheel_filename import WheelFilename
from ...models import RuleCategory, RuleSeverity, ValidationIssue
from ..config import (
    MAX_SIZE_MB,
    WARN_SIZE_MB,
    ValidatorConfig,
)
from ..identity import CheckIdentity
from .archive import WheelArchive

logger = logging.getLogger(__name__)


# Wheel sizes, in megabytes, that fail and that warn.
DEFAULT_MAX_SIZE_MB: Final[int] = 100
DEFAULT_WARN_SIZE_MB: Final[int] = 50


class StructureChecks:
    """Shape of the archive itself: is it a zip, does it carry exactly one"""

    def _check_zip_integrity(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check if wheel is a valid ZIP file."""
        identity = CheckIdentity.resolve(
            config,
            code="WHL-001",
            name="Valid Wheel ZIP Structure",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.CRITICAL,
        )
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                # Try to read the file list
                file_list = wheel_zip.namelist()
                if not file_list:
                    issues.append(
                        identity.issue(
                            message="Wheel file is empty (no files in ZIP archive)",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={},
                        )
                    )
        except zipfile.BadZipFile:
            issues.append(
                identity.issue(
                    message="Wheel file is not a valid ZIP archive and cannot be read",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )
        except Exception as e:
            issues.append(
                identity.issue(
                    message=f"Failed to read wheel file: {e}",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )

        return issues

    def _check_dist_info_directory(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check for presence of .dist-info directory."""
        identity = CheckIdentity.resolve(
            config,
            code="WHL-002",
            name="Wheel Metadata Directory Present",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Look for .dist-info directories
                dist_info_dirs = [f for f in file_list if ".dist-info/" in f]

                if not dist_info_dirs:
                    issues.append(
                        identity.issue(
                            message="Wheel file is missing required .dist-info directory",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "found_files": file_list[:10]
                            },  # Show first 10 files for debugging
                        )
                    )

        except zipfile.BadZipFile:
            # Already handled in zip_integrity check
            pass

        return issues

    def _check_python_code_present(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check if wheel contains Python code."""
        identity = CheckIdentity.resolve(
            config,
            code="WHL-003",
            name="Wheel Contains Python Code",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Look for Python files
                python_files = [f for f in file_list if f.endswith(".py")]

                if not python_files:
                    issues.append(
                        identity.issue(
                            message="Wheel contains no Python code files (.py) - may be a data-only package",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={"total_files": len(file_list)},
                        )
                    )

        except zipfile.BadZipFile:
            # Already handled in zip_integrity check
            pass

        return issues

    def _check_file_size(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check wheel file size."""
        identity = CheckIdentity.resolve(
            config,
            code="WHL-004",
            name="Reasonable Wheel Size",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        max_size_mb = config.number(MAX_SIZE_MB, DEFAULT_MAX_SIZE_MB)
        warn_size_mb = config.number(WARN_SIZE_MB, DEFAULT_WARN_SIZE_MB)

        file_size_bytes = wheel_path.stat().st_size
        file_size_mb = file_size_bytes / (1024 * 1024)

        if file_size_mb > max_size_mb:
            issues.append(
                identity.issue(
                    message=f"Wheel file is very large ({file_size_mb:.1f}MB > {max_size_mb}MB) - may contain unnecessary files",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={"size_mb": file_size_mb, "max_size_mb": max_size_mb},
                )
            )
        elif file_size_mb > warn_size_mb:
            issues.append(
                identity.issue(
                    severity="info",
                    message=f"Wheel file is large ({file_size_mb:.1f}MB) - consider reviewing contents",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={"size_mb": file_size_mb, "warn_size_mb": warn_size_mb},
                )
            )

        return issues

    def _check_dist_info_naming(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check the .dist-info directory is named for the wheel.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One issue per misnamed directory. A filename that is not a
            PEP 427 wheel name yields nothing: the expected directory
            cannot be derived from it, and guessing from too few
            components is what read an interpreter tag as a version.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-045",
            name="Dist-Info Directory Naming",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        filename = WheelFilename.of(wheel_path)
        if filename is None:
            return []

        expected = filename.dist_info_directory()
        archive = WheelArchive.read(wheel_path)

        return [
            identity.issue(
                message=(
                    f"Dist-info directory '{actual}' should be named " f"'{expected}'"
                ),
                file_path=str(wheel_path),
                context={"actual": actual, "expected": expected},
            )
            for actual in archive.dist_info_dirs()
            if actual != expected
        ]

    def _check_multiple_dist_info(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check for multiple .dist-info directories."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-046",
            name="Multiple Dist-Info Directories",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find all .dist-info directories
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]

                if len(dist_info_dirs) > 1:
                    issues.append(
                        identity.issue(
                            message=f"Wheel contains {len(dist_info_dirs)} .dist-info directories, should have exactly one",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "dist_info_dirs": dist_info_dirs,
                                "count": len(dist_info_dirs),
                            },
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues
