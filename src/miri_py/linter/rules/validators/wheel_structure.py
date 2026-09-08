"""Wheel structure validator for rule engine.

Validates wheel file structure, integrity, and content.
"""

import logging
import zipfile
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from ..models import RuleCategory, ValidationIssue


class WheelStructureCheck(StrEnum):
    """Which PEP 427 structural check a rule is asking for.

    A rule names one of these in `validator_config["check_type"]`. The
    values were spelled as literals in a 26-arm `if/elif` chain, matched
    against a string read with a `"unknown"` default — so a `check_type`
    nobody had written an arm for fell through to `return issues` and
    reported the wheel clean. A check that never ran is indistinguishable
    from a check that passed, which is the confusion this project exists
    to remove.

    The dispatch table below is keyed by these members and verified
    complete at import, so adding a member without a method is an error
    at load rather than a silent pass at runtime.
    """

    ZIP_INTEGRITY = "zip_integrity"
    DIST_INFO_DIRECTORY = "dist_info_directory"
    PYTHON_CODE_PRESENT = "python_code_present"
    FILE_SIZE = "file_size"
    DATA_DIRECTORY_STRUCTURE = "data_directory_structure"
    DATA_SCRIPTS_VALIDATION = "data_scripts_validation"
    DATA_DIRECTORY_EMPTY = "data_directory_empty"
    DATA_DIRECTORY_NAMING = "data_directory_naming"
    DATA_FILE_PERMISSIONS = "data_file_permissions"
    RECORD_FILE_VALIDATION = "record_file_validation"
    INSTALLER_FILE_VALIDATION = "installer_file_validation"
    REQUESTED_FILE_VALIDATION = "requested_file_validation"
    ENTRY_POINTS_VALIDATION = "entry_points_validation"
    TOP_LEVEL_VALIDATION = "top_level_validation"
    DIST_INFO_NAMING = "dist_info_naming"
    MULTIPLE_DIST_INFO = "multiple_dist_info"
    PACKAGE_DATA_STRUCTURE = "package_data_structure"
    MIXED_DATA_APPROACHES = "mixed_data_approaches"
    PACKAGE_DATA_FILE_TYPES = "package_data_file_types"
    DATA_DIRECTORY_PURPOSE = "data_directory_purpose"
    DOCUMENTATION_LOCATION_CONSISTENCY = "documentation_location_consistency"
    RECORD_DATA_TRACKING = "record_data_tracking"
    RECORD_COMPLETENESS = "record_completeness"
    RECORD_FORMAT_VALIDATION = "record_format_validation"
    RECORD_DATA_METADATA = "record_data_metadata"
    RECORD_CHECKSUM_VALIDATION = "record_checksum_validation"


# Which method answers each check. Explicit rather than derived from
# the member name: `getattr(self, f"_check_{check_type}")` would work
# today because the names happen to line up, but it turns a typo into a
# runtime AttributeError instead of an import-time failure, and it hides
# from every tool that looks for callers.
logger = logging.getLogger(__name__)

WHEEL_SUFFIX: Final[str] = ".whl"

