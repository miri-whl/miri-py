"""PEP 427 wheel structure validation: the vocabulary and the dispatch.

The twenty-six checks themselves live in `wheel/`, one module per family.
This module was 1686 lines with methods reaching nesting depth 11, which
made the dispatch — the only part a reader needs to follow control flow —
impossible to find among the checks.

The checks are mixed in rather than imported as functions so the
validator stays one object to `_CHECK_METHODS`, which names a method on
`self`.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from pathlib import Path
from typing import Final

from ...models.results import PackageInfo
from ..models import ValidationIssue
from .config import (
    CHECK_TYPE,
    ValidatorConfig,
)
from .wheel.data_dir import DataDirectoryChecks
from .wheel.dist_info import DistInfoFileChecks
from .wheel.record import RecordContentChecks
from .wheel.structure import StructureChecks

logger = logging.getLogger(__name__)

WHEEL_SUFFIX: Final[str] = ".whl"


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


class WheelStructureValidator(
    StructureChecks,
    DataDirectoryChecks,
    DistInfoFileChecks,
    RecordContentChecks,
):
    """Runs one named PEP 427 structural check against a wheel."""

    def __init__(self, config: ValidatorConfig | None = None) -> None:
        """Initialize the wheel structure validator.

        Args:
            config: Validator configuration
        """
        self.config = config or ValidatorConfig()

    def validate(
        self,
        package_path: Path,
        package_info: PackageInfo,
        config: ValidatorConfig | None = None,
    ) -> list[ValidationIssue]:
        """Validate wheel file structure.

        Args:
            package_path: Path to wheel file
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        # Was `{**self.config, **(config or {})}`. Validators are
        # cached by class in `RuleExecutor`, so `self.config` holds
        # whichever rule first loaded this class — WHL-004 declares
        # `max_size_mb` and its three siblings do not, and MIRI-004
        # declares `require_for_major_version` where MIRI-001 and
        # 002 do not. The executor already resolves the full config
        # for the rule being run, so the merge could only ever add
        # another rule's keys.
        rule_config = config or self.config
        check_type = rule_config.text(CHECK_TYPE, "")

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
