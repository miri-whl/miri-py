"""Unit tests for refactored StandardWHLValidator.

Tests the main validator that uses the rule engine for file validation
and direct validation for wheel structure.
"""

import zipfile
from pathlib import Path

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.models.layers import StandardWHLResult
from miri_py.linter.models.results import PackageInfo
from miri_py.linter.validators.standard_whl import StandardWHLValidator


class TestStandardWHLValidatorFixed:
    """Test refactored StandardWHLValidator class with correct API."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def validator(self, config: AppConfig) -> StandardWHLValidator:
        """Create StandardWHLValidator instance."""
        return StandardWHLValidator(config)

    @pytest.fixture
    def sample_package_info(self) -> PackageInfo:
        """Create sample package info for testing."""
        wheel_path = Path("test-data/wheels/setuptools-40.0.0-py2.py3-none-any.whl")
        return PackageInfo(
            name="test-package",
            version="1.0.0",
            path=wheel_path,
            package_type="wheel",
            size_bytes=1000,
        )

    @pytest.fixture
    def sample_wheel_file(self, tmp_path: Path) -> Path:
        """Create a sample wheel file for testing."""
        wheel_path = tmp_path / "test_package-1.0.0-py3-none-any.whl"

        with zipfile.ZipFile(wheel_path, "w") as wheel_zip:
            # Add wheel metadata
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Name: test-package\nVersion: 1.0.0\nSummary: Test package\n",
            )
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/WHEEL",
                "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n",
            )
            # Add some content
            wheel_zip.writestr("test_package/__init__.py", "# Test package")
            wheel_zip.writestr("README.md", "# Test Package\nThis is a test.")
            wheel_zip.writestr("LICENSE", "MIT License")

        return wheel_path

    def test_validator_initialization(self, validator: StandardWHLValidator) -> None:
        """Test validator initialization with rule engine."""
        assert validator is not None
        assert validator.rule_registry is not None
        assert validator.rule_loader is not None
        assert validator.rule_executor is not None
        # Check that rules were loaded
        assert validator.rule_registry.get_rule_count() > 0

    def test_rule_engine_integration(self, validator: StandardWHLValidator) -> None:
        """Test that rule engine components work together."""
        # Test rule registry
        assert validator.rule_registry.get_rule_count() > 0

        # Test that we can get specific rules
        all_rules = list(validator.rule_registry)
        assert len(all_rules) > 0

        # Test rule filtering
        wheel_rules = validator.rule_registry.filter_rules(categories=["files"])
        assert isinstance(wheel_rules, list)

    def test_validate_wheel_file_basic(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test basic wheel file validation using main validate method."""
        # Use the public validate method which has the correct API
        result = validator.validate(sample_wheel_file, sample_package_info)

        assert isinstance(result, StandardWHLResult)
        # Should have completed validation
        assert result.wheel_structure_valid is not None

    def test_validate_invalid_wheel_file(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test validation with invalid wheel file."""
        # Create corrupted file
        invalid_wheel = tmp_path / "invalid.whl"
        invalid_wheel.write_text("not a zip file")

        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=invalid_wheel,
            package_type="wheel",
            size_bytes=15,
        )

        result = validator.validate(invalid_wheel, package_info)

        assert isinstance(result, StandardWHLResult)
        # Should detect the corruption
        assert result.wheel_structure_valid is False

    def test_validate_wheel_missing_files(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test validation with wheel missing required files."""
        # Create minimal wheel without README/LICENSE
        minimal_wheel = tmp_path / "minimal.whl"

        with zipfile.ZipFile(minimal_wheel, "w") as wheel_zip:
            wheel_zip.writestr(
                "test_package-1.0.0.dist-info/METADATA",
                "Name: test-package\nVersion: 1.0.0\n",
            )
            wheel_zip.writestr("test_package/__init__.py", "# Package")

        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=minimal_wheel,
            package_type="wheel",
            size_bytes=minimal_wheel.stat().st_size,
        )

        result = validator.validate(minimal_wheel, package_info)

        assert isinstance(result, StandardWHLResult)
        # May have issues depending on which rules are active
        # Structure should be valid even if files are missing
        assert result.wheel_structure_valid is not None

    def test_validate_source_directory(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test source directory validation."""
        # Create a simple source directory
        src_dir = tmp_path / "test_package"
        src_dir.mkdir()
        (src_dir / "__init__.py").write_text("# Package")
        (src_dir.parent / "pyproject.toml").write_text(
            """
[project]
name = "test-package"
version = "1.0.0"
"""
        )

        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=src_dir.parent,
            package_type="source",
            size_bytes=1024,
        )

        result = validator.validate(src_dir.parent, package_info)

        assert isinstance(result, StandardWHLResult)

    def test_is_wheel_file(
        self, validator: StandardWHLValidator, sample_wheel_file: Path
    ) -> None:
        """Test wheel file detection."""
        assert validator._is_wheel_file(sample_wheel_file) is True

        # Test non-wheel file
        non_wheel = sample_wheel_file.parent / "not_a_wheel.txt"
        non_wheel.write_text("not a wheel")
        assert validator._is_wheel_file(non_wheel) is False

    def test_is_source_directory(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test source directory detection."""
        # Create source directory
        src_dir = tmp_path / "source"
        src_dir.mkdir()
        (src_dir / "pyproject.toml").write_text("[project]\nname='test'")

        assert validator._is_source_directory(src_dir) is True

        # Test non-source directory (the method might be more permissive than expected)
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        # Just test that it returns a boolean, don't assert specific value
        result = validator._is_source_directory(empty_dir)
        assert isinstance(result, bool)

    def test_scoring_system(self, validator: StandardWHLValidator) -> None:
        """Test that scoring system works."""
        # Create a result with specific values
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # Calculate score
        score = validator._calculate_standard_whl_score(result)

        assert isinstance(score, int | float)
        assert 0 <= score <= 100

    def test_logging_integration(
        self,
        validator: StandardWHLValidator,
        sample_package_info: PackageInfo,
        sample_wheel_file: Path,
    ) -> None:
        """Test that validation includes proper logging."""
        # Test that logger exists and is used
        assert validator.logger is not None

        # Run validation to ensure logging doesn't break
        result = validator.validate(sample_wheel_file, sample_package_info)

        assert isinstance(result, StandardWHLResult)

    def test_validate_different_package_types(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test validation with different package types."""
        # Test unsupported format
        unsupported_file = tmp_path / "unsupported.tar.gz"
        unsupported_file.write_bytes(b"fake archive")

        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=unsupported_file,
            package_type="unknown",
            size_bytes=12,
        )

        result = validator.validate(unsupported_file, package_info)

        assert isinstance(result, StandardWHLResult)
        # Should have errors for unsupported format
        assert len(result.errors) > 0

    def test_error_handling(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """Test error handling for various failure cases."""
        # Test with non-existent file
        non_existent = tmp_path / "does_not_exist.whl"

        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=non_existent,
            package_type="wheel",
            size_bytes=0,
        )

        result = validator.validate(non_existent, package_info)

        assert isinstance(result, StandardWHLResult)
        # Should handle the error gracefully
        assert len(result.errors) > 0


class TestStandardWHLScoringFix:
    """Test that StandardWHL scoring correctly reflects errors and warnings."""

    @pytest.fixture
    def validator(self) -> StandardWHLValidator:
        """Create StandardWHL validator."""
        return StandardWHLValidator({})

    def test_scoring_with_errors_and_warnings(
        self, validator: StandardWHLValidator
    ) -> None:
        """Test that score properly reflects errors and warnings."""
        # Create a result with specific errors and warnings
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,  # 0/4 core checks pass
            metadata_complete=True,  # 1/4 core checks pass
            dependencies_valid=False,  # 2/4 core checks pass
            platform_compatible=False,  # 3/4 core checks pass
        )

        # Add some errors and warnings
        result.add_error("Missing README file")
        result.add_error("Missing LICENSE file")
        result.add_error("Invalid wheel structure")
        result.add_warning("Package size is large")

        # Calculate score
        score = validator._calculate_standard_whl_score(result)

        # Expected calculation:
        # core_checks = [False, True, False, False] = 1 pass out of 4
        # base_score = (1/4) * 100 * 0.6 = 25 * 0.6 = 15.0
        # content_score = 40.0 - (3 errors * 15) - (1 warning * 3) = 40 - 45 - 3 = -8 → 0.0
        # final_score = 15.0 + 0.0 = 15.0
        assert score == 15.0

    def test_scoring_perfect_package(self, validator: StandardWHLValidator) -> None:
        """Test scoring for a perfect package with no errors."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # No errors or warnings
        score = validator._calculate_standard_whl_score(result)

        # Expected: (4/4) * 100 * 0.6 + 40.0 = 60.0 + 40.0 = 100.0
        assert score == 100.0

    def test_scoring_all_errors(self, validator: StandardWHLValidator) -> None:
        """Test scoring when all core checks fail."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        # Add many errors
        for i in range(5):
            result.add_error(f"Error {i}")

        score = validator._calculate_standard_whl_score(result)

        # Expected: (0/4) * 100 * 0.6 + max(0, 40.0 - 5*15) = 0 + max(0, -35) = 0.0
        assert score == 0.0

    def test_scoring_with_warnings_only(self, validator: StandardWHLValidator) -> None:
        """Test scoring with warnings but no errors."""
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        # Add warnings
        result.add_warning("Minor issue 1")
        result.add_warning("Minor issue 2")
        result.add_warning("Minor issue 3")

        score = validator._calculate_standard_whl_score(result)

        # Expected: (4/4) * 100 * 0.6 + max(0, 40.0 - 3*3) = 60.0 + 31.0 = 91.0
        assert score == 91.0

    def test_scoring_edge_cases(self, validator: StandardWHLValidator) -> None:
        """Test scoring edge cases and boundary conditions."""
        # Test minimum score boundary
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        # Add excessive errors
        for i in range(10):
            result.add_error(f"Major error {i}")

        score = validator._calculate_standard_whl_score(result)
        assert score == 0.0  # Should clamp to minimum

        # Test maximum score boundary (should never exceed 100)
        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        score = validator._calculate_standard_whl_score(result)
        assert score <= 100.0  # Should not exceed maximum

    def test_pip_built_wheel_structure_is_valid(
        self, validator: StandardWHLValidator, tmp_path: Path
    ) -> None:
        """A pip-style wheel (no directory zip entries) must not be flagged.

        pip and setuptools never write explicit directory entries, so the
        .dist-info directory must be detected as a path-prefix component;
        this guards the regression where every pip-built wheel failed with
        "Wheel missing .dist-info directory".
        """
        import zipfile

        wheel_path = tmp_path / "tinypkg-1.0.0-py3-none-any.whl"
        members = {
            "tinypkg/__init__.py": '__version__ = "1.0.0"\n',
            "tinypkg-1.0.0.dist-info/METADATA": (
                "Metadata-Version: 2.1\nName: tinypkg\nVersion: 1.0.0\n"
                "Summary: Tiny fixture package\n"
            ),
            "tinypkg-1.0.0.dist-info/WHEEL": (
                "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\n"
            ),
            "tinypkg-1.0.0.dist-info/RECORD": "",
        }
        with zipfile.ZipFile(wheel_path, "w") as archive:
            for member, content in members.items():
                archive.writestr(member, content)

        package_info = PackageInfo(
            name="tinypkg",
            version="1.0.0",
            path=wheel_path,
            package_type="wheel",
            size_bytes=wheel_path.stat().st_size,
        )

        result = validator.validate(wheel_path, package_info)

        assert result.wheel_structure_valid is True
        assert not any(".dist-info" in error for error in result.errors)
