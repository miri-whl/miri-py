"""File existence validator for rule engine.

Validates that required files exist in packages.
"""

import zipfile
from pathlib import Path
from typing import Any, Final

from ....constants.validation import README_EXTENSIONS
from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .identity import CheckIdentity

# The names each required file may go by. Every comparison lowercases
# both sides, so the case variants these lists carried — `["readme",
# "README", "Readme"]` — were three spellings of one name.
README_NAMES: Final[tuple[str, ...]] = ("readme",)
LICENSE_NAMES: Final[tuple[str, ...]] = ("license", "licence")
CHANGELOG_NAMES: Final[tuple[str, ...]] = (
    "changelog",
    "changes",
    "history",
    "news",
)


def _carries(file_list: list[str], names: tuple[str, ...]) -> bool:
    """Whether any file is one of the named files.

    Three methods ran the same triple loop over patterns, extensions and
    file names, differing only in the pattern list.

    Args:
        file_list: Every file in the artifact.
        names: The base names to look for, lowercase.

    Returns:
        True when a file starts with one of the names and any recognised
        extension.
    """
    wanted = {f"{name}{extension}" for name in names for extension in README_EXTENSIONS}
    return any(
        file_name.lower().startswith(candidate)
        for file_name in file_list
        for candidate in wanted
    )


class FileExistenceValidator:
    """Validates the existence of required files in packages."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize the file existence validator.

        Args:
            config: Validator configuration
        """
        self.config = config or {}

    def validate(
        self,
        package_path: Path,
        package_info: dict[str, Any],
        config: dict[str, Any] | None = None,
    ) -> list[ValidationIssue]:
        """Validate file existence in a package.

        Args:
            package_path: Path to package file or directory
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        issues = []

        # Determine file patterns to check based on rule config
        rule_config = {**self.config, **(config or {})}

        # This is a simple implementation - in practice, each rule would
        # specify what files to check via rule configuration
        if names_a_wheel(package_path):
            issues.extend(self._validate_wheel_files(package_path, rule_config))
        elif package_path.is_dir():
            issues.extend(self._validate_directory_files(package_path, rule_config))

        return issues

    def _validate_wheel_files(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate files in a wheel archive.

        Args:
            wheel_path: Path to wheel file
            config: Validation configuration

        Returns:
            List of validation issues
        """
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Check for README files
                if self._should_check_readme(config) and not self._has_readme_file(
                    file_list
                ):
                    issues.append(
                        CheckIdentity.resolve(
                            config,
                            code="FILE-001",
                            name="Missing README File",
                            category=RuleCategory.FILE_STRUCTURE,
                            severity=RuleSeverity.ERROR,
                        ).issue(
                            message="Package is missing a README file",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={},
                        )
                    )

                # Check for LICENSE files
                if self._should_check_license(config):
                    if not self._has_license_file(file_list):
                        issues.append(
                            CheckIdentity.resolve(
                                config,
                                code="FILE-002",
                                name="Missing LICENSE File",
                                category=RuleCategory.FILE_STRUCTURE,
                                severity=RuleSeverity.ERROR,
                            ).issue(
                                message="Package is missing a LICENSE file",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={},
                            )
                        )

                # Check for CHANGELOG files
                if self._should_check_changelog(config):
                    if not self._has_changelog_file(file_list):
                        issues.append(
                            CheckIdentity.resolve(
                                config,
                                code="FILE-003",
                                name="Missing CHANGELOG File",
                                category=RuleCategory.FILE_STRUCTURE,
                                severity=RuleSeverity.WARNING,
                            ).issue(
                                message="Package is missing a CHANGELOG file",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={},
                            )
                        )

        except zipfile.BadZipFile:
            issues.append(
                CheckIdentity.resolve(
                    config,
                    code="FILE-000",
                    name="Unreadable wheel archive",
                    category=RuleCategory.FILE_STRUCTURE,
                    severity=RuleSeverity.CRITICAL,
                ).issue(
                    severity="critical",
                    message="Cannot read wheel file: invalid ZIP format",
                    file_path=str(wheel_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )

        return issues

    def _validate_directory_files(
        self, dir_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate files in a directory.

        Args:
            dir_path: Path to directory
            config: Validation configuration

        Returns:
            List of validation issues
        """
        identity = CheckIdentity.resolve(
            config,
            code="FILE-001",
            name="Missing README File",
            category=RuleCategory.FILE_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        issues = []
        file_list = [f.name for f in dir_path.rglob("*") if f.is_file()]

        # Similar checks as wheel but for directory structure
        if self._should_check_readme(config) and not self._has_readme_file(file_list):
            issues.append(
                identity.issue(
                    message="Package is missing a README file",
                    file_path=str(dir_path),
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )

        return issues

    def _should_check_readme(self, config: dict[str, Any]) -> bool:
        """Check if README validation should be performed."""
        rule_code = config.get("rule_code", "")
        return rule_code == "FILE-001" or "readme" in config.get("check_files", [])

    def _should_check_license(self, config: dict[str, Any]) -> bool:
        """Check if LICENSE validation should be performed."""
        rule_code = config.get("rule_code", "")
        return rule_code == "FILE-002" or "license" in config.get("check_files", [])

    def _should_check_changelog(self, config: dict[str, Any]) -> bool:
        """Check if CHANGELOG validation should be performed."""
        rule_code = config.get("rule_code", "")
        return rule_code == "FILE-003" or "changelog" in config.get("check_files", [])

    def _has_readme_file(self, file_list: list[str]) -> bool:
        """Whether the package carries a README.

        Args:
            file_list: Every file in the artifact.

        Returns:
            True when one of them is a README.
        """
        return _carries(file_list, README_NAMES)

    def _has_license_file(self, file_list: list[str]) -> bool:
        """Whether the package carries a LICENSE.

        Args:
            file_list: Every file in the artifact.

        Returns:
            True when one of them is a licence.
        """
        return _carries(file_list, LICENSE_NAMES)

    def _has_changelog_file(self, file_list: list[str]) -> bool:
        """Whether the package carries a changelog.

        Args:
            file_list: Every file in the artifact.

        Returns:
            True when one of them is a changelog.
        """
        return _carries(file_list, CHANGELOG_NAMES)
