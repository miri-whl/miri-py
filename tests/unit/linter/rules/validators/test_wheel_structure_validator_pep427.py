"""Tests for PEP 427 wheel structure validation methods.

This module tests the comprehensive PEP 427 validation including:
- .data directory validation
- .dist-info directory validation
- package_data vs .data directory validation
"""

import zipfile
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, patch

import pytest

from miri_py.linter.rules.models import ValidationIssue
from miri_py.linter.rules.validators.wheel_structure import WheelStructureValidator


class TestWheelStructureValidatorPEP427:
    """Test PEP 427 validation methods in WheelStructureValidator."""

    @pytest.fixture
    def validator(self) -> WheelStructureValidator:
        """Create WheelStructureValidator instance."""
        return WheelStructureValidator()

    @pytest.fixture
    def mock_wheel_file(self, tmp_path: Path) -> Path:
        """Create mock wheel file path."""
        return tmp_path / "test_package-1.0.0-py3-none-any.whl"

    # ========== .data DIRECTORY VALIDATION TESTS ==========

    @patch("zipfile.ZipFile")
    def test_data_directory_structure_valid(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test .data directory with valid subdirectories."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.data/scripts/my_script.py",
            "package-1.0.0.data/data/config.json",
            "package-1.0.0.data/headers/myheader.h",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_structure",
            "rule_code": "PEP427-030",
            "rule_name": "Data Directory Structure",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_data_directory_structure_invalid_subdir(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test .data directory with invalid subdirectory."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.data/invalid_subdir/file.txt",
            "package-1.0.0.data/scripts/script.py",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_structure",
            "rule_code": "PEP427-030",
            "rule_name": "Data Directory Structure",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-030"
        assert "invalid_subdir" in issues[0].message
        assert "scripts, headers, data, purelib, platlib" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_data_scripts_validation_valid_shebang(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test scripts with valid #!python shebang."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package-1.0.0.data/scripts/my_script",
        ]

        # Mock script file content with valid shebang
        mock_file = MagicMock()
        mock_file.readline.return_value = b"#!python\n"
        mock_zip.open.return_value = mock_file
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_scripts_validation",
            "rule_code": "PEP427-031",
            "rule_name": "Data Directory Scripts Validation",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_data_scripts_validation_invalid_shebang(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test scripts with invalid shebang."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package-1.0.0.data/scripts/my_script",
        ]

        # Mock script file content with invalid shebang
        mock_file = MagicMock()
        mock_file.readline.return_value = b"#!/usr/bin/env python3\n"
        mock_zip.open.return_value.__enter__.return_value = mock_file
        mock_zip.open.return_value.__exit__.return_value = None
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_scripts_validation",
            "rule_code": "PEP427-031",
            "rule_name": "Data Directory Scripts Validation",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-031"
        assert "should start with '#!python'" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_data_directory_empty(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test detection of empty .data directory."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.data/",
            "package-1.0.0.data/scripts/",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_empty",
            "rule_code": "PEP427-032",
            "rule_name": "Data Directory Content Validation",
            "category": "wheel",
            "severity": "info",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-032"
        assert "Empty .data directory" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_data_directory_naming_correct(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test correct .data directory naming."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "test_package-1.0.0.data/scripts/script.py",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_naming",
            "rule_code": "PEP427-033",
            "rule_name": "Data Directory Naming Convention",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_data_directory_naming_incorrect(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test incorrect .data directory naming."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "wrong_name-2.0.0.data/scripts/script.py",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_naming",
            "rule_code": "PEP427-033",
            "rule_name": "Data Directory Naming Convention",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-033"
        assert "should be named 'test_package-1.0.0.data/'" in issues[0].message

    # ========== .dist-info DIRECTORY VALIDATION TESTS ==========

    @patch("zipfile.ZipFile")
    def test_record_file_validation_missing(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test missing RECORD file in .dist-info directory."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/",
            "package-1.0.0.dist-info/METADATA",
            "package-1.0.0.dist-info/WHEEL",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "record_file_validation",
            "rule_code": "PEP427-040",
            "rule_name": "RECORD File Validation",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-040"
        assert "Missing RECORD file" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_record_file_validation_present(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test RECORD file present in .dist-info directory."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/",
            "package-1.0.0.dist-info/METADATA",
            "package-1.0.0.dist-info/WHEEL",
            "package-1.0.0.dist-info/RECORD",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "record_file_validation",
            "rule_code": "PEP427-040",
            "rule_name": "RECORD File Validation",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_top_level_validation_missing(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test missing top_level.txt file."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "top_level_validation",
            "rule_code": "PEP427-044",
            "rule_name": "Top Level File Validation",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-044"
        assert "Missing top_level.txt" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_multiple_dist_info_directories(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test detection of multiple .dist-info directories."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/",
            "package-1.0.0.dist-info/METADATA",
            "another-1.0.0.dist-info/",
            "another-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "multiple_dist_info",
            "rule_code": "PEP427-046",
            "rule_name": "Multiple Dist-Info Directories",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-046"
        assert "contains 2 .dist-info directories" in issues[0].message

    # ========== PACKAGE DATA VALIDATION TESTS ==========

    @patch("zipfile.ZipFile")
    def test_package_data_structure_detection(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test detection of package_data files."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/module.py",
            "package/config/settings.json",
            "package/docs/readme.md",
            "package/templates/template.html",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "package_data_structure",
            "rule_code": "PEP427-050",
            "rule_name": "Package Data Structure Validation",
            "category": "wheel",
            "severity": "info",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-050"
        assert "Found 3 package data files" in issues[0].message
        assert "setuptools package_data approach" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_mixed_data_approaches_detection(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test detection of mixed package_data and .data directory usage."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/config/settings.json",  # package_data
            "package-1.0.0.data/scripts/script.py",  # .data directory
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "mixed_data_approaches",
            "rule_code": "PEP427-051",
            "rule_name": "Mixed Data Approaches Detection",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-051"
        assert (
            "uses both setuptools package_data and PEP 427 .data directory"
            in issues[0].message
        )

    @patch("zipfile.ZipFile")
    def test_package_data_file_types(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test validation of package data file types."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/config.json",
            "package/data.yaml",
            "package/styles.css",
            "package/image.png",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "package_data_file_types",
            "rule_code": "PEP427-052",
            "rule_name": "Package Data File Types",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-052"
        assert "Found 4 non-Python files" in issues[0].message
        assert ".css, .json, .png, .yaml" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_data_directory_purpose_validation(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test validation of .data directory file purposes."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package-1.0.0.data/data/examples/demo.py",
            "package-1.0.0.data/data/docs/readme.md",
            "package-1.0.0.data/data/config/settings.json",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_purpose",
            "rule_code": "PEP427-053",
            "rule_name": "Data Directory Purpose Validation",
            "category": "wheel",
            "severity": "info",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-053"
        assert "package-specific files in .data directory" in issues[0].message
        assert "consider using package_data instead" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_documentation_location_consistency(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test documentation location consistency validation."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/docs/readme.md",  # package docs
            "package-1.0.0.data/data/docs/manual.md",  # .data docs
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "documentation_location_consistency",
            "rule_code": "PEP427-054",
            "rule_name": "Documentation Location Consistency",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 1
        assert issues[0].rule_code == "PEP427-054"
        assert "Documentation found in both package directories" in issues[0].message
        assert "choose one consistent location" in issues[0].message

    # ========== EDGE CASES AND ERROR HANDLING ==========

    @patch("zipfile.ZipFile")
    def test_bad_zip_file_handling(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test handling of corrupted ZIP files."""
        mock_zipfile.side_effect = zipfile.BadZipFile("Corrupted ZIP")

        config = {
            "check_type": "data_directory_structure",
            "rule_code": "PEP427-030",
            "rule_name": "Data Directory Structure",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0  # Should handle gracefully

    def test_non_wheel_file_skipped(
        self, validator: WheelStructureValidator, tmp_path: Path
    ) -> None:
        """Test that non-wheel files are skipped."""
        non_wheel_file = tmp_path / "package.tar.gz"

        config = {
            "check_type": "data_directory_structure",
            "rule_code": "PEP427-030",
            "rule_name": "Data Directory Structure",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(non_wheel_file, {}, config)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_no_data_directory_no_issues(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
    ) -> None:
        """Test that packages without .data directory don't trigger issues."""
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/module.py",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        config = {
            "check_type": "data_directory_structure",
            "rule_code": "PEP427-030",
            "rule_name": "Data Directory Structure",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(mock_wheel_file, {}, config)
        assert len(issues) == 0


class TestWheelStructureValidatorPEP427Integration:
    """Integration tests for PEP 427 validation methods."""

    def test_comprehensive_pep427_validation(self, tmp_path: Path) -> None:
        """Test comprehensive PEP 427 validation with real wheel structure."""
        validator = WheelStructureValidator()

        # Create a real wheel file with mixed data approaches
        wheel_file = tmp_path / "test_package-1.0.0-py3-none-any.whl"

        with zipfile.ZipFile(wheel_file, "w") as zf:
            # Package structure
            zf.writestr("test_package/__init__.py", "# Package init")
            zf.writestr("test_package/module.py", "# Module code")

            # Package data files (setuptools approach)
            zf.writestr("test_package/config/settings.json", '{"key": "value"}')
            zf.writestr("test_package/docs/readme.md", "# Package docs")

            # .data directory files (PEP 427 approach)
            zf.writestr(
                "test_package-1.0.0.data/scripts/my_script",
                "#!/usr/bin/env python3\nprint('hello')",
            )
            zf.writestr("test_package-1.0.0.data/data/examples/demo.py", "# Demo code")

            # .dist-info directory
            zf.writestr("test_package-1.0.0.dist-info/", "")  # Directory entry
            zf.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Name: test-package\nVersion: 1.0.0",
            )
            zf.writestr("test_package-1.0.0.dist-info/WHEEL", "Wheel-Version: 1.0")
            # Missing RECORD file intentionally

        # Test mixed data approaches detection
        config_mixed = {
            "check_type": "mixed_data_approaches",
            "rule_code": "PEP427-051",
            "rule_name": "Mixed Data Approaches Detection",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(wheel_file, {}, config_mixed)
        assert len(issues) == 1
        assert (
            "uses both setuptools package_data and PEP 427 .data directory"
            in issues[0].message
        )

        # Test script shebang validation
        config_scripts = {
            "check_type": "data_scripts_validation",
            "rule_code": "PEP427-031",
            "rule_name": "Data Directory Scripts Validation",
            "category": "wheel",
            "severity": "warning",
        }

        issues = validator.validate(wheel_file, {}, config_scripts)
        assert len(issues) == 1
        assert "should start with '#!python'" in issues[0].message

        # Test missing RECORD file
        config_record = {
            "check_type": "record_file_validation",
            "rule_code": "PEP427-040",
            "rule_name": "RECORD File Validation",
            "category": "wheel",
            "severity": "error",
        }

        issues = validator.validate(wheel_file, {}, config_record)
        assert len(issues) == 1
        assert "Missing RECORD file" in issues[0].message
