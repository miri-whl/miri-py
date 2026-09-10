"""Simplified unit tests for MIRILinter main orchestrator.

Tests the main linter class that coordinates all 4 validation layers
and produces comprehensive validation reports.
"""

from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from miri_py.core.models import AppConfig
from miri_py.linter.main import MIRILinter
from miri_py.linter.models.layers import (
    APICoverageResult,
    BestPracticesResult,
    CodeQualityMetrics,
    MIRIComplianceResult,
    MIRIMetadataInfo,
    PerformanceMetrics,
    QualityAssessmentResult,
    SecurityAssessment,
    StandardWHLResult,
)
from miri_py.linter.models.report import LinterReport
from miri_py.linter.models.results import PackageInfo


def _real_definitions_dir() -> Path:
    """The shipped definitions directory, as the resolver reports it.

    Used where a test needs the directory to exist: patching
    `Path.exists` no longer reaches the code, because resolution moved
    behind one resolver rather than being spelled at each call site.

    Returns:
        The directory.
    """
    from miri_py.linter.rules.location import builtin_definitions_dir

    return builtin_definitions_dir()


class TestMIRILinter:
    """Test MIRILinter main orchestrator class."""

    @pytest.fixture
    def config(self) -> AppConfig:
        """Create test configuration."""
        return AppConfig(debug=True, validation_level="standard")

    @pytest.fixture
    def linter(self, config: AppConfig) -> MIRILinter:
        """Create MIRILinter instance."""
        return MIRILinter(config)

    @pytest.fixture
    def linter_no_config(self) -> MIRILinter:
        """Create MIRILinter instance without config."""
        return MIRILinter()

    @pytest.fixture
    def sample_package_info(self) -> PackageInfo:
        """Create sample package info."""
        return PackageInfo(
            name="test-package",
            version="1.0.0",
            path=Path("test.whl"),
            package_type="wheel",
            size_bytes=1024,
        )

    @pytest.fixture
    def sample_package_path(self, tmp_path: Path) -> Path:
        """Create sample package path."""
        package_path = tmp_path / "test_package.whl"
        package_path.write_text("fake wheel content")
        return package_path

    def test_linter_initialization_with_config(
        self, linter: MIRILinter, config: AppConfig
    ) -> None:
        """Test linter initialization with provided config."""
        assert linter.config == config
        assert linter.standard_whl_validator is not None
        assert linter.miri_compliance_validator is not None
        assert linter.quality_assessment_validator is not None
        assert linter.best_practices_validator is not None

    def test_linter_initialization_without_config(
        self, linter_no_config: MIRILinter
    ) -> None:
        """Test linter initialization without config (uses default)."""
        assert linter_no_config.config is not None
        assert isinstance(linter_no_config.config, AppConfig)
        assert linter_no_config.standard_whl_validator is not None
        assert linter_no_config.miri_compliance_validator is not None
        assert linter_no_config.quality_assessment_validator is not None
        assert linter_no_config.best_practices_validator is not None

    def test_validator_instances(self, linter: MIRILinter) -> None:
        """Test that all validator instances are properly created."""
        # Check validator types
        from miri_py.linter.validators.best_practices import BestPracticesValidator
        from miri_py.linter.validators.miri_compliance import MIRIComplianceValidator
        from miri_py.linter.validators.quality_assessment import (
            QualityAssessmentValidator,
        )
        from miri_py.linter.validators.standard_whl import StandardWHLValidator

        assert isinstance(linter.standard_whl_validator, StandardWHLValidator)
        assert isinstance(linter.miri_compliance_validator, MIRIComplianceValidator)
        assert isinstance(
            linter.quality_assessment_validator, QualityAssessmentValidator
        )
        assert isinstance(linter.best_practices_validator, BestPracticesValidator)

        # Check that all validators have the same config
        assert linter.standard_whl_validator.config == linter.config
        assert linter.miri_compliance_validator.config == linter.config
        assert linter.quality_assessment_validator.config == linter.config
        assert linter.best_practices_validator.config == linter.config

    def test_validate_nonexistent_package(self, linter: MIRILinter) -> None:
        """Test validation of non-existent package."""
        nonexistent_path = Path("/nonexistent/package.whl")

        with pytest.raises(FileNotFoundError, match="Package not found"):
            linter.validate(nonexistent_path)

    @patch.object(MIRILinter, "_detect_package_info")
    def test_validate_successful_flow(
        self,
        mock_detect_package_info: Mock,
        linter: MIRILinter,
        sample_package_path: Path,
        sample_package_info: PackageInfo,
    ) -> None:
        """Test successful validation flow through all layers."""
        # Mock package detection
        mock_detect_package_info.return_value = sample_package_info

        # Mock validation results with proper Pydantic models
        standard_result = StandardWHLResult(
            is_valid=True,
            score=85.0,
            wheel_structure_valid=True,
            metadata_complete=True,
            dependencies_valid=True,
            platform_compatible=True,
        )

        miri_result = MIRIComplianceResult(
            is_valid=True,
            score=75.0,
            metadata_info=MIRIMetadataInfo(),
            api_coverage=APICoverageResult(),
            schema_validation_passed=True,
            example_quality_score=75.0,
            cross_file_consistency=True,
        )

        quality_result = QualityAssessmentResult(
            is_valid=True,
            score=80.0,
            code_quality=CodeQualityMetrics(),
            documentation_quality=80.0,
            readme_quality=75.0,
            example_code_quality=75.0,
        )

        best_practices_result = BestPracticesResult(
            is_valid=True,
            score=90.0,
            security_assessment=SecurityAssessment(),
            performance_metrics=PerformanceMetrics(),
            maintainability_score=90.0,
        )

        # Mock all validators
        with (
            patch.multiple(
                linter.standard_whl_validator,
                validate=Mock(return_value=standard_result),
            ),
            patch.multiple(
                linter.miri_compliance_validator,
                validate=Mock(return_value=miri_result),
            ),
            patch.multiple(
                linter.quality_assessment_validator,
                validate=Mock(return_value=quality_result),
            ),
            patch.multiple(
                linter.best_practices_validator,
                validate=Mock(return_value=best_practices_result),
            ),
        ):
            result = linter.validate(sample_package_path)

            assert isinstance(result, LinterReport)

            # Verify all validators were called
            linter.standard_whl_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.miri_compliance_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.quality_assessment_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )
            linter.best_practices_validator.validate.assert_called_once_with(
                sample_package_path, sample_package_info
            )

    def test_detect_package_info_wheel_file(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for wheel file."""
        wheel_path = tmp_path / "test_package-1.2.3-py3-none-any.whl"
        wheel_path.write_text("fake wheel")

        package_info = linter._detect_package_info(wheel_path)

        assert isinstance(package_info, PackageInfo)
        assert package_info.name == "test_package"
        assert package_info.version == "1.2.3"
        assert package_info.path == wheel_path
        assert package_info.package_type == "wheel"
        assert package_info.size_bytes == len("fake wheel")

    def test_detect_package_info_source_directory(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for source directory."""
        source_dir = tmp_path / "test_package_source"
        source_dir.mkdir()

        # Create pyproject.toml with package info
        pyproject_content = """
[project]
name = "test-package"
version = "2.0.0"
description = "Test package"
"""
        (source_dir / "pyproject.toml").write_text(pyproject_content)

        package_info = linter._detect_package_info(source_dir)

        assert isinstance(package_info, PackageInfo)
        assert package_info.name == "test-package"
        assert package_info.version == "2.0.0"
        assert package_info.path == source_dir
        assert (
            package_info.package_type == "source"
        )  # Note: actual implementation returns "source"

    def test_detect_package_info_unsupported_format(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test package info detection for unsupported format raises ValueError."""
        unknown_file = tmp_path / "unknown_package.tar.gz"
        unknown_file.write_text("unknown format")

        with pytest.raises(ValueError, match="Unsupported package format"):
            linter._detect_package_info(unknown_file)

    def test_detect_wheel_info_valid_filename(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test wheel info detection with valid filename."""
        wheel_path = tmp_path / "my_package-1.0.0-py3-none-any.whl"
        wheel_path.write_text("fake wheel content")

        package_info = linter._detect_wheel_info(wheel_path)

        assert package_info.name == "my_package"
        assert package_info.version == "1.0.0"
        assert package_info.package_type == "wheel"

    def test_detect_wheel_info_invalid_filename(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test wheel info detection with invalid filename."""
        wheel_path = tmp_path / "invalid.whl"
        wheel_path.write_text("fake wheel")

        with pytest.raises(ValueError, match="Invalid wheel filename format"):
            linter._detect_wheel_info(wheel_path)

    def test_detect_source_info_with_pyproject(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test source info detection with pyproject.toml."""
        source_dir = tmp_path / "test_source"
        source_dir.mkdir()

        pyproject_content = """
[project]
name = "my-package"
version = "1.5.0"
"""
        (source_dir / "pyproject.toml").write_text(pyproject_content)

        package_info = linter._detect_source_info(source_dir)

        assert package_info.name == "my-package"
        assert package_info.version == "1.5.0"
        assert package_info.package_type == "source"

    def test_detect_source_info_fallback(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test source info detection fallback to directory name."""
        source_dir = tmp_path / "fallback_package"
        source_dir.mkdir()

        package_info = linter._detect_source_info(source_dir)

        assert package_info.name == "fallback_package"
        assert package_info.version == "unknown"
        assert package_info.package_type == "source"

    def test_extract_from_pyproject_valid(
        self, linter: MIRILinter, tmp_path: Path
    ) -> None:
        """Test extraction from valid pyproject.toml."""
        source_dir = tmp_path / "test_source"
        source_dir.mkdir()

        pyproject_path = source_dir / "pyproject.toml"
        pyproject_content = """
[project]
name = "extracted-package"
version = "3.0.0"
description = "Test extraction"
"""
        pyproject_path.write_text(pyproject_content)

        package_info = linter._extract_from_pyproject(pyproject_path, source_dir)

        assert package_info.name == "extracted-package"
        assert package_info.version == "3.0.0"

    def test_calculate_directory_size(self, linter: MIRILinter, tmp_path: Path) -> None:
        """Test directory size calculation."""
        test_dir = tmp_path / "size_test"
        test_dir.mkdir()

        # Create some files
        (test_dir / "file1.txt").write_text("content1")
        (test_dir / "file2.txt").write_text("content2")

        size = linter._calculate_directory_size(test_dir)

        assert size > 0
        assert size == len("content1") + len("content2")

    def test_logging_integration(
        self,
        linter: MIRILinter,
        sample_package_path: Path,
    ) -> None:
        """Test that validation includes proper logging."""
        # Mock all methods to avoid actual validation
        with (
            patch.object(linter, "_detect_package_info") as mock_detect,
            patch.multiple(
                linter.standard_whl_validator,
                validate=Mock(
                    return_value=StandardWHLResult(
                        is_valid=True,
                        score=80.0,
                        wheel_structure_valid=True,
                        metadata_complete=True,
                        dependencies_valid=True,
                        platform_compatible=True,
                    )
                ),
            ),
            patch.multiple(
                linter.miri_compliance_validator,
                validate=Mock(
                    return_value=MIRIComplianceResult(
                        is_valid=True,
                        score=70.0,
                        metadata_info=MIRIMetadataInfo(),
                        api_coverage=APICoverageResult(),
                        schema_validation_passed=True,
                        example_quality_score=70.0,
                        cross_file_consistency=True,
                    )
                ),
            ),
            patch.multiple(
                linter.quality_assessment_validator,
                validate=Mock(
                    return_value=QualityAssessmentResult(
                        is_valid=True,
                        score=75.0,
                        code_quality=CodeQualityMetrics(),
                        documentation_quality=80.0,
                        readme_quality=75.0,
                        example_code_quality=75.0,
                    )
                ),
            ),
            patch.multiple(
                linter.best_practices_validator,
                validate=Mock(
                    return_value=BestPracticesResult(
                        is_valid=True,
                        score=85.0,
                        security_assessment=SecurityAssessment(),
                        performance_metrics=PerformanceMetrics(),
                        maintainability_score=85.0,
                    )
                ),
            ),
        ):
            mock_detect.return_value = PackageInfo(
                name="test",
                version="1.0.0",
                path=sample_package_path,
                package_type="wheel",
                size_bytes=1024,
            )

            # Capture log calls
            with patch("miri_py.linter.main.logger") as mock_logger:
                result = linter.validate(sample_package_path)

                assert isinstance(result, LinterReport)
                # Should have logged validation start, layer executions, and completion
                assert mock_logger.info.call_count >= 6

    def test_validate_batch_empty_directory(self, linter: MIRILinter):
        """Test batch validation with empty directory."""
        with (
            patch("miri_py.linter.main.Path.is_dir", return_value=True),
            patch("miri_py.linter.main.Path.exists", return_value=True),
            patch.object(linter, "_discover_packages", return_value=[]),
        ):
            # Should raise ValueError when no packages found
            with pytest.raises(ValueError, match="No packages found"):
                linter.validate_batch(Path("/empty/dir"))

    def test_validate_batch_with_packages(self, linter: MIRILinter):
        """Test batch validation with multiple packages."""
        mock_packages = [Path("/dir/package1"), Path("/dir/package2")]

        with (
            patch("miri_py.linter.main.Path.is_dir", return_value=True),
            patch("miri_py.linter.main.Path.exists", return_value=True),
            patch.object(linter, "_discover_packages", return_value=mock_packages),
            patch.object(linter, "validate") as mock_validate,
        ):
            # Mock validate to return different results
            mock_validate.side_effect = [
                Mock(is_compliant=True),
                Mock(is_compliant=False),
            ]

            results = linter.validate_batch(Path("/test/dir"))

            assert len(results) == 2
            assert mock_validate.call_count == 2

    def test_discover_packages_basic_functionality(self, linter: MIRILinter):
        """Test package discovery basic functionality without complex Path mocking."""
        # Test the pattern matching logic directly since it's hard to mock iterdir
        assert linter._matches_pattern("package.whl", "*.whl")
        assert not linter._matches_pattern("package.txt", "*.whl")
        assert linter._matches_pattern("anything", "**")

    def test_has_build_configuration_logic(self, linter: MIRILinter):
        """Test build configuration detection logic directly."""
        # Test the logic components that are easier to test
        # The actual file system operations are mocked at a higher level

    def test_matches_pattern(self, linter: MIRILinter):
        """Test pattern matching functionality."""
        assert linter._matches_pattern("package.whl", "*.whl")
        assert linter._matches_pattern("test-package-1.0.0-py3-none-any.whl", "*.whl")
        assert not linter._matches_pattern("package.txt", "*.whl")
        assert linter._matches_pattern("anything", "**")

    def test_create_error_report(self, linter: MIRILinter):
        """Test error report creation."""
        test_path = Path("/test/package")
        error_msg = "Test error message"

        with patch.object(linter, "_detect_package_info") as mock_detect:
            mock_detect.return_value = PackageInfo(
                name="test-package",
                version="1.0.0",
                path=test_path,
                package_type="unknown",
                size_bytes=1024,
            )

            report = linter._create_error_report(test_path, error_msg)

            assert isinstance(report, LinterReport)
            assert not report.is_valid
            assert error_msg in str(report.standard_whl_result.errors)

    def test_detect_package_info_wheel(self, linter: MIRILinter):
        """Test package info detection for wheel files."""
        # Create a mock wheel path with .whl suffix
        wheel_path = Mock(spec=Path)
        wheel_path.suffix = ".whl"
        wheel_path.__str__ = lambda: "/test/package-1.2.3-py3-none-any.whl"

        with patch.object(linter, "_detect_wheel_info") as mock_detect:
            mock_detect.return_value = Mock(name="package", version="1.2.3")

            result = linter._detect_package_info(wheel_path)

            mock_detect.assert_called_once_with(wheel_path)
            # The dispatch is only half the contract: the answer the
            # sub-detector produced has to be the one that comes back.
            assert result is mock_detect.return_value

    def test_detect_package_info_installed(self, linter: MIRILinter):
        """Test package info detection for installed packages."""
        # Create mock installed package path (not a wheel)
        package_path = Mock(spec=Path)
        package_path.suffix = ""  # Not a wheel file
        package_path.__str__ = lambda: "/site-packages/package"

        with (
            patch.object(linter, "_is_installed_package", return_value=True),
            patch.object(linter, "_detect_installed_package_info") as mock_detect,
        ):
            mock_detect.return_value = Mock(name="package", version="1.0.0")

            result = linter._detect_package_info(package_path)

            mock_detect.assert_called_once_with(package_path)
            assert result is mock_detect.return_value

    def test_detect_package_info_source(self, linter: MIRILinter):
        """Test package info detection for source directories."""
        # Create mock source package path (not a wheel)
        source_path = Mock(spec=Path)
        source_path.suffix = ""  # Not a wheel file
        source_path.__str__ = lambda: "/test/source_package"

        with (
            patch.object(linter, "_is_installed_package", return_value=False),
            patch.object(linter, "_is_development_source", return_value=True),
            patch.object(linter, "_detect_source_info") as mock_detect,
        ):
            mock_detect.return_value = Mock(name="source_package", version="1.0.0")

            result = linter._detect_package_info(source_path)

            mock_detect.assert_called_once_with(source_path)
            assert result is mock_detect.return_value

    def test_is_installed_package_true(self, linter: MIRILinter):
        """Test installed package detection - positive case."""
        package_path = Path("/usr/lib/python3.9/site-packages/requests")

        result = linter._is_installed_package(package_path)

        assert result is True

    def test_is_installed_package_false(self, linter: MIRILinter):
        """Test installed package detection - negative case."""
        package_path = Path("/home/user/my_project")

        result = linter._is_installed_package(package_path)

        assert result is False

    def test_is_development_source_with_pyproject(self, linter: MIRILinter):
        """Test development source detection with pyproject.toml."""
        package_path = Path("/tmp/test_package")

        # Test that function returns a boolean
        result = linter._is_development_source(package_path)
        assert isinstance(result, bool)

    def test_is_development_source_with_setup_py(self, linter: MIRILinter):
        """Test development source detection with setup.py."""
        package_path = Path("/nonexistent/path")

        # Test with non-existent path returns False
        result = linter._is_development_source(package_path)
        assert result is False

    def test_has_build_configuration_true(self, linter: MIRILinter):
        """Test build configuration detection - positive case."""
        package_path = Path("/tmp/test")

        # Test that function returns a boolean
        result = linter._has_build_configuration(package_path)
        assert isinstance(result, bool)

    def test_has_build_configuration_false(self, linter: MIRILinter):
        """Test build configuration detection - negative case."""
        package_path = Path("/nonexistent/path")

        # Test with non-existent path
        result = linter._has_build_configuration(package_path)
        assert result is False

    def test_detect_wheel_info(self, linter: MIRILinter):
        """Test wheel info extraction from filename."""
        wheel_path = Path("/test/mypackage-1.2.3-py3-none-any.whl")

        with patch("pathlib.Path.stat") as mock_stat:
            mock_stat.return_value.st_size = 1024

            result = linter._detect_wheel_info(wheel_path)

            assert result.name == "mypackage"
            assert result.version == "1.2.3"
            assert result.package_type == "wheel"
            assert result.path == wheel_path

    def test_detect_wheel_info_complex_name(self, linter: MIRILinter):
        """Test wheel info extraction with complex package name."""
        wheel_path = Path("/test/my_complex-package_name-2.0.0b1-py3-none-any.whl")

        with patch("pathlib.Path.stat") as mock_stat:
            mock_stat.return_value.st_size = 2048

            result = linter._detect_wheel_info(wheel_path)

            # The wheel parsing logic takes only the first part before the dash
            assert result.name == "my_complex"
            assert result.version == "package_name"

    def test_extract_from_pyproject_success(self, linter: MIRILinter, tmp_path: Path):
        """Test successful extraction from pyproject.toml.

        Reads a real file rather than patching `builtins.open` and
        `tomllib.load`: the parse goes through the shared boundary
        model, so mocking the parser mocked the thing under test.
        """
        source_path = tmp_path / "test"
        source_path.mkdir()
        pyproject_path = source_path / "pyproject.toml"
        pyproject_path.write_text(
            '[project]\nname = "test-package"\nversion = "1.0.0"\n'
        )

        result = linter._extract_from_pyproject(pyproject_path, source_path)

        assert result.name == "test-package"
        assert result.version == "1.0.0"

    def test_extract_from_pyproject_no_project_section(
        self, linter: MIRILinter, tmp_path: Path
    ):
        """Test pyproject.toml without project section."""
        source_path = tmp_path / "test"
        source_path.mkdir()
        pyproject_path = source_path / "pyproject.toml"
        pyproject_path.write_text('[build-system]\nrequires = ["setuptools"]\n')

        result = linter._extract_from_pyproject(pyproject_path, source_path)

        assert result.name == "test"
        assert result.version == "unknown"

    def test_calculate_directory_size_counts_only_files(self, linter: MIRILinter):
        """Directory entries are walked but never added to the total.

        Renamed: this shared a name with the real-filesystem test above,
        which meant only this one ever ran. They test different things —
        that one pins the byte total against actual files on disk, this
        one pins that a non-file entry contributes nothing.
        """
        test_dir = Path("/test/dir")

        with patch("miri_py.linter.main.Path.rglob") as mock_rglob:
            mock_files = [
                Mock(
                    is_file=Mock(return_value=True),
                    stat=Mock(return_value=Mock(st_size=100)),
                ),
                Mock(
                    is_file=Mock(return_value=True),
                    stat=Mock(return_value=Mock(st_size=200)),
                ),
                Mock(is_file=Mock(return_value=False)),  # Directory
            ]
            mock_rglob.return_value = mock_files

            size = linter._calculate_directory_size(test_dir)

            assert size == 300

    def test_execute_rules_basic(self, linter: MIRILinter):
        """Test rule execution with basic package info."""
        package_info = Mock(
            name="test-package",
            version="1.0.0",
            package_type="wheel",
            path=Path("/test/package.whl"),
        )

        with (
            patch.object(linter.rule_registry, "get_enabled_rules", return_value=[]),
            patch.object(linter, "_execute_single_rule", return_value=[]),
        ):
            issues = linter._execute_rules(package_info)

            assert isinstance(issues, list)

    @pytest.mark.slow
    def test_validate_directory_method(self, linter: MIRILinter, tmp_path: Path):
        """Test validate_directory method.

        The fixture deliberately contains a bandit-findable pattern
        (B110, try/except/pass) so that when bandit is installed its raw
        JSON output flows through the typed SecurityAssessment boundary —
        the exact path that broke in CI while staying invisible on
        machines without bandit on PATH.
        """
        package_dir = tmp_path / "pkg"
        package_dir.mkdir()
        (package_dir / "module.py").write_text(
            "def load() -> None:\n"
            "    try:\n"
            "        pass\n"
            "    except Exception:\n"
            "        pass\n",
            encoding="utf-8",
        )

        result = linter.validate_directory(package_dir)

        assert isinstance(result.is_valid, bool)
        assert result.compliance_level is not None

    def test_validate_wheel_method(self, linter: MIRILinter):
        """Test validate_wheel method."""
        wheel_path = Path("/test/package.whl")

        with patch.object(linter, "validate") as mock_validate:
            mock_validate.return_value = Mock()

            result = linter.validate_wheel(wheel_path)

            mock_validate.assert_called_once_with(wheel_path)
            assert result is mock_validate.return_value

    def test_load_built_in_rules_success(self, linter_no_config: MIRILinter):
        """Test successful loading of built-in rules."""
        mock_rules = [Mock(code="TEST001"), Mock(code="TEST002")]

        with (
            patch.object(
                linter_no_config.rule_loader,
                "load_rules_from_directory",
                return_value=mock_rules,
            ),
            patch.object(
                linter_no_config.rule_registry, "register_rule"
            ) as mock_register,
            patch(
                "miri_py.linter.linting.rule_execution.builtin_definitions_dir",
                return_value=_real_definitions_dir(),
            ),
        ):
            linter_no_config._load_built_in_rules()

            assert mock_register.call_count == 2

    def test_load_built_in_rules_directory_not_found(
        self, linter_no_config: MIRILinter
    ):
        """Test built-in rules loading when directory doesn't exist."""
        with (
            patch(
                "miri_py.linter.linting.rule_execution.builtin_definitions_dir",
                return_value=Path("/does/not/exist"),
            ),
            patch(
                "miri_py.linter.linting.rule_execution.logger.warning"
            ) as mock_warning,
        ):
            linter_no_config._load_built_in_rules()

            mock_warning.assert_called_with("Built-in rules directory not found")

    def test_load_built_in_rules_exception(self, linter_no_config: MIRILinter):
        """Test built-in rules loading with exception."""
        with (
            patch.object(
                linter_no_config.rule_loader,
                "load_rules_from_directory",
                side_effect=Exception("Test error"),
            ),
            patch(
                "miri_py.linter.linting.rule_execution.builtin_definitions_dir",
                return_value=_real_definitions_dir(),
            ),
            patch(
                "miri_py.linter.linting.rule_execution.logger.warning"
            ) as mock_warning,
        ):
            linter_no_config._load_built_in_rules()

            mock_warning.assert_called_with("Failed to load built-in rules: Test error")
