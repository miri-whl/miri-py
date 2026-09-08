"""The `.data/` tree and its relationship to package data: PEP 427

The `.data/` tree and its relationship to package data: PEP 427
gives `.data/` a fixed set of subdirectory names, and mixing it with
in-package data is a portability trap.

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


class DataDirectoryChecks:
    """The `.data/` tree and its relationship to package data: PEP 427"""

    def _check_data_directory_structure(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check .data directory structure and valid subdirectories."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-030",
            name="Data Directory Structure",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                                    identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-031",
            name="Data Directory Scripts Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                                    identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-032",
            name="Data Directory Content Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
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
                            identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-033",
            name="Data Directory Naming Convention",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.ERROR,
        )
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
                                identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-034",
            name="Data Directory File Permissions",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                                    identity.issue(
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

    def _check_data_directory_purpose(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if files in .data directory are appropriate for system-level installation."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-053",
            name="Data Directory Purpose Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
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
                            identity.issue(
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

    def _check_package_data_structure(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check for setuptools package_data files in package directories."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-050",
            name="Package Data Structure Validation",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.INFO,
        )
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
                        identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-051",
            name="Mixed Data Approaches Detection",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                        identity.issue(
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
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-052",
            name="Package Data File Types",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                        identity.issue(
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

    def _check_documentation_location_consistency(
        self, wheel_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check for documentation files in both package_data and .data locations."""
        identity = CheckIdentity.resolve(
            config,
            code="PEP427-054",
            name="Documentation Location Consistency",
            category=RuleCategory.WHEEL_STRUCTURE,
            severity=RuleSeverity.WARNING,
        )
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
                        identity.issue(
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
