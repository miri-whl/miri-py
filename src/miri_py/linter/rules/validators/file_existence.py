"""File existence validator for rule engine.

Validates that required files exist in packages.
"""

import zipfile
from pathlib import Path
from typing import Any

from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .identity import CheckIdentity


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
                        ValidationIssue(
                            rule_code=config.get("rule_code", "FILE-001"),
                            rule_name=config.get("rule_name", "Missing README File"),
                            category=config.get(
                                "category", RuleCategory.FILE_STRUCTURE
                            ),
                            severity=config.get("severity", RuleSeverity.ERROR),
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
                            ValidationIssue(
                                rule_code=config.get("rule_code", "FILE-002"),
                                rule_name=config.get(
                                    "rule_name", "Missing LICENSE File"
                                ),
                                category=config.get(
                                    "category", RuleCategory.FILE_STRUCTURE
                                ),
                                severity=config.get("severity", RuleSeverity.ERROR),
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
                            ValidationIssue(
                                rule_code=config.get("rule_code", "FILE-003"),
                                rule_name=config.get(
                                    "rule_name", "Missing CHANGELOG File"
                                ),
                                category=config.get(
                                    "category", RuleCategory.FILE_STRUCTURE
                                ),
                                severity=config.get("severity", RuleSeverity.WARNING),
                                message="Package is missing a CHANGELOG file",
                                file_path=str(wheel_path),
                                line_number=None,
                                column_number=None,
                                context={},
                            )
                        )

        except zipfile.BadZipFile:
            issues.append(
                ValidationIssue(
                    rule_code=config.get("rule_code", "FILE-000"),
                    rule_name=config.get("rule_name", "Unreadable wheel archive"),
                    category=config.get("category", RuleCategory.FILE_STRUCTURE),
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
        """Check if README file exists in file list."""
        readme_patterns = ["readme", "README", "Readme"]
        readme_extensions = [".md", ".rst", ".txt", ""]

        for pattern in readme_patterns:
            for ext in readme_extensions:
                for file_name in file_list:
                    if file_name.lower().startswith(pattern.lower() + ext.lower()):
                        return True
        return False

    def _has_license_file(self, file_list: list[str]) -> bool:
        """Check if LICENSE file exists in file list."""
        license_patterns = ["license", "LICENSE", "License", "licence", "LICENCE"]
        license_extensions = [".txt", ".md", ".rst", ""]

        for pattern in license_patterns:
            for ext in license_extensions:
                for file_name in file_list:
                    if file_name.lower().startswith(pattern.lower() + ext.lower()):
                        return True
        return False

    def _has_changelog_file(self, file_list: list[str]) -> bool:
        """Check if CHANGELOG file exists in file list."""
        changelog_patterns = [
            "changelog",
            "CHANGELOG",
            "changes",
            "CHANGES",
            "history",
            "HISTORY",
            "news",
            "NEWS",
        ]
        changelog_extensions = [".md", ".rst", ".txt", ""]

        for pattern in changelog_patterns:
            for ext in changelog_extensions:
                for file_name in file_list:
                    if file_name.lower().startswith(pattern.lower() + ext.lower()):
                        return True
        return False
