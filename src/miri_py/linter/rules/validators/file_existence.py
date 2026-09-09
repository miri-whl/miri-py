"""File existence validator for rule engine.

Validates that required files exist in packages.
"""

import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ....constants.validation import README_EXTENSIONS
from ...models.results import PackageInfo
from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .config import (
    CHECK_FILES,
    ValidatorConfig,
)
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


# Which rule asks for which document, and the `check_files` entry that
# asks for the same thing when a rule lists documents by name instead.
# The rule raised when the wheel itself cannot be opened.
RULE_UNREADABLE: Final[str] = "FILE-000"

RULE_README: Final[str] = "FILE-001"
RULE_LICENSE: Final[str] = "FILE-002"
RULE_CHANGELOG: Final[str] = "FILE-003"
RULE_README_KEY: Final[str] = "readme"
RULE_LICENSE_KEY: Final[str] = "license"
RULE_CHANGELOG_KEY: Final[str] = "changelog"


@dataclass(frozen=True)
class RequiredDocument:
    """One document a package is expected to ship.

    The three checks were three near-identical blocks — the same
    `CheckIdentity.resolve` call, the same `.issue(...)` with the same
    five arguments, differing only in the six values below. Two of the
    three also nested the presence test one level deeper than the first
    for no reason.

    Attributes:
        rule_code: The rule that asks for this document.
        request_key: How `check_files` names it, for rules that list
            documents instead of naming a single code.
        check_name: What the finding calls itself.
        severity: How badly the document is missed.
        message: What the finding says.
        filenames: The basenames that count as this document.
    """

    rule_code: str
    request_key: str
    check_name: str
    severity: RuleSeverity
    message: str
    filenames: tuple[str, ...]

    def requested_by(self, config: ValidatorConfig) -> bool:
        """Whether this rule run asks for this document.

        Args:
            config: The rule's configuration.

        Returns:
            True when the rule is this document's own, or lists it.
        """
        return self.rule_code == config.rule_code or self.request_key in config.strings(
            CHECK_FILES, ()
        )

    def carried_by(self, members: list[str]) -> bool:
        """Whether the artifact contains this document.

        Args:
            members: Every file in the artifact.

        Returns:
            True when one of them is this document.
        """
        return _carries(members, self.filenames)

    def issue_for(self, config: ValidatorConfig, path: Path) -> ValidationIssue:
        """The finding raised when this document is absent.

        Args:
            config: The rule's configuration.
            path: The artifact that lacks it.

        Returns:
            The finding.
        """
        return CheckIdentity.resolve(
            config,
            code=self.rule_code,
            name=self.check_name,
            category=RuleCategory.FILE_STRUCTURE,
            severity=self.severity,
        ).issue(
            message=self.message,
            file_path=str(path),
            line_number=None,
            column_number=None,
            context={},
        )


# What a wheel is checked for.
REQUIRED_DOCUMENTS: Final[tuple[RequiredDocument, ...]] = (
    RequiredDocument(
        rule_code=RULE_README,
        request_key=RULE_README_KEY,
        check_name="Missing README File",
        severity=RuleSeverity.ERROR,
        message="Package is missing a README file",
        filenames=README_NAMES,
    ),
    RequiredDocument(
        rule_code=RULE_LICENSE,
        request_key=RULE_LICENSE_KEY,
        check_name="Missing LICENSE File",
        severity=RuleSeverity.ERROR,
        message="Package is missing a LICENSE file",
        filenames=LICENSE_NAMES,
    ),
    RequiredDocument(
        rule_code=RULE_CHANGELOG,
        request_key=RULE_CHANGELOG_KEY,
        check_name="Missing CHANGELOG File",
        severity=RuleSeverity.WARNING,
        message="Package is missing a CHANGELOG file",
        filenames=CHANGELOG_NAMES,
    ),
)


# What a source directory is checked for. See
# `_validate_directory_files` for why this is the shorter list.
DIRECTORY_DOCUMENTS: Final[tuple[RequiredDocument, ...]] = (REQUIRED_DOCUMENTS[0],)


class FileExistenceValidator:
    """Validates the existence of required files in packages."""

    def __init__(self, config: ValidatorConfig | None = None) -> None:
        """Initialize the file existence validator.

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
        # Was `{**self.config, **(config or {})}`. Validators are
        # cached by class in `RuleExecutor`, so `self.config` holds
        # whichever rule first loaded this class — WHL-004 declares
        # `max_size_mb` and its three siblings do not, and MIRI-004
        # declares `require_for_major_version` where MIRI-001 and
        # 002 do not. The executor already resolves the full config
        # for the rule being run, so the merge could only ever add
        # another rule's keys.
        rule_config = config or self.config

        # This is a simple implementation - in practice, each rule would
        # specify what files to check via rule configuration
        if names_a_wheel(package_path):
            issues.extend(self._validate_wheel_files(package_path, rule_config))
        elif package_path.is_dir():
            issues.extend(self._validate_directory_files(package_path, rule_config))

        return issues

    def _validate_wheel_files(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Validate files in a wheel archive.

        Args:
            wheel_path: Path to wheel file
            config: Validation configuration

        Returns:
            List of validation issues
        """
        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                members = wheel_zip.namelist()
        except zipfile.BadZipFile:
            return [
                CheckIdentity.resolve(
                    config,
                    code=RULE_UNREADABLE,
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
            ]

        return [
            document.issue_for(config, wheel_path)
            for document in REQUIRED_DOCUMENTS
            if document.requested_by(config) and not document.carried_by(members)
        ]

    def _validate_directory_files(
        self, dir_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Validate files in a directory.

        Args:
            dir_path: Path to directory
            config: Validation configuration

        Returns:
            List of validation issues
        """
        members = [entry.name for entry in dir_path.rglob("*") if entry.is_file()]

        # Only README. The comment here read "Similar checks as wheel
        # but for directory structure", but LICENSE and CHANGELOG were
        # never checked for a source tree — a project missing a LICENSE
        # is reported when it is a wheel and not when it is a checkout.
        # Preserved rather than corrected: checking all three here would
        # start raising findings that do not fire today.
        return [
            document.issue_for(config, dir_path)
            for document in DIRECTORY_DOCUMENTS
            if document.requested_by(config) and not document.carried_by(members)
        ]

    def _should_check_readme(self, config: ValidatorConfig) -> bool:
        """Check if README validation should be performed."""
        return config.rule_code == RULE_README or RULE_README_KEY in config.strings(
            CHECK_FILES, ()
        )

    def _should_check_license(self, config: ValidatorConfig) -> bool:
        """Check if LICENSE validation should be performed."""
        return config.rule_code == RULE_LICENSE or RULE_LICENSE_KEY in config.strings(
            CHECK_FILES, ()
        )

    def _should_check_changelog(self, config: ValidatorConfig) -> bool:
        """Check if CHANGELOG validation should be performed."""
        return (
            config.rule_code == RULE_CHANGELOG
            or RULE_CHANGELOG_KEY in config.strings(CHECK_FILES, ())
        )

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
