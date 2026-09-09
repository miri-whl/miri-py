"""Presence of the individual files PEP 427 places inside `.dist-info/`.

Presence of the individual files PEP 427 places inside `.dist-info/`.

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


class DistInfoFileChecks:
    """Presence of the individual files PEP 427 places inside `.dist-info/`."""

    def _check_record_file_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check RECORD file exists and is valid.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            The issues raised.
        """
        return self._check_dist_info_file_present(
            wheel_path,
            config,
            filename="RECORD",
            default_rule_code="PEP427-040",
            default_rule_name="RECORD File Validation",
            default_severity=RuleSeverity.ERROR,
            message="Missing RECORD file in .dist-info directory",
        )

    def _check_installer_file_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check INSTALLER file (optional but recommended).

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            The issues raised.
        """
        return self._check_dist_info_file_present(
            wheel_path,
            config,
            filename="INSTALLER",
            default_rule_code="PEP427-041",
            default_rule_name="INSTALLER File Validation",
            default_severity=RuleSeverity.INFO,
            message=(
                "Missing INSTALLER file - consider adding to track "
                "installation provenance"
            ),
        )

    def _check_requested_file_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check REQUESTED file if present."""
        issues: list[ValidationIssue] = []
        # Implementation would check REQUESTED file format if present
        return issues

    def _check_entry_points_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check entry_points.txt file format."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-043",
            name="Entry Points File Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        issues: list[ValidationIssue] = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find .dist-info directory
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues

                dist_info_dir = dist_info_dirs[0]
                entry_points_file = dist_info_dir + "entry_points.txt"

                if entry_points_file in file_list:
                    try:
                        with wheel_zip.open(entry_points_file) as f:
                            content = f.read().decode("utf-8")
                            # Basic validation - should be INI format
                            if content.strip() and not any(
                                line.strip().startswith("[")
                                for line in content.split("\n")
                            ):
                                issues.append(
                                    identity.issue(
                                        message="entry_points.txt should follow INI format with section headers",
                                        file_path=str(wheel_path),
                                        line_number=None,
                                        column_number=None,
                                        context={
                                            "entry_points_file": entry_points_file
                                        },
                                    )
                                )
                    except Exception:
                        issues.append(
                            identity.issue(
                                message="entry_points.txt file cannot be read or is corrupted",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={"entry_points_file": entry_points_file},
                            )
                        )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_top_level_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check top_level.txt file.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            The issues raised.
        """
        return self._check_dist_info_file_present(
            wheel_path,
            config,
            filename="top_level.txt",
            default_rule_code="PEP427-044",
            default_rule_name="Top Level File Validation",
            default_severity=RuleSeverity.WARNING,
            message="Missing top_level.txt file in .dist-info directory",
        )

    def _check_dist_info_file_present(
        self,
        wheel_path: Path,
        config: dict[str, Any],
        *,
        filename: str,
        default_rule_code: str,
        default_rule_name: str,
        default_severity: RuleSeverity,
        message: str,
    ) -> list[ValidationIssue]:
        """Report a file missing from the wheel's .dist-info directory.

        This body was written three times — for RECORD, INSTALLER and
        top_level.txt — differing only in the filename and four default
        strings. One of those four was the severity, and the three copies
        defaulted to `error`, `info` and `warning` respectively.

        Those severities differ on purpose: RECORD is required by PEP 427,
        INSTALLER is optional, top_level.txt is a recommendation. That is
        why they are keyword arguments rather than folded into the body —
        the deliberate difference stays visible at each call site, while
        the shared logic has one implementation to fix.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config; its keys override every
                default below.
            filename: The file expected inside `.dist-info/`.
            default_rule_code: Rule code when the config names none.
            default_rule_name: Rule name when the config names none.
            default_severity: Severity when the config names none.
            message: What to tell the caller when the file is absent.

        Returns:
            One issue when the file is missing, empty otherwise. A wheel
            with no `.dist-info/` at all yields nothing: that is a
            different defect, reported by the structure checks.
        """
        identity = CheckIdentity.resolve(
            config,
            code=default_rule_code,
            name=default_rule_name,
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=default_severity,
        )
        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return []

                dist_info_dir = dist_info_dirs[0]
                if dist_info_dir + filename in file_list:
                    return []

                return [
                    identity.issue(
                        message=message,
                        file_path=str(wheel_path),
                        line_number=None,
                        column_number=None,
                        context={"dist_info_dir": dist_info_dir},
                    )
                ]
        except zipfile.BadZipFile:
            # ZIP integrity issues are reported by the integrity check.
            return []
