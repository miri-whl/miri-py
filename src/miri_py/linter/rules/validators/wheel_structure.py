"""Wheel structure validator for rule engine.

Validates wheel file structure, integrity, and content.
"""

import zipfile
from pathlib import Path
from typing import Any, Dict, List

from ..models import ValidationIssue


class WheelStructureValidator:
    """Validates wheel file structure and content."""

    def __init__(self, config: Dict[str, Any] = None) -> None:
        """Initialize the wheel structure validator.

        Args:
            config: Validator configuration
        """
        self.config = config or {}

    def validate(
        self,
        package_path: Path,
        package_info: Dict[str, Any],
        config: Dict[str, Any] = None,
    ) -> List[ValidationIssue]:
        """Validate wheel file structure.

        Args:
            package_path: Path to wheel file
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        issues = []
        rule_config = {**self.config, **(config or {})}
        check_type = rule_config.get("check_type", "unknown")

        if package_path.suffix != ".whl":
            return issues  # Only validate wheel files

        if check_type == "zip_integrity":
            issues.extend(self._check_zip_integrity(package_path, rule_config))
        elif check_type == "dist_info_directory":
            issues.extend(self._check_dist_info_directory(package_path, rule_config))
        elif check_type == "python_code_present":
            issues.extend(self._check_python_code_present(package_path, rule_config))
        elif check_type == "file_size":
            issues.extend(self._check_file_size(package_path, rule_config))

        return issues

    def _check_zip_integrity(
        self, wheel_path: Path, config: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Check if wheel is a valid ZIP file."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                # Try to read the file list
                file_list = wheel_zip.namelist()
                if not file_list:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "WHL-001"),
                            rule_name=config.get(
                                "rule_name", "Valid Wheel ZIP Structure"
                            ),
                            category=config.get("category", "wheel"),
                            severity=config.get("severity", "critical"),
                            message="Wheel file is empty (no files in ZIP archive)",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={},
                        )
                    )
        except zipfile.BadZipFile:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "WHL-001"),
                    rule_name=config.get("rule_name", "Valid Wheel ZIP Structure"),
                    category=config.get("category", "wheel"),
                    severity=config.get("severity", "critical"),
                    message="Wheel file is not a valid ZIP archive and cannot be read",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )
        except Exception as e:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "WHL-001"),
                    rule_name=config.get("rule_name", "Valid Wheel ZIP Structure"),
                    category=config.get("category", "wheel"),
                    severity=config.get("severity", "critical"),
                    message=f"Failed to read wheel file: {e}",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )

        return issues

    def _check_dist_info_directory(
        self, wheel_path: Path, config: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Check for presence of .dist-info directory."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Look for .dist-info directories
                dist_info_dirs = [f for f in file_list if ".dist-info/" in f]

                if not dist_info_dirs:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "WHL-002"),
                            rule_name=config.get(
                                "rule_name", "Wheel Metadata Directory Present"
                            ),
                            category=config.get("category", "wheel"),
                            severity=config.get("severity", "error"),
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
        self, wheel_path: Path, config: Dict[str, Any]
    ) -> List[ValidationIssue]:
        """Check if wheel contains Python code."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Look for Python files
                python_files = [f for f in file_list if f.endswith(".py")]

                if not python_files:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "WHL-003"),
                            rule_name=config.get(
                                "rule_name", "Wheel Contains Python Code"
                            ),
                            category=config.get("category", "wheel"),
                            severity=config.get("severity", "warning"),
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
        self, wheel_path: Path, config: Dict[str, Any]
    ) -> List[ValidationIssue]:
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
                    category=config.get("category", "wheel"),
                    severity=config.get("severity", "warning"),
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
                    category=config.get("category", "wheel"),
                    severity="info",
                    message=f"Wheel file is large ({file_size_mb:.1f}MB) - consider reviewing contents",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={"size_mb": file_size_mb, "warn_size_mb": warn_size_mb},
                )
            )

        return issues
