"""What RECORD says, as opposed to whether it exists.

Completeness, row format, checksums, and whether the `.data/` tree is
tracked. Split out of a 1686-line module; these five were its deepest
methods, reaching nesting depth 11.

The depth was never the checks. All five opened the wheel, listed its
members, re-derived the `.dist-info/` directory, built the RECORD path,
opened it and decoded it — four levels of preamble before any check
began, written five times. They ask `WheelArchive` for that now.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Final

from ...models import RuleCategory, RuleSeverity, ValidationIssue
from ..config import ValidatorConfig
from ..identity import CheckIdentity
from .archive import RECORD_NAME, WheelArchive

# A RECORD line is `path,hash,size`; only the first two are read here.
RECORD_FIELD_SEPARATOR: Final[str] = ","
MIN_RECORD_FIELDS: Final[int] = 2

# A well-formed entry is exactly `path,hash,size`.
RECORD_FIELD_COUNT: Final[int] = 3

# The `.data/` directory a wheel may carry, and the archive's
# path separator.
DATA_DIR_MARKER: Final[str] = ".data/"
ARCHIVE_PATH_SEPARATOR: Final[str] = "/"

# PEP 427 requires sha256, written `sha256=<urlsafe-base64>`. Below this
# length the value cannot be a full digest.
CHECKSUM_PREFIX: Final[str] = "sha256="
MIN_CHECKSUM_LENGTH: Final[int] = 50

# How much of a malformed checksum the message quotes.
CHECKSUM_EXCERPT: Final[int] = 20

# How many entries the issue context carries.
MAX_REPORTED_ENTRIES: Final[int] = 3

RECORD_MUST_BE_UNCHECKSUMMED: Final[str] = "RECORD file should have empty checksum"


def _record_entry(line: str) -> tuple[str, str] | None:
    """The path and checksum one RECORD line declares.

    Args:
        line: One line of the RECORD file.

    Returns:
        Its path and checksum, or None for a blank or short line.
    """
    if not line.strip():
        return None
    parts = line.split(RECORD_FIELD_SEPARATOR)
    if len(parts) < MIN_RECORD_FIELDS:
        return None
    return parts[0], parts[1]


def _checksum_problem(checksum: str) -> str:
    """What is wrong with a checksum, if anything.

    Args:
        checksum: The value as the RECORD wrote it.

    Returns:
        A description, or "" when it is well formed.
    """
    if not checksum.startswith(CHECKSUM_PREFIX):
        return f"Invalid checksum format: {checksum[:CHECKSUM_EXCERPT]}"
    if len(checksum) < MIN_CHECKSUM_LENGTH:
        return f"Checksum too short: {checksum}"
    return ""


class RecordContentChecks:
    """The RECORD content checks."""

    def _check_record_data_tracking(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check if RECORD file properly tracks .data directory files."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-060",
            name="RECORD File Data Directory Tracking",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        wheel = WheelArchive.read(wheel_path)
        record_file = wheel.dist_info_file(RECORD_NAME)
        if not record_file or not wheel.has(record_file):
            return []

        file_list = list(wheel.names)
        record_content = wheel.text_of(record_file)
        record_lines = record_content.strip().split("\n")
        issues: list[ValidationIssue] = []

        data_files = [f for f in file_list if ".data/" in f and not f.endswith("/")]

        recorded_files = set()
        for line in record_lines:
            if line.strip():
                parts = line.split(",")
                if parts:
                    recorded_files.add(parts[0])
        missing_data_files = []
        for data_file in data_files:
            if data_file not in recorded_files:
                missing_data_files.append(data_file)
        if missing_data_files:
            issues.append(
                identity.issue(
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

        return issues

    def _check_record_completeness(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check if RECORD file contains all wheel files."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-061",
            name="RECORD File Completeness",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        wheel = WheelArchive.read(wheel_path)
        record_file = wheel.dist_info_file(RECORD_NAME)
        if not record_file or not wheel.has(record_file):
            return []

        file_list = list(wheel.names)
        wheel.dist_info_dir()
        record_content = wheel.text_of(record_file)
        record_lines = record_content.strip().split("\n")
        issues: list[ValidationIssue] = []

        recorded_files = set()
        for line in record_lines:
            if line.strip():
                parts = line.split(",")
                if parts:
                    recorded_files.add(parts[0])
        expected_files = [
            f for f in file_list if not f.endswith("/") and f != record_file
        ]
        missing_files = []
        for expected_file in expected_files:
            if expected_file not in recorded_files:
                missing_files.append(expected_file)
        if missing_files:
            issues.append(
                identity.issue(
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

        return issues

    def _check_record_format_validation(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check RECORD file CSV format."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-062",
            name="RECORD File Format Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
        wheel = WheelArchive.read(wheel_path)
        record_file = wheel.dist_info_file(RECORD_NAME)
        if not record_file or not wheel.has(record_file):
            return []

        invalid = _malformed_record_lines(
            wheel.text_of(record_file).strip().splitlines(), record_file
        )
        if not invalid:
            return []

        return [
            identity.issue(
                message=(f"RECORD file has {len(invalid)} invalid CSV format lines"),
                file_path=str(wheel_path),
                line_number=None,
                column_number=None,
                context={
                    "invalid_lines": invalid[:MAX_REPORTED_ENTRIES],
                    "total_invalid": len(invalid),
                },
            )
        ]

    def _check_record_data_metadata(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Report what RECORD says about the wheel's .data directory.

        Informational: this reports what is there rather than judging it.

        Args:
            wheel_path: The wheel to inspect.
            config: The rule's validator config.

        Returns:
            One finding summarising the .data entries, or none when the
            wheel has no .data directory.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-063",
            name="RECORD File Data Directory Metadata",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
        wheel = WheelArchive.read(wheel_path)
        record_file = wheel.dist_info_file(RECORD_NAME)
        if not record_file or not wheel.has(record_file):
            return []

        # Three statements above this discarded their results:
        # `list(wheel.names)`, `wheel.dist_info_dir()` and
        # `record_content.strip().split("\n")`.
        entries = [
            _record_path(line)
            for line in wheel.text_of(record_file).splitlines()
            if DATA_DIR_MARKER in line
        ]
        if not entries:
            return []

        categories = Counter(
            entry.split(DATA_DIR_MARKER)[1].split(ARCHIVE_PATH_SEPARATOR)[0]
            for entry in entries
            if DATA_DIR_MARKER in entry
        )
        summary = ", ".join(f"{name}({count})" for name, count in categories.items())

        return [
            identity.issue(
                message=(
                    f"RECORD tracks {len(entries)} .data directory files: {summary}"
                ),
                file_path=str(wheel_path),
                line_number=None,
                column_number=None,
                context={
                    "data_categories": dict(categories),
                    "total_files": len(entries),
                },
            )
        ]

    def _check_record_checksum_validation(
        self, wheel_path: Path, config: ValidatorConfig
    ) -> list[ValidationIssue]:
        """Check RECORD file checksum validity.

        Args:
            wheel_path: The wheel to read.
            config: The rule's validator config.

        Returns:
            One issue summarising the checksum problems, or none.
        """
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-064",
            name="RECORD File Checksum Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
        wheel = WheelArchive.read(wheel_path)
        record_file = wheel.dist_info_file(RECORD_NAME)
        if not record_file or not wheel.has(record_file):
            return []

        # `list(wheel.names)` and `wheel.dist_info_dir()` were called
        # here and their results discarded.
        record_lines = wheel.text_of(record_file).strip().split("\n")

        invalid_checksums: list[tuple[int, str]] = []
        missing_checksums: list[tuple[int, str]] = []

        for number, line in enumerate(record_lines, 1):
            entry = _record_entry(line)
            if entry is None:
                continue
            file_path, checksum = entry

            if file_path == record_file:
                # The RECORD lists itself without a checksum, since it
                # cannot contain its own hash.
                if checksum:
                    invalid_checksums.append((number, RECORD_MUST_BE_UNCHECKSUMMED))
                continue

            if not checksum:
                missing_checksums.append((number, file_path))
                continue

            problem = _checksum_problem(checksum)
            if problem:
                invalid_checksums.append((number, problem))

        total_issues = len(invalid_checksums) + len(missing_checksums)
        if total_issues == 0:
            return []

        details = []
        if invalid_checksums:
            details.append(f"{len(invalid_checksums)} invalid checksums")
        if missing_checksums:
            details.append(f"{len(missing_checksums)} missing checksums")

        return [
            identity.issue(
                message=f"RECORD file has checksum issues: {', '.join(details)}",
                file_path=str(wheel_path),
                line_number=None,
                column_number=None,
                context={
                    "invalid_checksums": invalid_checksums[:MAX_REPORTED_ENTRIES],
                    "missing_checksums": missing_checksums[:MAX_REPORTED_ENTRIES],
                    "total_issues": total_issues,
                },
            )
        ]


def _malformed_record_lines(
    lines: list[str], record_file: str
) -> list[tuple[int, str]]:
    """The RECORD lines that are not `path,hash,size`.

    Two dead statements sat above this loop — `list(wheel.names)` and
    `wheel.dist_info_dir()`, both discarded — and the checks themselves
    were three levels of `if` inside a `for` inside the check method.

    Args:
        lines: The file's lines.
        record_file: RECORD's own archive path, which is the one entry
            allowed to carry no checksum.

    Returns:
        One `(line number, excerpt)` per malformed line.
    """
    malformed: list[tuple[int, str]] = []

    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue

        parts = line.split(RECORD_FIELD_SEPARATOR)
        if len(parts) != RECORD_FIELD_COUNT:
            malformed.append((number, line[:MIN_CHECKSUM_LENGTH]))
            continue

        path, checksum = parts[0], parts[1]
        if not checksum or checksum.startswith(CHECKSUM_PREFIX):
            continue
        if path == record_file:
            # RECORD cannot checksum itself.
            continue

        malformed.append(
            (number, f"Invalid hash format: {checksum[:CHECKSUM_EXCERPT]}")
        )

    return malformed


def _record_path(line: str) -> str:
    """The archive path one RECORD line names.

    Args:
        line: One line of the file.

    Returns:
        Its first field, which is the member's path.
    """
    return line.split(RECORD_FIELD_SEPARATOR)[0]
