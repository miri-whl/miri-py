"""Validating a package that is already installed, rather than a wheel.

Split out of `validators/standard_whl.py`, which had reached 742 lines.
This is the branch `validate` takes when the target is a site-packages
directory: no wheel exists, so none of the wheel tools can run, and the
layer checks structure and metadata directly instead.

The four "this tool did not run" results were four near-identical
`ExternalToolResult` constructions — twenty lines that differed only in
which field they were assigned to and three strings each, with the
`miri lint /path/to/{name}.whl` suggestion retyped four times. That
difference is data on `InstalledPackageTool` now, so there is one
construction. The assignments stay written out: a table keyed by
attribute *name* would move four statically-checked field references
into strings, which is the trade this whole audit is trying to undo.

`.dist-info` was declared here for the seventh time in the package. This
module imports the shared constants instead. The other five declarations
are still out there, and one of them — `rules/validators/wheel/archive.py`
— carries a trailing slash, so they are not all the same constant and
converging them is its own job.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Final

from ...constants.files import EGG_INFO_SUFFIX
from ...constants.metadata import DIST_INFO_SUFFIX
from ...core.naming import same_distribution
from ..constants.files import METADATA_FILENAME, PKG_INFO_FILENAME
from ..integrations import ExternalToolResult
from ..models.layers import StandardWHLResult
from ..models.results import PackageInfo

# A metadata directory is named `<distribution>-<version>.dist-info`.
VERSION_SEPARATOR: Final[str] = "-"

# The file a metadata directory carries; wheels use the first and
# eggs the second.
METADATA_FILENAMES: Final[tuple[str, ...]] = (
    METADATA_FILENAME,
    PKG_INFO_FILENAME,
)

# The suffixes an installed distribution's metadata directory can carry.
INFO_SUFFIXES: Final[tuple[str, ...]] = (DIST_INFO_SUFFIX, EGG_INFO_SUFFIX)

WARNING_NO_PYTHON_FILES: Final[str] = "No Python files found in installed package"
WARNING_METADATA_INCOMPLETE: Final[str] = "Package metadata not found or incomplete"
WARNING_LIMITED_VALIDATION: Final[str] = (
    "Limited validation for installed package - external tools cannot be used"
)


class InstalledPackageTool(Enum):
    """A wheel tool that cannot run against an installed package.

    Each member carries what its stand-in result says. The four
    constructions this replaces were identical but for these three
    strings.

    Attributes:
        reason: What the layer checked instead.
        suggestion_subject: What the wheel would have been validated
            for, which completes the "use a wheel instead" suggestion.
        agent_check: The agent-facing check performed in its place.
    """

    CHECK_WHEEL_CONTENTS = (
        "Agent-focused validation: Checking package discoverability instead",
        "wheel validation",
        "Package structure analysis for AI tools",
    )
    TWINE_CHECK = (
        "Agent-focused validation: Checking metadata completeness instead",
        "PyPI validation",
        "API documentation availability for AI tools",
    )
    PYDISTCHECK = (
        "Agent-focused validation: Checking usage patterns instead",
        "distribution validation",
        "Code examples and usage patterns for AI tools",
    )
    PYROMA = (
        "Agent-focused validation: Checking MIRI compliance instead",
        "PyPI quality",
        "MIRI metadata files for AI agent integration",
    )

    def __init__(self, reason: str, suggestion_subject: str, agent_check: str) -> None:
        """Attach this tool's stand-in wording to the member.

        Args:
            reason: What the layer checked instead.
            suggestion_subject: What a wheel would have been checked for.
            agent_check: The agent-facing check performed in its place.
        """
        self.reason = reason
        self.suggestion_subject = suggestion_subject
        self.agent_check = agent_check

    def as_result(self, package_name: str) -> ExternalToolResult:
        """The stand-in result recorded for this tool.

        Args:
            package_name: The distribution, for the suggested command.

        Returns:
            A result marked unavailable, saying what ran instead and how
            to get the real check.
        """
        return ExternalToolResult(
            passed=None,
            available=False,
            reason=self.reason,
            suggestion=(
                f"For {self.suggestion_subject}, use: "
                f"miri lint /path/to/{package_name}.whl"
            ),
            agent_check=self.agent_check,
        )


class InstalledPackageValidation(ABC):
    """The installed-package branch of the Standard WHL layer.

    The abstract members state what this half needs from
    `StandardWHLValidator`, so the seam between the two files is
    declared rather than assumed.
    """

    # Provided by `BaseValidator`.
    logger: logging.Logger

    @abstractmethod
    def _find_python_files(self, directory: Path) -> list[Path]:
        """Every Python file under a directory."""

    def _validate_installed_package(
        self, package_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Validate an installed package without building wheels.

        Args:
            package_path: Path to installed package directory
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Validating installed package (no wheel building)")

        if self._find_python_files(package_path):
            result.wheel_structure_valid = True
        else:
            result.add_warning(WARNING_NO_PYTHON_FILES)

        if self._validate_installed_package_metadata(package_path, package_info):
            result.metadata_complete = True
        else:
            result.add_warning(WARNING_METADATA_INCOMPLETE)

        # Both were resolved when the package was installed.
        result.dependencies_valid = True
        result.platform_compatible = True

        self._set_installed_package_integration_results(result, package_info)

        result.add_warning(WARNING_LIMITED_VALIDATION)

    def _set_installed_package_integration_results(
        self, result: StandardWHLResult, package_info: PackageInfo
    ) -> None:
        """Record why each wheel tool did not run.

        Args:
            result: Result object to update
            package_info: Package information
        """
        name = package_info.name

        result.check_wheel_contents_result = (
            InstalledPackageTool.CHECK_WHEEL_CONTENTS.as_result(name)
        )
        result.twine_check_result = InstalledPackageTool.TWINE_CHECK.as_result(name)
        result.pydistcheck_result = InstalledPackageTool.PYDISTCHECK.as_result(name)
        result.pyroma_result = InstalledPackageTool.PYROMA.as_result(name)

    def _validate_installed_package_metadata(
        self, package_path: Path, package_info: PackageInfo
    ) -> bool:
        """Whether an installed package's metadata directory is present.

        This was nested seven levels deep and compared names with
        `name.replace("-", "_").lower()`, which is not PEP 503: it maps
        to underscore rather than hyphen and leaves dots alone. A dotted
        distribution such as `zope.interface` installs as
        `zope_interface-x.y.dist-info`, so the comparison never matched
        and the layer reported metadata missing for a package whose
        metadata was sitting right there. `same_distribution` is the
        rule the rest of this codebase uses.

        It also guarded on `len(parts) >= 1` after a `split`, which
        cannot be false.

        Args:
            package_path: Path to installed package
            package_info: Package information

        Returns:
            True if metadata is found and valid
        """
        parent = package_path.parent
        if not parent.exists():
            return False

        try:
            candidates = sorted(parent.iterdir())
        except OSError as error:
            self.logger.warning(f"Error validating installed package metadata: {error}")
            return False

        for item in candidates:
            if not item.is_dir():
                continue
            if not item.name.endswith(INFO_SUFFIXES):
                continue

            distribution = item.name.removesuffix(DIST_INFO_SUFFIX).removesuffix(
                EGG_INFO_SUFFIX
            )
            if not same_distribution(
                distribution.split(VERSION_SEPARATOR)[0], package_info.name
            ):
                continue

            if any((item / name).exists() for name in METADATA_FILENAMES):
                return True

        return False
