"""Unit tests for MiriMetadataValidator."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, Mock, patch

import pytest

from miri_py.linter.models.results import PackageInfo
from miri_py.linter.rules.models import ValidationIssue
from miri_py.linter.rules.validators.config import ValidatorConfig
from miri_py.linter.rules.validators.miri_metadata import MiriMetadataValidator


def _package_info(name: str = "test", version: str = "1.0.0") -> PackageInfo:
    """A minimal package description for a validator under test.

    `PackageInfo` requires a path, a type and a size, which the
    `{"name": ..., "version": ...}` dicts these tests passed did not
    carry — the validators only ever read `version`, so nothing noticed.

    Args:
        name: The distribution name.
        version: Its version.

    Returns:
        The package description.
    """
    return PackageInfo(
        name=name,
        version=version,
        path=Path("/tmp") / name,
        package_type="wheel",
        size_bytes=0,
        created_at=None,
    )


class TestMiriMetadataValidator:
    """Test suite for MiriMetadataValidator class."""

    @pytest.fixture
    def validator(self) -> MiriMetadataValidator:
        """Create a MiriMetadataValidator instance."""
        return MiriMetadataValidator()

    @pytest.fixture
    def config_manifest(self) -> ValidatorConfig:
        """Configuration for manifest check."""
        return ValidatorConfig.model_validate(
    {
                "check_type": "manifest_exists",
                "required_file": "sdk-manifest.json",
                "rule_code": "MIRI-001",
                "rule_name": "MIRI Manifest Present",
                "category": "miri-metadata",
                "severity": "error",
            }
        )

    @pytest.fixture
    def config_patterns(self) -> ValidatorConfig:
        """Configuration for patterns check."""
        return ValidatorConfig.model_validate(
    {
                "check_type": "patterns_exists",
                "required_file": "usage-patterns.json",
                "rule_code": "MIRI-002",
                "rule_name": "Usage Patterns Documented",
                "category": "miri-patterns",
                "severity": "warning",
            }
        )

    @pytest.fixture
    def config_migration(self) -> ValidatorConfig:
        """Configuration for migration guide check."""
        return ValidatorConfig.model_validate(
    {
                "check_type": "migration_guide_exists",
                "required_file": "migration-guide.json",
                "require_for_major_version": "2.0.0",
                "rule_code": "MIRI-004",
                "rule_name": "Migration Guide Available",
                "category": "miri-metadata",
                "severity": "info",
            }
        )

    @pytest.fixture
    def sample_manifest_data(self) -> dict[str, Any]:
        """A manifest that satisfies sdk-manifest-v1.

        This used to be `name`/`version`/`capabilities`/`api_surface` —
        fields the schema does not define — because the validator checked
        for them. "A valid manifest produces no issues" only means
        something if the manifest is actually valid, so the fixture now
        carries what the vendored schema requires.

        Returns:
            The manifest.
        """
        return {
            "sdk_version": "1.0.0",
            "generated_at": "2026-01-01T00:00:00Z",
            "miri_version": "0.2.0",
            "quick_reference": {
                "install": "pip install test-package",
                "import": "import test_package",
            },
            "api_index": {
                "DataProcessor": {
                    "type": "class",
                    "purpose": "Processes data.",
                },
            },
        }

    @pytest.fixture
    def sample_patterns_data(self) -> dict[str, Any]:
        """Sample usage patterns data."""
        return {
            "patterns": [
                {
                    "name": "Basic Usage",
                    "description": "Simple data processing",
                    "code": "processor = DataProcessor()\nresult = processor.process(data)",
                }
            ]
        }

    @pytest.fixture
    def mock_wheel_file(self, tmp_path: Path) -> Path:
        """Create a mock wheel file for testing."""
        wheel_file = tmp_path / "test_package-1.0.0-py3-none-any.whl"
        wheel_file.touch()
        return wheel_file

    def test_validate_unknown_check_type(
        self, validator: MiriMetadataValidator, mock_wheel_file: Path
    ) -> None:
        """Test validation with unknown check type."""
        config = ValidatorConfig.model_validate(
    {
                "check_type": "unknown_check",
                "rule_code": "TEST-001",
                "rule_name": "Unknown Check",
                "category": "miri-metadata",
                "severity": "error",
            }
        )

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config)

        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_manifest_exists_in_wheel(
        self,
        mock_zipfile: Mock,
        validator: MiriMetadataValidator,
        mock_wheel_file: Path,
        config_manifest: ValidatorConfig,
        sample_manifest_data: dict[str, Any],
    ) -> None:
        """Test manifest check with manifest present in wheel."""
        # Mock ZIP with manifest file
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "sdk-manifest.json",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zip.read.return_value = json.dumps(sample_manifest_data).encode("utf-8")
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config_manifest)

        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_manifest_missing_in_wheel(
        self,
        mock_zipfile: Mock,
        validator: MiriMetadataValidator,
        mock_wheel_file: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test manifest check with manifest missing in wheel."""
        # Mock ZIP without manifest file
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config_manifest)

        assert len(issues) == 1
        assert issues[0].rule_code == "MIRI-001"
        assert issues[0].severity == "error"
        assert "missing required MIRI file" in issues[0].message
        assert "sdk-manifest.json" in issues[0].message

    def test_manifest_exists_in_directory(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_manifest: ValidatorConfig,
        sample_manifest_data: dict[str, Any],
    ) -> None:
        """Test manifest check with manifest present in directory."""
        # Create manifest file in directory
        manifest_file = tmp_path / "sdk-manifest.json"
        manifest_file.write_text(json.dumps(sample_manifest_data, indent=2))

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(tmp_path, package_info, config_manifest)

        assert len(issues) == 0

    def test_manifest_missing_in_directory(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test manifest check with manifest missing in directory."""
        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(tmp_path, package_info, config_manifest)

        assert len(issues) == 1
        assert issues[0].rule_code == "MIRI-001"
        assert issues[0].severity == "error"
        assert "missing required MIRI file" in issues[0].message

    def test_migration_guide_required_for_major_version(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_migration: ValidatorConfig,
    ) -> None:
        """Test migration guide check for major version 2.0+."""
        package_info = _package_info("test", "2.1.0")  # Major version 2
        issues = validator.validate(tmp_path, package_info, config_migration)

        assert len(issues) == 1
        assert issues[0].rule_code == "MIRI-004"
        assert "migration-guide.json" in issues[0].message

    def test_migration_guide_not_required_for_minor_version(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_migration: ValidatorConfig,
    ) -> None:
        """Test migration guide check for version < 2.0."""
        package_info = _package_info("test", "1.5.0")  # Major version 1
        issues = validator.validate(tmp_path, package_info, config_migration)

        assert len(issues) == 0

    def test_migration_guide_invalid_version_format(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_migration: ValidatorConfig,
    ) -> None:
        """Test migration guide check with invalid version format."""
        package_info = _package_info("test", "invalid.version")
        issues = validator.validate(tmp_path, package_info, config_migration)

        # Should skip check for invalid version format
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_manifest_validation_invalid_json(
        self,
        mock_zipfile: Mock,
        validator: MiriMetadataValidator,
        mock_wheel_file: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test manifest validation with invalid JSON."""
        # Mock ZIP with invalid JSON manifest
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = ["sdk-manifest.json"]
        mock_zip.read.return_value = b"invalid json content"
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config_manifest)

        assert len(issues) == 1
        assert issues[0].severity == "error"
        assert "invalid JSON" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_manifest_validation_missing_fields(
        self,
        mock_zipfile: Mock,
        validator: MiriMetadataValidator,
        mock_wheel_file: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test manifest validation with missing required fields."""
        # Mock ZIP with incomplete manifest
        incomplete_manifest = {"name": "test"}  # Missing version and capabilities
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = ["sdk-manifest.json"]
        mock_zip.read.return_value = json.dumps(incomplete_manifest).encode("utf-8")
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config_manifest)

        # Should have warnings for missing fields
        warning_issues = [issue for issue in issues if issue.severity == "warning"]
        assert len(warning_issues) >= 1  # At least one missing field warning

    def test_patterns_validation_missing_patterns_field(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_patterns: ValidatorConfig,
    ) -> None:
        """Test patterns validation with missing patterns field."""
        # Create patterns file without patterns field
        patterns_data = {"other_field": "value"}
        patterns_file = tmp_path / "usage-patterns.json"
        patterns_file.write_text(json.dumps(patterns_data, indent=2))

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(tmp_path, package_info, config_patterns)

        warning_issues = [issue for issue in issues if issue.severity == "warning"]
        assert len(warning_issues) >= 1
        assert any("patterns" in issue.message for issue in warning_issues)

    def test_migration_validation_missing_fields(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_migration: ValidatorConfig,
    ) -> None:
        """Test migration guide validation with missing required fields."""
        # Create migration guide without required fields
        migration_data = {"other_field": "value"}
        migration_file = tmp_path / "migration-guide.json"
        migration_file.write_text(json.dumps(migration_data, indent=2))

        package_info = _package_info("test", "2.0.0")
        issues = validator.validate(tmp_path, package_info, config_migration)

        # Should have warnings for missing required fields
        warning_issues = [issue for issue in issues if issue.severity == "warning"]
        assert len(warning_issues) >= 1

    @patch("zipfile.ZipFile")
    def test_validation_with_read_error(
        self,
        mock_zipfile: Mock,
        validator: MiriMetadataValidator,
        mock_wheel_file: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test validation handling file read errors."""
        # Mock ZIP file read error
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = ["sdk-manifest.json"]
        mock_zip.read.side_effect = Exception("Read error")
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(mock_wheel_file, package_info, config_manifest)

        assert len(issues) == 1
        assert issues[0].severity == "warning"
        assert "Failed to validate" in issues[0].message

    def test_validation_issue_structure(
        self,
        validator: MiriMetadataValidator,
        tmp_path: Path,
        config_manifest: ValidatorConfig,
    ) -> None:
        """Test that ValidationIssue objects have correct structure."""
        package_info = _package_info("test", "1.0.0")
        issues = validator.validate(tmp_path, package_info, config_manifest)

        assert len(issues) == 1
        issue = issues[0]

        # Check all required fields are present
        assert isinstance(issue, ValidationIssue)
        assert issue.rule_code == "MIRI-001"
        assert issue.rule_name == "MIRI Manifest Present"
        assert issue.category == "miri-metadata"
        assert issue.severity == "error"
        assert issue.message
        assert str(issue.file_path) == str(tmp_path)
        assert issue.line_number is None
        assert issue.column_number is None
        assert isinstance(issue.context, dict)


class TestMiriMetadataValidatorIntegration:
    """Integration tests for MiriMetadataValidator with real files."""

    @pytest.fixture
    def complete_miri_package(self, tmp_path: Path) -> Path:
        """Create a complete MIRI package directory."""
        # A manifest that satisfies sdk-manifest-v1. "A complete MIRI
        # package passes" is only a meaningful claim if the package is
        # complete by the standard's definition rather than by the one
        # the validator used to invent.
        manifest_data = {
            "sdk_version": "2.0.0",
            "generated_at": "2026-01-01T00:00:00Z",
            "miri_version": "0.2.0",
            "quick_reference": {
                "install": "pip install test-package",
                "import": "import test_package",
            },
            "api_index": {
                "Processor": {"type": "class", "purpose": "Processes data."},
            },
        }
        (tmp_path / "sdk-manifest.json").write_text(json.dumps(manifest_data, indent=2))

        # Create patterns
        patterns_data = {
            "patterns": [
                {
                    "name": "Basic Usage",
                    "code": "from test_package import Processor\nprocessor = Processor()",
                }
            ]
        }
        (tmp_path / "usage-patterns.json").write_text(
            json.dumps(patterns_data, indent=2)
        )

        # Create migration guide
        migration_data = {
            "from_version": "1.0.0",
            "to_version": "2.0.0",
            "breaking_changes": ["API restructure"],
        }
        (tmp_path / "migration-guide.json").write_text(
            json.dumps(migration_data, indent=2)
        )

        return tmp_path

    def test_complete_miri_validation(self, complete_miri_package: Path) -> None:
        """Test validation of a complete MIRI package."""
        validator = MiriMetadataValidator()
        package_info = _package_info("test-package", "2.0.0")

        # Test manifest validation
        config_manifest = ValidatorConfig.model_validate(
    {
                "check_type": "manifest_exists",
                "required_file": "sdk-manifest.json",
                "rule_code": "MIRI-001",
                "rule_name": "MIRI Manifest Present",
                "category": "miri-metadata",
                "severity": "error",
            }
        )
        issues = validator.validate(
            complete_miri_package, package_info, config_manifest
        )
        assert len(issues) == 0  # Should pass

        # Test patterns validation
        config_patterns = ValidatorConfig.model_validate(
    {
                "check_type": "patterns_exists",
                "required_file": "usage-patterns.json",
                "rule_code": "MIRI-002",
                "rule_name": "Usage Patterns Documented",
                "category": "miri-patterns",
                "severity": "warning",
            }
        )
        issues = validator.validate(
            complete_miri_package, package_info, config_patterns
        )
        assert len(issues) == 0  # Should pass

        # Test migration guide validation
        config_migration = ValidatorConfig.model_validate(
    {
                "check_type": "migration_guide_exists",
                "required_file": "migration-guide.json",
                "require_for_major_version": "2.0.0",
                "rule_code": "MIRI-004",
                "rule_name": "Migration Guide Available",
                "category": "miri-metadata",
                "severity": "info",
            }
        )
        issues = validator.validate(
            complete_miri_package, package_info, config_migration
        )
        assert len(issues) == 0  # Should pass
