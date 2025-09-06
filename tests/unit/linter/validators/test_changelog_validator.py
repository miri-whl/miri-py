"""Unit tests for changelog validator."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from miri_py.core.models import AppConfig, PackageInfo
from miri_py.linter.validators.changelog_validator import (
    ChangelogDetector,
    ChangelogFile,
    ChangelogValidationResult,
    ChangelogValidator,
)


class TestChangelogDetector:
    """Test ChangelogDetector class."""

    def test_initialization(self) -> None:
        """Test ChangelogDetector initialization."""
        detector = ChangelogDetector()
        assert detector is not None
        assert hasattr(detector, 'CHANGELOG_PATTERNS')
        assert len(detector.CHANGELOG_PATTERNS) > 0

    def test_find_changelog_files_empty_directory(self, tmp_path: Path) -> None:
        """Test finding changelog files in empty directory."""
        detector = ChangelogDetector()
        result = detector.find_changelog_files(tmp_path)
        assert result == []

    def test_find_changelog_files_with_changelog(self, tmp_path: Path) -> None:
        """Test finding changelog files when one exists."""
        detector = ChangelogDetector()
        
        # Create a changelog file
        changelog_path = tmp_path / "CHANGELOG.md"
        changelog_path.write_text("# Changelog\n\n## [1.0.0] - 2023-01-01\n- Initial release")
        
        result = detector.find_changelog_files(tmp_path)
        assert len(result) >= 1
        
        # Check that we found a changelog file
        found_changelog = next((cf for cf in result if cf.path.name == "CHANGELOG.md"), None)
        assert found_changelog is not None
        assert found_changelog.filename == "CHANGELOG.md"
        assert found_changelog.format_type == "md"


class TestChangelogFile:
    """Test ChangelogFile model."""

    def test_changelog_file_creation(self) -> None:
        """Test creating a ChangelogFile."""
        changelog = ChangelogFile(
            path=Path("/test/CHANGELOG.md"),
            filename="CHANGELOG.md",
            format_type="md",
            content="# Test changelog",
            size_bytes=100
        )
        
        assert changelog.path == Path("/test/CHANGELOG.md")
        assert changelog.filename == "CHANGELOG.md"
        assert changelog.format_type == "md"
        assert changelog.content == "# Test changelog"
        assert changelog.size_bytes == 100


class TestChangelogValidationResult:
    """Test ChangelogValidationResult model."""

    def test_validation_result_creation(self) -> None:
        """Test creating a ChangelogValidationResult."""
        result = ChangelogValidationResult(
            is_valid=True,
            errors=[],
            warnings=["Minor formatting issue"],
            suggestions=["Consider using Keep a Changelog format"],
            score=85.0
        )
        
        assert result.is_valid is True
        assert result.errors == []
        assert len(result.warnings) == 1
        assert len(result.suggestions) == 1
        assert result.score == 85.0


class TestChangelogValidator:
    """Test ChangelogValidator class."""

    def test_validator_initialization(self) -> None:
        """Test ChangelogValidator initialization."""
        config = AppConfig()
        validator = ChangelogValidator(config)
        assert validator is not None
        assert validator.config == config

    def test_validate_no_changelog(self, tmp_path: Path) -> None:
        """Test validation when no changelog exists."""
        config = AppConfig()
        validator = ChangelogValidator(config)
        
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            description="A test package"
        )
        
        result = validator.validate(tmp_path, package_info)
        
        assert isinstance(result, ChangelogValidationResult)
        assert result.is_valid is False  # No changelog should make it invalid
        assert len(result.errors) > 0  # Should have errors about missing changelog

    def test_validate_with_changelog(self, tmp_path: Path) -> None:
        """Test validation when changelog exists."""
        config = AppConfig()
        validator = ChangelogValidator(config)
        
        # Create a changelog file
        changelog_path = tmp_path / "CHANGELOG.md"
        changelog_path.write_text("""# Changelog

## [1.0.0] - 2023-01-01
### Added
- Initial release
""")
        
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            description="A test package"
        )
        
        result = validator.validate(tmp_path, package_info)
        
        assert isinstance(result, ChangelogValidationResult)
        # Should be valid or have fewer errors with a changelog present
        assert len(result.changelog_files) >= 1