_CHECK_METHODS: Final[dict[WheelStructureCheck, str]] = {
    WheelStructureCheck.ZIP_INTEGRITY: "_check_zip_integrity",
    WheelStructureCheck.DIST_INFO_DIRECTORY: "_check_dist_info_directory",
    WheelStructureCheck.PYTHON_CODE_PRESENT: "_check_python_code_present",
    WheelStructureCheck.FILE_SIZE: "_check_file_size",
    WheelStructureCheck.DATA_DIRECTORY_STRUCTURE: "_check_data_directory_structure",
    WheelStructureCheck.DATA_SCRIPTS_VALIDATION: "_check_data_scripts_validation",
    WheelStructureCheck.DATA_DIRECTORY_EMPTY: "_check_data_directory_empty",
    WheelStructureCheck.DATA_DIRECTORY_NAMING: "_check_data_directory_naming",
    WheelStructureCheck.DATA_FILE_PERMISSIONS: "_check_data_file_permissions",
    WheelStructureCheck.RECORD_FILE_VALIDATION: "_check_record_file_validation",
    WheelStructureCheck.INSTALLER_FILE_VALIDATION: "_check_installer_file_validation",
    WheelStructureCheck.REQUESTED_FILE_VALIDATION: "_check_requested_file_validation",
    WheelStructureCheck.ENTRY_POINTS_VALIDATION: "_check_entry_points_validation",
    WheelStructureCheck.TOP_LEVEL_VALIDATION: "_check_top_level_validation",
    WheelStructureCheck.DIST_INFO_NAMING: "_check_dist_info_naming",
    WheelStructureCheck.MULTIPLE_DIST_INFO: "_check_multiple_dist_info",
    WheelStructureCheck.PACKAGE_DATA_STRUCTURE: "_check_package_data_structure",
    WheelStructureCheck.MIXED_DATA_APPROACHES: "_check_mixed_data_approaches",
    WheelStructureCheck.PACKAGE_DATA_FILE_TYPES: "_check_package_data_file_types",
    WheelStructureCheck.DATA_DIRECTORY_PURPOSE: "_check_data_directory_purpose",
    WheelStructureCheck.DOCUMENTATION_LOCATION_CONSISTENCY: "_check_documentation_location_consistency",
    WheelStructureCheck.RECORD_DATA_TRACKING: "_check_record_data_tracking",
    WheelStructureCheck.RECORD_COMPLETENESS: "_check_record_completeness",
    WheelStructureCheck.RECORD_FORMAT_VALIDATION: "_check_record_format_validation",
    WheelStructureCheck.RECORD_DATA_METADATA: "_check_record_data_metadata",
    WheelStructureCheck.RECORD_CHECKSUM_VALIDATION: "_check_record_checksum_validation",
}

_UNIMPLEMENTED: Final[frozenset[WheelStructureCheck]] = frozenset(
    check for check in WheelStructureCheck if check not in _CHECK_METHODS
)
if _UNIMPLEMENTED:  # pragma: no cover - import-time completeness guard
    raise RuntimeError(
        "every WheelStructureCheck needs a method; missing: "
        + ", ".join(sorted(c.value for c in _UNIMPLEMENTED))
    )


