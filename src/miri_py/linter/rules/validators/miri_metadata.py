"""MIRI metadata validator for rule engine.

Validates MIRI Standard metadata files and compliance.
"""

import json
import zipfile
from pathlib import Path
from typing import Any

from ...wheel_path import names_a_wheel
from ..models import RuleCategory, RuleSeverity, ValidationIssue
from .identity import CheckIdentity


class MiriMetadataValidator:
    """Validates MIRI Standard metadata files and compliance."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize the MIRI metadata validator.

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
        """Validate MIRI metadata in a package.

        Args:
            package_path: Path to package file or directory
            package_info: Package information
            config: Rule-specific configuration

        Returns:
            List of validation issues
        """
        issues = []
        rule_config = {**self.config, **(config or {})}
        # Empty, not "unknown": an absent check_type is absent, and a
        # placeholder word can collide with a real check name.
        check_type = rule_config.get("check_type", "")

        if check_type == "manifest_exists":
            issues.extend(
                self._check_required_file_exists(
                    package_path, rule_config, "sdk-manifest.json"
                )
            )
        elif check_type == "patterns_exists":
            issues.extend(
                self._check_required_file_exists(
                    package_path, rule_config, "usage-patterns.json"
                )
            )
        elif check_type == "migration_guide_exists":
            issues.extend(
                self._check_migration_guide_exists(
                    package_path, package_info, rule_config
                )
            )

        return issues

    def _check_required_file_exists(
        self, package_path: Path, config: dict[str, Any], default_name: str
    ) -> list[ValidationIssue]:
        """Check that a named metadata file is present in the package.

        One implementation for what were two methods differing in a
        single character sequence: the default filename. That is the
        divergent-default shape — the bodies matched, so a fix to one
        would not have reached the other, and only the fallback told them
        apart.

        The default stays a parameter rather than moving into the method,
        so each caller's choice is visible at the call site and an
        accidental difference is impossible while a deliberate one is
        obvious.

        Args:
            package_path: The wheel or directory to inspect.
            config: The rule's validator config; `required_file`
                overrides the default.
            default_name: The file this check is about when the rule does
                not name one.

        Returns:
            The issues raised, empty when the file is present.
        """
        required_file = config.get("required_file", default_name)

        if names_a_wheel(package_path):
            return self._check_file_in_wheel(package_path, required_file, config)
        if package_path.is_dir():
            return self._check_file_in_directory(package_path, required_file, config)
        return []

    def _check_migration_guide_exists(
        self, package_path: Path, package_info: dict[str, Any], config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if migration guide exists for major versions."""
        issues = []

        # Check if migration guide is required based on version
        min_version = config.get("require_for_major_version", "2.0.0")
        package_version = package_info.get("version", "1.0.0")

        try:
            # Parse versions (simplified - just check major version)
            package_major = int(package_version.split(".")[0])
            min_major = int(min_version.split(".")[0])

            if package_major >= min_major:
                required_file = config.get("required_file", "migration-guide.json")

                if names_a_wheel(package_path):
                    issues.extend(
                        self._check_file_in_wheel(package_path, required_file, config)
                    )
                elif package_path.is_dir():
                    issues.extend(
                        self._check_file_in_directory(
                            package_path, required_file, config
                        )
                    )

        except (ValueError, IndexError):
            # If we can't parse version, skip this check
            pass

        return issues

    def _check_file_in_wheel(
        self, wheel_path: Path, filename: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if file exists in wheel archive."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI File Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.ERROR,
        )
        issues = []

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # Look for the file in the wheel
                found = any(f.endswith(filename) or f == filename for f in file_list)

                if not found:
                    issues.append(
                        identity.issue(
                            message=f"Package is missing required MIRI file: {filename}",
                            file_path=str(wheel_path),
                            line_number=None,
                            column_number=None,
                            context={
                                "required_file": filename,
                                "found_files": file_list[:10],
                            },
                        )
                    )
                else:
                    # Validate file content if it exists
                    issues.extend(
                        self._validate_miri_file_content(wheel_zip, filename, config)
                    )

        except zipfile.BadZipFile:
            # Already handled in other validators
            pass

        return issues

    def _check_file_in_directory(
        self, dir_path: Path, filename: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Check if file exists in directory."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI File Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.ERROR,
        )
        issues = []

        # Look for the file in the directory and subdirectories
        found_files = list(dir_path.rglob(filename))

        if not found_files:
            issues.append(
                identity.issue(
                    message=f"Package is missing required MIRI file: {filename}",
                    file_path=str(dir_path),
                    line_number=None,
                    column_number=None,
                    context={"required_file": filename},
                )
            )
        else:
            # Validate file content if it exists
            for file_path in found_files[:1]:  # Check first occurrence
                issues.extend(
                    self._validate_miri_file_content_from_path(file_path, config)
                )

        return issues

    def _validate_miri_file_content(
        self, wheel_zip: zipfile.ZipFile, filename: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate MIRI file content from wheel."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI File Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        try:
            # Find the file in the wheel
            matching_files = [f for f in wheel_zip.namelist() if f.endswith(filename)]

            if matching_files:
                file_content = wheel_zip.read(matching_files[0]).decode("utf-8")
                issues.extend(
                    self._validate_json_content(filename, file_content, config)
                )

        except Exception as e:
            issues.append(
                identity.issue(
                    severity="warning",
                    message=f"Failed to validate {filename} content: {e}",
                    file_path=(
                        str(wheel_zip.filename)
                        if hasattr(wheel_zip, "filename")
                        else "wheel"
                    ),
                    line_number=None,
                    column_number=None,
                    context={"filename": filename},
                )
            )

        return issues

    def _validate_miri_file_content_from_path(
        self, file_path: Path, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate MIRI file content from file path."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI File Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        try:
            content = file_path.read_text(encoding="utf-8")
            issues.extend(self._validate_json_content(file_path.name, content, config))

        except Exception as e:
            issues.append(
                identity.issue(
                    severity="warning",
                    message=f"Failed to validate {file_path.name} content: {e}",
                    file_path=str(file_path),
                    line_number=None,
                    column_number=None,
                    context={"filename": file_path.name},
                )
            )

        return issues

    def _validate_json_content(
        self, filename: str, content: str, config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate JSON content of MIRI files."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI File Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        try:
            # Parse JSON to ensure it's valid
            data = json.loads(content)

            # Basic validation for MIRI files
            if filename == "sdk-manifest.json":
                issues.extend(self._validate_manifest_structure(data, config))
            elif filename == "usage-patterns.json":
                issues.extend(self._validate_patterns_structure(data, config))
            elif filename == "migration-guide.json":
                issues.extend(self._validate_migration_structure(data, config))

        except json.JSONDecodeError as e:
            issues.append(
                identity.issue(
                    severity="error",
                    message=f"{filename} contains invalid JSON: {e}",
                    file_path=filename,
                    line_number=getattr(e, "lineno", None),
                    column_number=getattr(e, "colno", None),
                    context={"filename": filename},
                )
            )

        return issues

    def _validate_manifest_structure(
        self, data: dict[str, Any], config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate sdk-manifest.json structure."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-001",
            name="MIRI Manifest Present",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        # Read the requirement from the vendored schema rather than
        # restating it. This was `["name", "version", "capabilities"]` —
        # none of which sdk-manifest-v1 defines. The schema requires
        # sdk_version, generated_at, miri_version, quick_reference and
        # api_index, so the check reported this project's own conformant
        # manifest as missing a required field, and would have said the
        # same about every conformant manifest in existence.
        for field in _manifest_required_fields():
            if field not in data:
                issues.append(
                    identity.issue(
                        severity="warning",
                        message=f"sdk-manifest.json is missing required field: {field}",
                        file_path="sdk-manifest.json",
                        line_number=None,
                        column_number=None,
                        context={"missing_field": field},
                    )
                )

        return issues

    def _validate_patterns_structure(
        self, data: dict[str, Any], config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate usage-patterns.json structure."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-002",
            name="Usage Patterns Documented",
            category=RuleCategory.MIRI_PATTERNS,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        if "patterns" not in data:
            issues.append(
                identity.issue(
                    severity="warning",
                    message='usage-patterns.json is missing "patterns" field',
                    file_path="usage-patterns.json",
                    line_number=None,
                    column_number=None,
                    context={},
                )
            )

        return issues

    def _validate_migration_structure(
        self, data: dict[str, Any], config: dict[str, Any]
    ) -> list[ValidationIssue]:
        """Validate migration-guide.json structure."""
        identity = CheckIdentity.resolve(
            config,
            code="MIRI-004",
            name="Migration Guide Available",
            category=RuleCategory.MIRI_METADATA,
            severity=RuleSeverity.WARNING,
        )
        issues = []

        required_fields = ["from_version", "to_version", "breaking_changes"]
        for field in required_fields:
            if field not in data:
                issues.append(
                    identity.issue(
                        severity="warning",
                        message=f"migration-guide.json is missing required field: {field}",
                        file_path="migration-guide.json",
                        line_number=None,
                        column_number=None,
                        context={"missing_field": field},
                    )
                )

        return issues


def _manifest_required_fields() -> list[str]:
    """The fields sdk-manifest-v1 marks required.

    Read from the vendored schema so this cannot drift from the standard
    the linter validates against elsewhere. An unreadable schema yields
    an empty list — reporting nothing is the honest failure here, since
    the alternative is inventing a requirement.

    Returns:
        The required field names, or empty when the schema cannot be read.
    """
    from ....core.schema_loader import SchemaLoader

    try:
        schema = SchemaLoader().load_schema("sdk-manifest-v1.json")
    except Exception:
        return []
    if not isinstance(schema, dict):
        return []
    required = schema.get("required")
    return [str(name) for name in required] if isinstance(required, list) else []
