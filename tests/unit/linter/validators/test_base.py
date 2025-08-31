"""Unit tests for BaseValidator abstract class."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.models.results import PackageInfo, ValidationResult
from miri_py.linter.validators.base import BaseValidator


class ConcreteValidator(BaseValidator):
    """Concrete implementation of BaseValidator for testing."""

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> ValidationResult:
        """Test implementation of validate method."""
        return ValidationResult(
            is_valid=True,
            score=75.0,
            errors=[],
            warnings=[],
            suggestions=[],
            metadata={},
        )


class TestBaseValidator:
    """Test BaseValidator abstract class."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def validator(self, config: AppConfig) -> ConcreteValidator:
        """Create concrete validator instance."""
        return ConcreteValidator(config)

    def test_validator_initialization(self, config: AppConfig) -> None:
        """Test validator initialization."""
        validator = ConcreteValidator(config)

        assert validator.config == config
        assert validator.logger is not None
        assert validator.logger.name == "ConcreteValidator"

    def test_is_wheel_file(self, validator: ConcreteValidator, tmp_path: Path) -> None:
        """Test wheel file detection."""
        # Create actual files for testing
        whl_file1 = tmp_path / "test.whl"
        whl_file1.touch()
        whl_file2 = tmp_path / "package-1.0.0.whl"
        whl_file2.touch()

        py_file = tmp_path / "test.py"
        py_file.touch()

        tar_file = tmp_path / "test.tar.gz"
        tar_file.touch()

        # Test wheel files
        assert validator._is_wheel_file(whl_file1) is True
        assert validator._is_wheel_file(whl_file2) is True

        # Test non-wheel files
        assert validator._is_wheel_file(py_file) is False
        assert validator._is_wheel_file(tar_file) is False

        # Test non-existent files
        assert validator._is_wheel_file(Path("nonexistent.whl")) is False

    def test_is_wheel_file_with_directory(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test wheel file detection with actual directory."""
        # Create a directory that ends with .whl (should return False)
        whl_dir = tmp_path / "fake.whl"
        whl_dir.mkdir()

        assert validator._is_wheel_file(whl_dir) is False

    def test_is_wheel_file_with_actual_file(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test wheel file detection with actual files."""
        # Create actual files
        whl_file = tmp_path / "test.whl"
        whl_file.touch()

        py_file = tmp_path / "test.py"
        py_file.touch()

        assert validator._is_wheel_file(whl_file) is True
        assert validator._is_wheel_file(py_file) is False

    def test_is_source_directory(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test source directory detection."""
        # Create directory
        source_dir = tmp_path / "source"
        source_dir.mkdir()

        # Create file
        source_file = tmp_path / "file.py"
        source_file.touch()

        assert validator._is_source_directory(source_dir) is True
        assert validator._is_source_directory(source_file) is False

    def test_find_python_files(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test finding Python files in directory."""
        # Create directory structure with Python files
        (tmp_path / "module1.py").touch()
        (tmp_path / "module2.py").touch()
        (tmp_path / "not_python.txt").touch()

        # Create subdirectory with more Python files
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (subdir / "submodule.py").touch()
        (subdir / "__init__.py").touch()

        # Create another subdirectory
        subdir2 = tmp_path / "subdir2"
        subdir2.mkdir()
        (subdir2 / "another.py").touch()

        python_files = validator._find_python_files(tmp_path)

        # Should find all .py files recursively
        assert len(python_files) == 5

        # Check that all found files are .py files
        for file_path in python_files:
            assert file_path.suffix == ".py"

        # Check specific files are found
        file_names = {f.name for f in python_files}
        expected_names = {
            "module1.py",
            "module2.py",
            "submodule.py",
            "__init__.py",
            "another.py",
        }
        assert file_names == expected_names

    def test_find_python_files_empty_directory(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test finding Python files in empty directory."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        python_files = validator._find_python_files(empty_dir)
        assert python_files == []

    def test_find_python_files_no_python_files(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test finding Python files in directory with no Python files."""
        (tmp_path / "file.txt").touch()
        (tmp_path / "file.json").touch()
        (tmp_path / "README.md").touch()

        python_files = validator._find_python_files(tmp_path)
        assert python_files == []

    def test_calculate_score(self, validator: ConcreteValidator) -> None:
        """Test score calculation."""
        # Test perfect score
        assert validator._calculate_score(10, 10) == 100.0

        # Test partial scores
        assert validator._calculate_score(8, 10) == 80.0
        assert validator._calculate_score(5, 10) == 50.0
        assert validator._calculate_score(0, 10) == 0.0

        # Test edge cases
        assert validator._calculate_score(0, 0) == 100.0  # No checks means perfect
        assert validator._calculate_score(3, 4) == 75.0

        # Test floating point precision
        score = validator._calculate_score(1, 3)
        assert abs(score - 33.333333333333336) < 0.0001

    def test_calculate_score_edge_cases(self, validator: ConcreteValidator) -> None:
        """Test score calculation edge cases."""
        # Zero total checks should return 100%
        assert validator._calculate_score(0, 0) == 100.0
        assert (
            validator._calculate_score(5, 0) == 100.0
        )  # This case shouldn't happen but should be handled

        # Negative values (shouldn't happen but test robustness)
        assert validator._calculate_score(-1, 5) == -20.0
        assert validator._calculate_score(5, -1) == -500.0

    def test_abstract_validate_method(self, config: AppConfig) -> None:
        """Test that BaseValidator is abstract and validate method must be implemented."""
        # Should not be able to instantiate BaseValidator directly
        with pytest.raises(TypeError):
            BaseValidator(config)  # type: ignore

    def test_concrete_validate_method(
        self, validator: ConcreteValidator, tmp_path: Path
    ) -> None:
        """Test concrete implementation of validate method."""
        package_info = PackageInfo(
            name="test-package",
            version="1.0.0",
            path=tmp_path,
            package_type="source",
            size_bytes=1024,
        )

        result = validator.validate(tmp_path, package_info)

        assert isinstance(result, ValidationResult)
        assert result.is_valid is True
        assert result.score == 75.0
        assert result.errors == []
        assert result.warnings == []
        assert result.suggestions == []
        assert result.metadata == {}

    def test_logger_configuration(self, validator: ConcreteValidator) -> None:
        """Test logger is properly configured."""
        assert validator.logger.name == "ConcreteValidator"

        # Test that logger can be used
        validator.logger.info("Test message")
        validator.logger.warning("Test warning")
        validator.logger.error("Test error")

    def test_config_access(
        self, validator: ConcreteValidator, config: AppConfig
    ) -> None:
        """Test configuration access."""
        assert validator.config == config
        assert validator.config.debug is True
        assert validator.config.validation_level == "standard"

    def test_multiple_validator_instances(self, config: AppConfig) -> None:
        """Test creating multiple validator instances."""
        validator1 = ConcreteValidator(config)
        validator2 = ConcreteValidator(config)

        # Should be separate instances
        assert validator1 is not validator2
        assert validator1.config == validator2.config

        # Should have loggers with same name (Python logging reuses logger instances)
        assert validator1.logger.name == validator2.logger.name
        assert validator1.logger.name == "ConcreteValidator"

    def test_validator_with_different_configs(self) -> None:
        """Test validators with different configurations."""
        config1 = AppConfig(debug=True, validation_level="basic")
        config2 = AppConfig(debug=False, validation_level="strict")

        validator1 = ConcreteValidator(config1)
        validator2 = ConcreteValidator(config2)

        assert validator1.config.debug is True
        assert validator2.config.debug is False
        assert validator1.config.validation_level == "basic"
        assert validator2.config.validation_level == "strict"


class TestBaseValidatorIntegration:
    """Integration tests for BaseValidator functionality."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig()

    @pytest.fixture
    def validator(self, config: AppConfig) -> ConcreteValidator:
        """Create validator instance."""
        return ConcreteValidator(config)

    @pytest.fixture
    def sample_project(self, tmp_path: Path) -> Path:
        """Create a sample project structure."""
        # Create main module
        (tmp_path / "main.py").write_text(
            """
def main():
    print("Hello, world!")

if __name__ == "__main__":
    main()
"""
        )

        # Create package structure
        package_dir = tmp_path / "mypackage"
        package_dir.mkdir()
        (package_dir / "__init__.py").write_text("# Package init")
        (package_dir / "module1.py").write_text("def function1(): pass")
        (package_dir / "module2.py").write_text("class MyClass: pass")

        # Create tests directory
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()
        (tests_dir / "test_main.py").write_text("def test_main(): pass")
        (tests_dir / "__init__.py").write_text("")

        # Create non-Python files
        (tmp_path / "README.md").write_text("# My Project")
        (tmp_path / "requirements.txt").write_text("requests==2.25.1")
        (tmp_path / "setup.py").write_text("from setuptools import setup")

        return tmp_path

    def test_find_python_files_realistic_project(
        self, validator: ConcreteValidator, sample_project: Path
    ) -> None:
        """Test finding Python files in realistic project structure."""
        python_files = validator._find_python_files(sample_project)

        # Should find all Python files
        assert (
            len(python_files) == 7
        )  # main.py, __init__.py x2, module1.py, module2.py, test_main.py, setup.py

        # Check file names
        file_names = {f.name for f in python_files}
        expected_names = {
            "main.py",
            "__init__.py",
            "module1.py",
            "module2.py",
            "test_main.py",
            "setup.py",
        }
        assert file_names == expected_names

    def test_package_type_detection_integration(
        self, validator: ConcreteValidator, sample_project: Path, tmp_path: Path
    ) -> None:
        """Test package type detection with real files."""
        # Test source directory
        assert validator._is_source_directory(sample_project) is True

        # Test wheel file
        wheel_file = tmp_path / "test.whl"
        wheel_file.touch()
        assert validator._is_wheel_file(wheel_file) is True
        assert validator._is_source_directory(wheel_file) is False

        # Test regular file
        py_file = tmp_path / "script.py"
        py_file.touch()
        assert validator._is_wheel_file(py_file) is False
        assert validator._is_source_directory(py_file) is False

    def test_score_calculation_realistic_scenarios(
        self, validator: ConcreteValidator
    ) -> None:
        """Test score calculation with realistic validation scenarios."""
        # Typical validation scenarios
        scenarios = [
            (10, 10, 100.0),  # Perfect compliance
            (8, 10, 80.0),  # Good compliance
            (5, 10, 50.0),  # Average compliance
            (2, 10, 20.0),  # Poor compliance
            (0, 10, 0.0),  # No compliance
            (15, 20, 75.0),  # Larger scale validation
            (1, 1, 100.0),  # Single check passed
            (0, 1, 0.0),  # Single check failed
        ]

        for passed, total, expected in scenarios:
            result = validator._calculate_score(passed, total)
            assert (
                abs(result - expected) < 0.0001
            ), f"Failed for {passed}/{total}: got {result}, expected {expected}"