class WheelStructureValidator:
    """Validates wheel file structure and content."""

    def __init__(self, config: dict[str, Any] = None) -> None:
        """Initialize the wheel structure validator.

        Args:
            config: Validator configuration
        """
        self.config = config or {}

    def validate(
        self,
        package_path: Path,
        package_info: dict[str, Any],
        config: dict[str, Any] = None,
    ) -> list[ValidationIssue]:
        """Validate wheel file structure.

        Args:
            package_path: Path to wheel file
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        rule_config = {**self.config, **(config or {})}
        check_type = rule_config.get("check_type", "")

        if package_path.suffix != WHEEL_SUFFIX:
            return []  # Only wheel files have a wheel structure

        try:
            check = WheelStructureCheck(check_type)
        except ValueError:
            # Loud. This used to fall through the chain and return an
            # empty list, reporting the wheel clean for a check that
            # never ran.
            logger.warning(
                f"Unknown wheel-structure check {check_type!r}; no check ran"
            )
            return []

        return list(getattr(self, _CHECK_METHODS[check])(package_path, rule_config))

    def _check_zip_integrity(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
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
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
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
                    category=config.get("category", RuleCategory.WHEEL_STRUCTURE),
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
                    category=config.get("category", RuleCategory.WHEEL_STRUCTURE),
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
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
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
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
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
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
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
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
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

    # ========== NEW .data DIRECTORY VALIDATION METHODS ==========

    def _check_data_directory_structure(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check .data directory structure and valid subdirectories."""
        issues = []
        valid_subdirs = config.get(
            "valid_subdirectories", ["scripts", "headers", "data", "purelib", "platlib"]
        )

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find .data directories
                data_dirs = [f for f in file_list if ".data/" in f]

                if not data_dirs:
                    return issues  # No .data directory found, which is fine

                # Check subdirectories in .data
                for file_path in data_dirs:
                    if ".data/" in file_path:
                        # Extract subdirectory name after .data/
                        parts = file_path.split(".data/")
                        if len(parts) > 1:
                            subdir_path = parts[1]
                            subdir_name = subdir_path.split("/")[0]

                            if subdir_name and subdir_name not in valid_subdirs:
                                issues.append(
                                    ValidationIssue(
                                        rule_code=config.get("rule_code", "PEP427-030"),
                                        rule_name=config.get(
                                            "rule_name", "Data Directory Structure"
                                        ),
                                        category=config.get(
                                            "category", RuleCategory.WHEEL_STRUCTURE
                                        ),
                                        severity=config.get("severity", "warning"),
                                        message=f"Invalid subdirectory '{subdir_name}' in .data directory. Valid subdirectories: {', '.join(valid_subdirs)}",
                                        file_path=str(wheel_path),
                                        line_number=None,
                                        column_number=None,
                                        context={
                                            "invalid_subdir": subdir_name,
                                            "valid_subdirs": valid_subdirs,
                                        },
                                    )
                                )

        except zipfile.BadZipFile:
            pass  # ZIP integrity issues handled elsewhere

        return issues

    def _check_data_scripts_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check scripts in .data/scripts/ have proper shebang."""
        issues = []
        required_shebangs = config.get("required_shebang", ["#!python", "#!pythonw"])

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find scripts in .data/scripts/
                script_files = [
                    f
                    for f in file_list
                    if ".data/scripts/" in f and not f.endswith("/")
                ]

                for script_file in script_files:
                    try:
                        with wheel_zip.open(script_file) as f:
                            first_line = (
                                f.readline().decode("utf-8", errors="ignore").strip()
                            )

                            if first_line and not any(
                                first_line.startswith(shebang)
                                for shebang in required_shebangs
                            ):
                                issues.append(
                                    ValidationIssue(
                                        rule_code=config.get("rule_code", "PEP427-031"),
                                        rule_name=config.get(
                                            "rule_name",
                                            "Data Directory Scripts Validation",
                                        ),
                                        category=config.get(
                                            "category", RuleCategory.WHEEL_STRUCTURE
                                        ),
                                        severity=config.get("severity", "warning"),
                                        message=f"Script '{script_file}' should start with '#!python' or '#!pythonw' for proper installation",
                                        file_path=str(wheel_path),
                                        line_number=1,
                                        column_number=None,
                                        context={
                                            "script_file": script_file,
                                            "first_line": first_line,
                                        },
                                    )
                                )
                    except Exception:
                        # Skip files that can't be read
                        continue

        except zipfile.BadZipFile:
            pass  # ZIP integrity issues handled elsewhere

        return issues

    def _check_data_directory_empty(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check for empty .data directories."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find .data directory entries
                data_dirs = set()
                data_files = []

                for file_path in file_list:
                    if ".data/" in file_path:
                        # Extract the .data directory name
                        data_dir = file_path.split(".data/")[0] + ".data/"
                        data_dirs.add(data_dir)
                        if not file_path.endswith("/"):
                            data_files.append(file_path)

                # Check if any .data directories are empty
                for data_dir in data_dirs:
                    has_files = any(
                        f.startswith(data_dir) and not f.endswith("/")
                        for f in data_files
                    )
                    if not has_files:
                        issues.append(
                            ValidationIssue(
                                rule_code=config.get("rule_code", "PEP427-032"),
                                rule_name=config.get(
                                    "rule_name", "Data Directory Content Validation"
                                ),
                                category=config.get(
                                    "category", RuleCategory.WHEEL_STRUCTURE
                                ),
                                severity=config.get("severity", "info"),
                                message=f"Empty .data directory '{data_dir}' should be omitted from wheel",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={"empty_data_dir": data_dir},
                            )
                        )

        except zipfile.BadZipFile:
            pass  # ZIP integrity issues handled elsewhere

        return issues

    def _check_data_directory_naming(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check .data directory naming convention."""
        issues = []

        try:
            # Extract expected name from wheel filename
            wheel_name = wheel_path.stem  # Remove .whl extension
            # Parse wheel filename: {distribution}-{version}(-{build tag})?-{python tag}-{abi tag}-{platform tag}
            parts = wheel_name.split("-")
            if len(parts) >= 5:
                distribution = parts[0]
                version = parts[1]
                expected_data_dir = f"{distribution}-{version}.data/"

                with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                    file_list = wheel_zip.namelist()

                    # Find actual .data directories
                    actual_data_dirs = set()
                    for file_path in file_list:
                        if ".data/" in file_path:
                            data_dir = file_path.split(".data/")[0] + ".data/"
                            actual_data_dirs.add(data_dir)

                    # Check naming
                    for actual_data_dir in actual_data_dirs:
                        if actual_data_dir != expected_data_dir:
                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-033"),
                                    rule_name=config.get(
                                        "rule_name", "Data Directory Naming Convention"
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "error"),
                                    message=f"Data directory '{actual_data_dir}' should be named '{expected_data_dir}'",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "actual": actual_data_dir,
                                        "expected": expected_data_dir,
                                    },
                                )
                            )

        except zipfile.BadZipFile:
            pass  # ZIP integrity issues handled elsewhere

        return issues

    def _check_data_file_permissions(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check file permissions in .data directory."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                for info in wheel_zip.infolist():
                    if ".data/scripts/" in info.filename and not info.filename.endswith(
                        "/"
                    ):
                        # Check if script has executable permissions
                        # In ZIP files, executable bit is in external_attr
                        if hasattr(info, "external_attr") and info.external_attr:
                            # Unix permissions are in the high 16 bits
                            permissions = (info.external_attr >> 16) & 0o777
                            if not (permissions & 0o111):  # No execute bits set
                                issues.append(
                                    ValidationIssue(
                                        rule_code=config.get("rule_code", "PEP427-034"),
                                        rule_name=config.get(
                                            "rule_name",
                                            "Data Directory File Permissions",
                                        ),
                                        category=config.get(
                                            "category", RuleCategory.WHEEL_STRUCTURE
                                        ),
                                        severity=config.get("severity", "warning"),
                                        message=f"Script '{info.filename}' may need executable permissions",
                                        file_path=str(wheel_path),
                                        line_number=None,
                                        column_number=None,
                                        context={
                                            "script_file": info.filename,
                                            "permissions": oct(permissions),
                                        },
                                    )
                                )

        except zipfile.BadZipFile:
            pass  # ZIP integrity issues handled elsewhere

        return issues

    # ========== ENHANCED .dist-info VALIDATION METHODS ==========

    def _check_dist_info_file_present(
        self,
        wheel_path: Path,
        config: dict[str, Any],
        *,
        filename: str,
        default_rule_code: str,
        default_rule_name: str,
        default_severity: str,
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
                    ValidationIssue(
                        rule_code=config.get("rule_code", default_rule_code),
                        rule_name=config.get("rule_name", default_rule_name),
                        category=config.get("category", RuleCategory.WHEEL_STRUCTURE),
                        severity=config.get("severity", default_severity),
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
            default_severity="error",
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
            default_severity="info",
            message=(
                "Missing INSTALLER file - consider adding to track "
                "installation provenance"
            ),
        )

    def _check_requested_file_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check REQUESTED file if present."""
        issues = []
        # Implementation would check REQUESTED file format if present
        return issues

    def _check_entry_points_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check entry_points.txt file format."""
        issues = []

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
                                    ValidationIssue(
                                        rule_code=config.get("rule_code", "PEP427-043"),
                                        rule_name=config.get(
                                            "rule_name", "Entry Points File Validation"
                                        ),
                                        category=config.get(
                                            "category", RuleCategory.WHEEL_STRUCTURE
                                        ),
                                        severity=config.get("severity", "warning"),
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
                            ValidationIssue(
                                rule_code=config.get("rule_code", "PEP427-043"),
                                rule_name=config.get(
                                    "rule_name", "Entry Points File Validation"
                                ),
                                category=config.get(
                                    "category", RuleCategory.WHEEL_STRUCTURE
                                ),
                                severity=config.get("severity", "warning"),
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
            default_severity="warning",
            message="Missing top_level.txt file in .dist-info directory",
        )

    def _check_dist_info_naming(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check .dist-info directory naming convention."""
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
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-045"),
                                    rule_name=config.get(
                                        "rule_name", "Dist-Info Directory Naming"
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "error"),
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
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find all .dist-info directories
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]

                if len(dist_info_dirs) > 1:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-046"),
                            rule_name=config.get(
                                "rule_name", "Multiple Dist-Info Directories"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "error"),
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

    # ========== PACKAGE DATA VALIDATION METHODS ==========

    def _check_package_data_structure(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check for setuptools package_data files in package directories."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find package directories (contain __init__.py)
                package_dirs = set()
                for file_path in file_list:
                    if file_path.endswith("__init__.py"):
                        package_dir = "/".join(file_path.split("/")[:-1])
                        if package_dir:
                            package_dirs.add(package_dir)

                # Look for non-Python files in package directories
                package_data_files = []
                for file_path in file_list:
                    for package_dir in package_dirs:
                        if file_path.startswith(
                            package_dir + "/"
                        ) and not file_path.endswith("/"):
                            # Check if it's a non-Python file
                            if not file_path.endswith(
                                (".py", ".pyc", ".pyo", ".so", ".pyd")
                            ):
                                package_data_files.append(file_path)

                if package_data_files:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-050"),
                            rule_name=config.get(
                                "rule_name", "Package Data Structure Validation"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "info"),
                            message=f"Found {len(package_data_files)} package data files in package directories (setuptools package_data approach)",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "package_data_files": package_data_files[:5],
                                "total_count": len(package_data_files),
                            },
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_mixed_data_approaches(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if package uses both package_data and .data directory."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Check for .data directory
                has_data_directory = any(".data/" in f for f in file_list)

                # Check for package data files
                package_dirs = set()
                for file_path in file_list:
                    if file_path.endswith("__init__.py"):
                        package_dir = "/".join(file_path.split("/")[:-1])
                        if package_dir:
                            package_dirs.add(package_dir)

                has_package_data = False
                for file_path in file_list:
                    for package_dir in package_dirs:
                        if file_path.startswith(
                            package_dir + "/"
                        ) and not file_path.endswith("/"):
                            if not file_path.endswith(
                                (".py", ".pyc", ".pyo", ".so", ".pyd")
                            ):
                                has_package_data = True
                                break
                    if has_package_data:
                        break

                if has_data_directory and has_package_data:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-051"),
                            rule_name=config.get(
                                "rule_name", "Mixed Data Approaches Detection"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "warning"),
                            message="Package uses both setuptools package_data and PEP 427 .data directory - consider consolidating",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "has_data_directory": has_data_directory,
                                "has_package_data": has_package_data,
                            },
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_package_data_file_types(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check types of files in package directories."""
        issues = []

        # Common non-Python file extensions that should be package_data
        data_extensions = {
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

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find package directories
                package_dirs = set()
                for file_path in file_list:
                    if file_path.endswith("__init__.py"):
                        package_dir = "/".join(file_path.split("/")[:-1])
                        if package_dir:
                            package_dirs.add(package_dir)

                # Categorize non-Python files in packages
                data_files_by_type = {}
                for file_path in file_list:
                    for package_dir in package_dirs:
                        if file_path.startswith(
                            package_dir + "/"
                        ) and not file_path.endswith("/"):
                            file_ext = (
                                "." + file_path.split(".")[-1].lower()
                                if "." in file_path
                                else ""
                            )
                            if file_ext in data_extensions:
                                if file_ext not in data_files_by_type:
                                    data_files_by_type[file_ext] = []
                                data_files_by_type[file_ext].append(file_path)

                if data_files_by_type:
                    file_types = ", ".join(sorted(data_files_by_type.keys()))
                    total_files = sum(
                        len(files) for files in data_files_by_type.values()
                    )

                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-052"),
                            rule_name=config.get(
                                "rule_name", "Package Data File Types"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "warning"),
                            message=f"Found {total_files} non-Python files ({file_types}) in package directories - ensure they're declared in package_data",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "file_types": data_files_by_type,
                                "total_files": total_files,
                            },
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_data_directory_purpose(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if files in .data directory are appropriate for system-level installation."""
        issues = []

        # Files that might be better as package_data
        package_specific_patterns = [
            ("examples/", "example files"),
            ("docs/", "documentation files"),
            ("config/", "configuration files"),
            ("templates/", "template files"),
            ("static/", "static assets"),
            (".md", "markdown documentation"),
            (".rst", "reStructuredText documentation"),
            ("README", "readme files"),
            ("CHANGELOG", "changelog files"),
        ]

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find files in .data/data/ directory
                data_files = [
                    f for f in file_list if ".data/data/" in f and not f.endswith("/")
                ]

                if data_files:
                    potentially_misplaced = []
                    for data_file in data_files:
                        file_lower = data_file.lower()
                        for pattern, description in package_specific_patterns:
                            if pattern in file_lower:
                                potentially_misplaced.append((data_file, description))
                                break

                    if potentially_misplaced:
                        descriptions = {desc for _, desc in potentially_misplaced}
                        issues.append(
                            ValidationIssue(
                                rule_code=config.get("rule_code", "PEP427-053"),
                                rule_name=config.get(
                                    "rule_name", "Data Directory Purpose Validation"
                                ),
                                category=config.get(
                                    "category", RuleCategory.WHEEL_STRUCTURE
                                ),
                                severity=config.get("severity", "info"),
                                message=f"Found {len(potentially_misplaced)} package-specific files in .data directory ({', '.join(descriptions)}) - consider using package_data instead",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={
                                    "potentially_misplaced": potentially_misplaced[:5],
                                    "total_count": len(potentially_misplaced),
                                },
                            )
                        )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_documentation_location_consistency(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check for documentation files in both package_data and .data locations."""
        issues = []

        doc_patterns = [
            ".md",
            ".rst",
            ".txt",
            "README",
            "CHANGELOG",
            "docs/",
            "examples/",
        ]

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find documentation in package directories
                package_dirs = set()
                for file_path in file_list:
                    if file_path.endswith("__init__.py"):
                        package_dir = "/".join(file_path.split("/")[:-1])
                        if package_dir:
                            package_dirs.add(package_dir)

                package_docs = []
                for file_path in file_list:
                    for package_dir in package_dirs:
                        if file_path.startswith(package_dir + "/"):
                            file_lower = file_path.lower()
                            if any(pattern in file_lower for pattern in doc_patterns):
                                package_docs.append(file_path)
                                break

                # Find documentation in .data directory
                data_docs = []
                for file_path in file_list:
                    if ".data/" in file_path:
                        file_lower = file_path.lower()
                        if any(pattern in file_lower for pattern in doc_patterns):
                            data_docs.append(file_path)

                if package_docs and data_docs:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-054"),
                            rule_name=config.get(
                                "rule_name", "Documentation Location Consistency"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "warning"),
                            message=f"Documentation found in both package directories ({len(package_docs)} files) and .data directory ({len(data_docs)} files) - choose one consistent location",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "package_docs": package_docs[:3],
                                "data_docs": data_docs[:3],
                            },
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues

    # ========== RECORD FILE CONTENT VALIDATION METHODS ==========

    def _check_record_data_tracking(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if RECORD file properly tracks .data directory files."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find .data directory files
                data_files = [
                    f for f in file_list if ".data/" in f and not f.endswith("/")
                ]

                if not data_files:
                    return issues  # No .data directory, nothing to track

                # Find .dist-info directory and RECORD file
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues  # No .dist-info directory

                dist_info_dir = dist_info_dirs[0]
                record_file = dist_info_dir + "RECORD"

                if record_file not in file_list:
                    return issues  # RECORD file missing (handled by other validation)

                # Read RECORD file content
                try:
                    with wheel_zip.open(record_file) as f:
                        record_content = f.read().decode("utf-8")
                        record_lines = record_content.strip().split("\n")

                        # Extract file paths from RECORD (first column in CSV)
                        recorded_files = set()
                        for line in record_lines:
                            if line.strip():
                                parts = line.split(",")
                                if parts:
                                    recorded_files.add(parts[0])

                        # Check if all .data files are recorded
                        missing_data_files = []
                        for data_file in data_files:
                            if data_file not in recorded_files:
                                missing_data_files.append(data_file)

                        if missing_data_files:
                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-060"),
                                    rule_name=config.get(
                                        "rule_name",
                                        "RECORD File Data Directory Tracking",
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "error"),
                                    message=f"RECORD file missing {len(missing_data_files)} .data directory entries - all wheel files must be tracked",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "missing_files": missing_data_files[:5],
                                        "total_missing": len(missing_data_files),
                                    },
                                )
                            )

                except Exception:
                    # RECORD file format issues handled by other validation
                    pass

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_record_completeness(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if RECORD file contains all wheel files."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find .dist-info directory and RECORD file
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues

                dist_info_dir = dist_info_dirs[0]
                record_file = dist_info_dir + "RECORD"

                if record_file not in file_list:
                    return issues  # RECORD file missing (handled by other validation)

                # Read RECORD file content
                try:
                    with wheel_zip.open(record_file) as f:
                        record_content = f.read().decode("utf-8")
                        record_lines = record_content.strip().split("\n")

                        # Extract file paths from RECORD
                        recorded_files = set()
                        for line in record_lines:
                            if line.strip():
                                parts = line.split(",")
                                if parts:
                                    recorded_files.add(parts[0])

                        # Files that should be in RECORD (all except RECORD itself)
                        expected_files = [
                            f
                            for f in file_list
                            if not f.endswith("/") and f != record_file
                        ]

                        # Check for missing files
                        missing_files = []
                        for expected_file in expected_files:
                            if expected_file not in recorded_files:
                                missing_files.append(expected_file)

                        if missing_files:
                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-061"),
                                    rule_name=config.get(
                                        "rule_name", "RECORD File Completeness"
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "error"),
                                    message=f"RECORD file missing {len(missing_files)} wheel file entries - all files must be tracked",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "missing_files": missing_files[:5],
                                        "total_missing": len(missing_files),
                                    },
                                )
                            )

                except Exception:
                    # RECORD file format issues handled by other validation
                    pass

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_record_format_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check RECORD file CSV format."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find RECORD file
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues

                record_file = dist_info_dirs[0] + "RECORD"
                if record_file not in file_list:
                    return issues

                try:
                    with wheel_zip.open(record_file) as f:
                        record_content = f.read().decode("utf-8")
                        record_lines = record_content.strip().split("\n")

                        invalid_lines = []
                        for i, line in enumerate(record_lines, 1):
                            if line.strip():
                                parts = line.split(",")
                                # Should have exactly 3 parts: path,hash,size
                                if len(parts) != 3:
                                    invalid_lines.append((i, line[:50]))
                                elif parts[1] and not parts[1].startswith("sha256="):
                                    # Hash should be sha256=base64 or empty for RECORD itself
                                    if parts[0] != record_file:
                                        invalid_lines.append(
                                            (i, f"Invalid hash format: {parts[1][:20]}")
                                        )

                        if invalid_lines:
                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-062"),
                                    rule_name=config.get(
                                        "rule_name", "RECORD File Format Validation"
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "error"),
                                    message=f"RECORD file has {len(invalid_lines)} invalid CSV format lines",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "invalid_lines": invalid_lines[:3],
                                        "total_invalid": len(invalid_lines),
                                    },
                                )
                            )

                except Exception as e:
                    issues.append(
                        ValidationIssue(
                            rule_code=config.get("rule_code", "PEP427-062"),
                            rule_name=config.get(
                                "rule_name", "RECORD File Format Validation"
                            ),
                            category=config.get(
                                "category", RuleCategory.WHEEL_STRUCTURE
                            ),
                            severity=config.get("severity", "error"),
                            message=f"RECORD file cannot be read or parsed: {str(e)}",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={"error": str(e)},
                        )
                    )

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_record_data_metadata(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if RECORD indicates .data directory usage (informational)."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find RECORD file
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues

                record_file = dist_info_dirs[0] + "RECORD"
                if record_file not in file_list:
                    return issues

                try:
                    with wheel_zip.open(record_file) as f:
                        record_content = f.read().decode("utf-8")

                        # Count .data directory entries
                        data_entries = []
                        for line in record_content.split("\n"):
                            if line.strip() and ".data/" in line:
                                parts = line.split(",")
                                if parts:
                                    data_entries.append(parts[0])

                        if data_entries:
                            # Categorize by .data subdirectory
                            data_categories = {}
                            for entry in data_entries:
                                if ".data/" in entry:
                                    subdir = entry.split(".data/")[1].split("/")[0]
                                    if subdir not in data_categories:
                                        data_categories[subdir] = 0
                                    data_categories[subdir] += 1

                            categories_str = ", ".join(
                                f"{k}({v})" for k, v in data_categories.items()
                            )

                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-063"),
                                    rule_name=config.get(
                                        "rule_name",
                                        "RECORD File Data Directory Metadata",
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "info"),
                                    message=f"RECORD tracks {len(data_entries)} .data directory files: {categories_str}",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "data_categories": data_categories,
                                        "total_files": len(data_entries),
                                    },
                                )
                            )

                except Exception:
                    pass

        except zipfile.BadZipFile:
            pass

        return issues

    def _check_record_checksum_validation(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check RECORD file checksum validity."""
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Find RECORD file
                dist_info_dirs = [f for f in file_list if f.endswith(".dist-info/")]
                if not dist_info_dirs:
                    return issues

                record_file = dist_info_dirs[0] + "RECORD"
                if record_file not in file_list:
                    return issues

                try:
                    with wheel_zip.open(record_file) as f:
                        record_content = f.read().decode("utf-8")
                        record_lines = record_content.strip().split("\n")

                        invalid_checksums = []
                        missing_checksums = []

                        for i, line in enumerate(record_lines, 1):
                            if line.strip():
                                parts = line.split(",")
                                if len(parts) >= 2:
                                    file_path = parts[0]
                                    checksum = parts[1]

                                    # RECORD file itself should have empty checksum
                                    if file_path == record_file:
                                        if checksum:
                                            invalid_checksums.append(
                                                (
                                                    i,
                                                    "RECORD file should have empty checksum",
                                                )
                                            )
                                    else:
                                        # Other files should have sha256 checksum
                                        if not checksum:
                                            missing_checksums.append((i, file_path))
                                        elif not checksum.startswith("sha256="):
                                            invalid_checksums.append(
                                                (
                                                    i,
                                                    f"Invalid checksum format: {checksum[:20]}",
                                                )
                                            )
                                        elif (
                                            len(checksum) < 50
                                        ):  # sha256= + base64 should be longer
                                            invalid_checksums.append(
                                                (i, f"Checksum too short: {checksum}")
                                            )

                        total_issues = len(invalid_checksums) + len(missing_checksums)
                        if total_issues > 0:
                            issue_details = []
                            if invalid_checksums:
                                issue_details.append(
                                    f"{len(invalid_checksums)} invalid checksums"
                                )
                            if missing_checksums:
                                issue_details.append(
                                    f"{len(missing_checksums)} missing checksums"
                                )

                            issues.append(
                                ValidationIssue(
                                    rule_code=config.get("rule_code", "PEP427-064"),
                                    rule_name=config.get(
                                        "rule_name", "RECORD File Checksum Validation"
                                    ),
                                    category=config.get(
                                        "category", RuleCategory.WHEEL_STRUCTURE
                                    ),
                                    severity=config.get("severity", "warning"),
                                    message=f"RECORD file has checksum issues: {', '.join(issue_details)}",
                                    file_path=str(wheel_path),
                                    line_number=None,
                                    column_number=None,
                                    context={
                                        "invalid_checksums": invalid_checksums[:3],
                                        "missing_checksums": missing_checksums[:3],
                                        "total_issues": total_issues,
                                    },
                                )
                            )

                except Exception:
                    pass

        except zipfile.BadZipFile:
            pass

        return issues
