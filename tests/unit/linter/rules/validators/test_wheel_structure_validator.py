"""Unit tests for WheelStructureValidator."""

import zipfile
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import MagicMock, Mock, patch

import pytest

from miri_py.linter.rules.models import ValidationIssue
from miri_py.linter.rules.validators.wheel_structure import WheelStructureValidator


class TestWheelStructureValidator:
    """Test suite for WheelStructureValidator class."""

    @pytest.fixture
    def validator(self) -> WheelStructureValidator:
        """Create a WheelStructureValidator instance."""
        return WheelStructureValidator()

    @pytest.fixture
    def config_zip_integrity(self) -> Dict[str, Any]:
        """Configuration for ZIP integrity check."""
        return {
            "check_type": "zip_integrity",
            "rule_code": "WHL-001",
            "rule_name": "Valid Wheel ZIP Structure",
            "category": "wheel",
            "severity": "critical",
        }

    @pytest.fixture
    def config_dist_info(self) -> Dict[str, Any]:
        """Configuration for dist-info directory check."""
        return {
            "check_type": "dist_info_directory",
            "rule_code": "WHL-002",
            "rule_name": "Wheel Metadata Directory Present",
            "category": "wheel",
            "severity": "error",
        }

    @pytest.fixture
    def config_python_code(self) -> Dict[str, Any]:
        """Configuration for Python code presence check."""
        return {
            "check_type": "python_code_present",
            "rule_code": "WHL-003",
            "rule_name": "Wheel Contains Python Code",
            "category": "wheel",
            "severity": "warning",
        }

    @pytest.fixture
    def config_file_size(self) -> Dict[str, Any]:
        """Configuration for file size check."""
        return {
            "check_type": "file_size",
            "rule_code": "WHL-004",
            "rule_name": "Reasonable Wheel Size",
            "category": "wheel",
            "severity": "warning",
            "max_size_mb": 100,
            "warn_size_mb": 50,
        }

    @pytest.fixture
    def mock_wheel_file(self, tmp_path: Path) -> Path:
        """Create a mock wheel file for testing."""
        wheel_file = tmp_path / "test_package-1.0.0-py3-none-any.whl"
        wheel_file.touch()
        return wheel_file

    def test_validate_non_wheel_file(
        self, validator: WheelStructureValidator, config_zip_integrity: Dict[str, Any]
    ) -> None:
        """Test validation skips non-wheel files."""
        non_wheel_path = Path("test.txt")
        package_info = {"name": "test", "version": "1.0.0"}

        issues = validator.validate(non_wheel_path, package_info, config_zip_integrity)
        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_zip_integrity_valid_wheel(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_zip_integrity: Dict[str, Any],
    ) -> None:
        """Test ZIP integrity check with valid wheel."""
        # Mock successful ZIP file opening
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_zip_integrity)

        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_zip_integrity_empty_wheel(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_zip_integrity: Dict[str, Any],
    ) -> None:
        """Test ZIP integrity check with empty wheel."""
        # Mock empty ZIP file
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = []
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_zip_integrity)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-001"
        assert issues[0].severity == "critical"
        assert "empty" in issues[0].message.lower()

    @patch("zipfile.ZipFile")
    def test_zip_integrity_bad_zip(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_zip_integrity: Dict[str, Any],
    ) -> None:
        """Test ZIP integrity check with corrupted wheel."""
        # Mock BadZipFile exception
        mock_zipfile.side_effect = zipfile.BadZipFile("Invalid ZIP file")

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_zip_integrity)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-001"
        assert issues[0].severity == "critical"
        assert "not a valid ZIP archive" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_dist_info_directory_present(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_dist_info: Dict[str, Any],
    ) -> None:
        """Test dist-info directory check with present directory."""
        # Mock ZIP with dist-info directory
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package-1.0.0.dist-info/METADATA",
            "package-1.0.0.dist-info/WHEEL",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_dist_info)

        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_dist_info_directory_missing(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_dist_info: Dict[str, Any],
    ) -> None:
        """Test dist-info directory check with missing directory."""
        # Mock ZIP without dist-info directory
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = ["package/__init__.py", "package/module.py"]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_dist_info)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-002"
        assert issues[0].severity == "error"
        assert "missing required .dist-info directory" in issues[0].message

    @patch("zipfile.ZipFile")
    def test_python_code_present(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_python_code: Dict[str, Any],
    ) -> None:
        """Test Python code presence check with Python files."""
        # Mock ZIP with Python files
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/__init__.py",
            "package/module.py",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_python_code)

        assert len(issues) == 0

    @patch("zipfile.ZipFile")
    def test_python_code_missing(
        self,
        mock_zipfile: Mock,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_python_code: Dict[str, Any],
    ) -> None:
        """Test Python code presence check without Python files."""
        # Mock ZIP without Python files (data-only package)
        mock_zip = MagicMock()
        mock_zip.namelist.return_value = [
            "package/data.txt",
            "package/config.json",
            "package-1.0.0.dist-info/METADATA",
        ]
        mock_zipfile.return_value.__enter__.return_value = mock_zip

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config_python_code)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-003"
        assert issues[0].severity == "warning"
        assert "no Python code files" in issues[0].message

    def test_file_size_normal(
        self,
        validator: WheelStructureValidator,
        tmp_path: Path,
        config_file_size: Dict[str, Any],
    ) -> None:
        """Test file size check with normal sized file."""
        # Create a small file (1MB)
        wheel_file = tmp_path / "small_package-1.0.0-py3-none-any.whl"
        wheel_file.write_bytes(b"0" * (1024 * 1024))  # 1MB

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(wheel_file, package_info, config_file_size)

        assert len(issues) == 0

    def test_file_size_large_warning(
        self,
        validator: WheelStructureValidator,
        tmp_path: Path,
        config_file_size: Dict[str, Any],
    ) -> None:
        """Test file size check with large file (warning threshold)."""
        # Create a large file (60MB)
        wheel_file = tmp_path / "large_package-1.0.0-py3-none-any.whl"
        wheel_file.write_bytes(b"0" * (60 * 1024 * 1024))  # 60MB

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(wheel_file, package_info, config_file_size)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-004"
        assert issues[0].severity == "info"  # Overridden for large files
        assert "large" in issues[0].message.lower()

    def test_file_size_very_large(
        self,
        validator: WheelStructureValidator,
        tmp_path: Path,
        config_file_size: Dict[str, Any],
    ) -> None:
        """Test file size check with very large file (error threshold)."""
        # Create a very large file (150MB)
        wheel_file = tmp_path / "huge_package-1.0.0-py3-none-any.whl"
        wheel_file.write_bytes(b"0" * (150 * 1024 * 1024))  # 150MB

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(wheel_file, package_info, config_file_size)

        assert len(issues) == 1
        assert issues[0].rule_code == "WHL-004"
        assert issues[0].severity == "warning"
        assert "very large" in issues[0].message.lower()

    def test_unknown_check_type(
        self, validator: WheelStructureValidator, mock_wheel_file: Path
    ) -> None:
        """Test validation with unknown check type."""
        config = {
            "check_type": "unknown_check",
            "rule_code": "TEST-001",
            "rule_name": "Unknown Check",
            "category": "wheel",
            "severity": "error",
        }

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(mock_wheel_file, package_info, config)

        # Should return no issues for unknown check type
        assert len(issues) == 0

    def test_validation_issue_structure(
        self,
        validator: WheelStructureValidator,
        mock_wheel_file: Path,
        config_file_size: Dict[str, Any],
    ) -> None:
        """Test that ValidationIssue objects have correct structure."""
        # Create a large file to trigger validation issue
        wheel_file = Path(str(mock_wheel_file).replace(".whl", "_large.whl"))
        wheel_file.write_bytes(b"0" * (60 * 1024 * 1024))  # 60MB

        package_info = {"name": "test", "version": "1.0.0"}
        issues = validator.validate(wheel_file, package_info, config_file_size)

        assert len(issues) == 1
        issue = issues[0]

        # Check all required fields are present
        assert isinstance(issue, ValidationIssue)
        assert issue.rule_code == "WHL-004"
        assert issue.rule_name == "Reasonable Wheel Size"
        assert issue.category == "wheel"
        assert issue.severity in ["info", "warning"]
        assert issue.message
        assert str(issue.file_path) == str(wheel_file)
        assert issue.line_number is None
        assert issue.column_number is None
        assert isinstance(issue.context, dict)


