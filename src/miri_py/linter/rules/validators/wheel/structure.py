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
from typing import Any

from ...models import RuleCategory, RuleSeverity, ValidationIssue
from ..identity import CheckIdentity

logger = logging.getLogger(__name__)


class StructureChecks:
    """Shape of the archive itself: is it a zip, does it carry exactly one"""

    def _check_zip_integrity(
        self, wheel_path: Path, config: dict[str, Any]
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
        self, wheel_path: Path, config: dict[str, Any]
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
        self, wheel_path: Path, config: dict[str, Any]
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
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check wheel file size."""
        issues = []

        max_size_mb = config.get("max_size_mb", 100)
        warn_size_mb = config.get("warn_size_mb", 50)

        file_size_bytes = wheel_path.stat().st_size
        file_size_mb = file_size_bytes / (1024 * 1024)

        if file_size_mb > max_size_mb:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "WHL-004"),
                    rule_name=config.get("rule_name", "Reasonable Wheel Size"),
                    category=config.get("category", RuleCategory.WHEEL_STRUCTURE),
                    severity=config.get("severity", RuleSeverity.WARNING),
                    message=f"Wheel file is very large ({file_size_mb:.1f}MB > {max_size_mb}MB) - may contain unnecessary files",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={"size_mb": file_size_mb, "max_size_mb": max_size_mb},
                )
            )
        elif file_size_mb > warn_size_mb:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "WHL-004"),
                    rule_name=config.get("rule_name", "Reasonable Wheel Size"),
                    category=config.get("category", RuleCategory.WHEEL_STRUCTURE),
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
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check .dist-info directory naming convention."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-045",
            name="Dist-Info Directory Naming",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        issues = []

        try:
            # Extract expected name from wheel filename
            wheel_name = wheel_path.stem
            parts = wheel_name.split("-")
            if len(parts) >= 5:
                distribution = parts[0]
                version = parts[1]
                expected_dist_info = f"{distribution}-{version}.dist-info/"

                with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                    file_list = wheel_zip.namelist()

                    # Find actual .dist-info directories
                    actual_dist_info_dirs = [
                        f for f in file_list if f.endswith(".dist-info/")
                    ]

                    for actual_dist_info in actual_dist_info_dirs:
                        if actual_dist_info != expected_dist_info:
                            issues.append(
                                identity.issue(
                                    message=f"Dist-info directory '{actual_dist_info}' should be named '{expected_dist_info}'",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "actual": actual_dist_info,
                                        "expected": expected_dist_info,
                                    },
                                )
                            )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_multiple_dist_info(
        self, wheel_path: Path, config: dict[str, Any]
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