class TestWheelStructureValidatorIntegration:
    """Integration tests for WheelStructureValidator with real wheel files."""

    @pytest.fixture
    def real_wheel_file(self, tmp_path: Path) -> Path:
        """Create a real wheel file for integration testing."""
        wheel_file = tmp_path / "integration_test-1.0.0-py3-none-any.whl"

        # Create a real ZIP file structure
        with zipfile.ZipFile(wheel_file, "w") as zf:
            # Add Python files
            zf.writestr("integration_test/__init__.py", "# Integration test package")
            zf.writestr("integration_test/module.py", "def test_function(): pass")

            # Add dist-info files
            zf.writestr(
                "integration_test-1.0.0.dist-info/METADATA",
                "Name: integration-test\nVersion: 1.0.0",
            )
            zf.writestr("integration_test-1.0.0.dist-info/WHEEL", "Wheel-Version: 1.0")
            zf.writestr("integration_test-1.0.0.dist-info/RECORD", "")

        return wheel_file

    def test_end_to_end_validation(self, real_wheel_file: Path) -> None:
        """Test complete validation workflow with real wheel file."""
        validator = WheelStructureValidator()
        package_info = {"name": "integration_test", "version": "1.0.0"}

        # Test ZIP integrity
        config_zip = {
            "check_type": "zip_integrity",
            "rule_code": "WHL-001",
            "rule_name": "Valid Wheel ZIP Structure",
            "category": "wheel",
            "severity": "critical",
        }
        issues = validator.validate(real_wheel_file, package_info, config_zip)
        assert len(issues) == 0  # Should be valid

        # Test dist-info presence
        config_dist = {
            "check_type": "dist_info_directory",
            "rule_code": "WHL-002",
            "rule_name": "Wheel Metadata Directory Present",
            "category": "wheel",
            "severity": "error",
        }
        issues = validator.validate(real_wheel_file, package_info, config_dist)
        assert len(issues) == 0  # Should have dist-info

        # Test Python code presence
        config_python = {
            "check_type": "python_code_present",
            "rule_code": "WHL-003",
            "rule_name": "Wheel Contains Python Code",
            "category": "wheel",
            "severity": "warning",
        }
        issues = validator.validate(real_wheel_file, package_info, config_python)
        assert len(issues) == 0  # Should have Python files
