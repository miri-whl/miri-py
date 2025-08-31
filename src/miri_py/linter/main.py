"""Main MIRI linter orchestrator.

This module provides the primary MIRILinter class that coordinates all validation
layers and produces comprehensive validation reports.
"""

import logging
from pathlib import Path
from typing import List, Optional

from ..core.models import AppConfig
from .models.results import (
    BestPracticesResult,
    ComplianceLevel,
    LinterReport,
    MIRIComplianceResult,
    PackageInfo,
    QualityAssessmentResult,
    StandardWHLResult,
)
from .validators.best_practices import BestPracticesValidator
from .validators.miri_compliance import MIRIComplianceValidator
from .validators.quality_assessment import QualityAssessmentValidator
from .validators.standard_whl import StandardWHLValidator

logger = logging.getLogger(__name__)


class MIRILinter:
    """Comprehensive MIRI linter for Python packages and wheels.

    The MIRILinter orchestrates a 4-layer validation system:
    1. Standard WHL Validation - Industry standard compliance
    2. MIRI Compliance Validation - MIRI Standard compliance
    3. SDK Quality Assessment - Comprehensive quality metrics
    4. Best Practices Validation - Industry best practices

    Example:
        >>> linter = MIRILinter()
        >>> result = linter.validate(Path("package.whl"))
        >>> print(f"Score: {result.overall_score}/100")
        >>> print(f"Level: {result.compliance_level}")
    """

    def __init__(self, config: Optional[AppConfig] = None) -> None:
        """Initialize the MIRI linter.

        Args:
            config: Optional validation configuration
        """
        self.config = config or AppConfig()

        # Initialize validators
        self.standard_whl_validator = StandardWHLValidator(self.config)
        self.miri_compliance_validator = MIRIComplianceValidator(self.config)
        self.quality_assessment_validator = QualityAssessmentValidator(self.config)
        self.best_practices_validator = BestPracticesValidator(self.config)

        logger.info("MIRI linter initialized with 4-layer validation system")

    def validate(self, package_path: Path) -> LinterReport:
        """Validate a Python package or wheel file.

        Performs comprehensive validation across all four layers and generates
        a detailed report with scores, compliance levels, and improvement suggestions.

        Args:
            package_path: Path to package file (.whl) or source directory

        Returns:
            Complete linter report with validation results

        Raises:
            FileNotFoundError: If package path doesn't exist
            ValueError: If package format is not supported
        """
        if not package_path.exists():
            raise FileNotFoundError(f"Package not found: {package_path}")

        logger.info(f"Starting validation of {package_path}")

        # Detect package information
        package_info = self._detect_package_info(package_path)
        logger.info(f"Detected package: {package_info.name} v{package_info.version}")

        # Layer 1: Standard WHL Validation
        logger.info("Running Layer 1: Standard WHL validation")
        standard_whl_result = self.standard_whl_validator.validate(
            package_path, package_info
        )

        # Layer 2: MIRI Compliance Validation
        logger.info("Running Layer 2: MIRI compliance validation")
        miri_compliance_result = self.miri_compliance_validator.validate(
            package_path, package_info
        )

        # Layer 3: SDK Quality Assessment
        logger.info("Running Layer 3: SDK quality assessment")
        quality_assessment_result = self.quality_assessment_validator.validate(
            package_path, package_info
        )

        # Layer 4: Best Practices Validation
        logger.info("Running Layer 4: Best practices validation")
        best_practices_result = self.best_practices_validator.validate(
            package_path, package_info
        )

        # Create comprehensive report
        report = LinterReport(
            package_info=package_info,
            overall_score=0.0,  # Will be calculated
            compliance_level=ComplianceLevel.NONE,  # Will be determined
            standard_whl_result=standard_whl_result,
            miri_compliance_result=miri_compliance_result,
            quality_assessment_result=quality_assessment_result,
            best_practices_result=best_practices_result,
        )

        # Calculate overall score and compliance level
        report.overall_score = report.calculate_overall_score()
        report.compliance_level = ComplianceLevel.from_percentage(report.overall_score)

        # Generate improvement suggestions
        report.improvement_suggestions = report.generate_improvement_suggestions()

        logger.info(
            f"Validation complete. Overall score: {report.overall_score:.1f}/100 ({report.compliance_level})"
        )

        return report

    def validate_directory(self, directory_path: Path) -> LinterReport:
        """Validate a source directory (not a built wheel).

        Args:
            directory_path: Path to source directory

        Returns:
            Linter report for source directory
        """
        if not directory_path.is_dir():
            raise ValueError(f"Path is not a directory: {directory_path}")

        return self.validate(directory_path)

    def validate_wheel(self, wheel_path: Path) -> LinterReport:
        """Validate a wheel file (.whl).

        Performs comprehensive validation of a built wheel file including
        structure validation, metadata compliance, and quality assessment.

        Args:
            wheel_path: Path to wheel file (.whl extension)

        Returns:
            LinterReport: Complete validation report with scores and recommendations

        Raises:
            FileNotFoundError: If wheel file doesn't exist
            ValueError: If file is not a valid wheel format

        Example:
            >>> linter = MIRILinter()
            >>> report = linter.validate_wheel(Path("package-1.0.0-py3-none-any.whl"))
            >>> print(f"Wheel score: {report.overall_score}/100")
        """
        if not wheel_path.suffix == ".whl":
            raise ValueError(f"File is not a wheel: {wheel_path}")

        return self.validate(wheel_path)

    def validate_batch(
        self, directory_path: Path, include_pattern: str = "*"
    ) -> List[LinterReport]:
        """Validate multiple packages in a directory.

        Args:
            directory_path: Path to directory containing packages
            include_pattern: Glob pattern for package selection (default: "*")

        Returns:
            List of linter reports for each validated package

        Raises:
            FileNotFoundError: If directory doesn't exist
            ValueError: If no packages found
        """
        if not directory_path.exists() or not directory_path.is_dir():
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        logger.info(f"Starting batch validation of {directory_path}")

        # Discover packages in directory
        packages = self._discover_packages(directory_path, include_pattern)

        if not packages:
            raise ValueError(
                f"No packages found in {directory_path} matching pattern '{include_pattern}'"
            )

        logger.info(f"Found {len(packages)} packages to validate")

        # Validate each package
        reports = []
        for i, package_path in enumerate(packages, 1):
            logger.info(f"Validating package {i}/{len(packages)}: {package_path.name}")

            try:
                report = self.validate(package_path)
                reports.append(report)
            except Exception as e:
                logger.error(f"Failed to validate {package_path}: {e}")
                # Create error report
                error_report = self._create_error_report(package_path, str(e))
                reports.append(error_report)

        logger.info(f"Batch validation complete. Processed {len(reports)} packages")
        return reports

    def _discover_packages(
        self, directory_path: Path, include_pattern: str
    ) -> List[Path]:
        """Discover packages in a directory.

        Args:
            directory_path: Directory to search
            include_pattern: Pattern for package selection

        Returns:
            List of package paths found
        """
        packages = []

        try:
            # Look for wheel files
            wheel_files = list(directory_path.glob(f"{include_pattern}.whl"))
            packages.extend(wheel_files)

            # Look for package directories
            for item in directory_path.iterdir():
                if item.is_dir() and item.name != "__pycache__":
                    # Check if it matches the pattern
                    if self._matches_pattern(item.name, include_pattern):
                        # Skip common non-package directories and metadata directories
                        if item.name not in [
                            ".git",
                            ".vscode",
                            ".idea",
                            "node_modules",
                            "__pycache__",
                        ] and not item.name.endswith((".dist-info", ".egg-info")):
                            packages.append(item)

            # Sort packages for consistent ordering
            packages.sort(key=lambda p: p.name.lower())

        except Exception as e:
            logger.warning(f"Error discovering packages in {directory_path}: {e}")

        return packages

    def _matches_pattern(self, name: str, pattern: str) -> bool:
        """Check if name matches glob pattern.

        Args:
            name: Name to check
            pattern: Glob pattern

        Returns:
            True if name matches pattern
        """
        import fnmatch

        return fnmatch.fnmatch(name, pattern)

    def _create_error_report(
        self, package_path: Path, error_message: str
    ) -> LinterReport:
        """Create an error report for a failed validation.

        Args:
            package_path: Path to package that failed
            error_message: Error message

        Returns:
            LinterReport with error information
        """
        from .models.results import (
            APICoverageResult,
            BestPracticesResult,
            CodeQualityMetrics,
            MIRIComplianceResult,
            MIRIMetadataInfo,
            PerformanceMetrics,
            QualityAssessmentResult,
            SecurityAssessment,
        )

        # Create minimal package info
        package_info = PackageInfo(
            name=package_path.name,
            version="unknown",
            path=package_path,
            package_type="error",
            size_bytes=0,
        )

        # Create failed results for all layers
        standard_result = StandardWHLResult(
            is_valid=False,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )
        standard_result.add_error(f"Validation failed: {error_message}")

        miri_result = MIRIComplianceResult(
            is_valid=False,
            score=0.0,
            metadata_info=MIRIMetadataInfo(),
            api_coverage=APICoverageResult(),
            schema_validation_passed=False,
            example_quality_score=0.0,
            cross_file_consistency=False,
        )
        miri_result.add_error("MIRI validation skipped due to error")

        quality_result = QualityAssessmentResult(
            is_valid=False,
            score=0.0,
            code_quality=CodeQualityMetrics(),
            documentation_quality=0.0,
            readme_quality=0.0,
            example_code_quality=0.0,
        )
        quality_result.add_error("Quality assessment skipped due to error")

        best_practices_result = BestPracticesResult(
            is_valid=False,
            score=0.0,
            security_assessment=SecurityAssessment(),
            performance_metrics=PerformanceMetrics(),
            maintainability_score=0.0,
        )
        best_practices_result.add_error(
            "Best practices validation skipped due to error"
        )

        return LinterReport(
            package_info=package_info,
            standard_whl_result=standard_result,
            miri_compliance_result=miri_result,
            quality_assessment_result=quality_result,
            best_practices_result=best_practices_result,
            overall_score=0.0,
            compliance_level=ComplianceLevel.NONE,
        )

    def _detect_package_info(self, package_path: Path) -> PackageInfo:
        """Detect package information from path with enhanced type detection.

        Args:
            package_path: Path to package file or directory

        Returns:
            Package information with proper type classification
        """
        if package_path.is_file() and package_path.suffix == ".whl":
            return self._detect_wheel_info(package_path)
        elif package_path.is_dir():
            # Enhanced directory type detection
            if self._is_installed_package(package_path):
                return self._detect_installed_package_info(package_path)
            elif self._is_development_source(package_path):
                return self._detect_source_info(package_path)
            else:
                # Fallback to basic source detection
                return self._detect_source_info(package_path)
        else:
            raise ValueError(f"Unsupported package format: {package_path}")

    def _is_installed_package(self, package_path: Path) -> bool:
        """Check if path is an installed package (e.g., in site-packages).

        Args:
            package_path: Path to check

        Returns:
            True if this appears to be an installed package
        """
        # Check if path is in site-packages or similar
        path_str = str(package_path)
        site_indicators = ["site-packages", "dist-packages", ".venv", "venv"]

        if any(indicator in path_str for indicator in site_indicators):
            return True

        # Check for .dist-info or .egg-info directories (installed package indicators)
        if package_path.is_dir():
            for item in package_path.parent.iterdir():
                if item.is_dir() and (
                    item.name.endswith(".dist-info") or item.name.endswith(".egg-info")
                ):
                    # Check if the package name matches
                    package_name = package_path.name
                    if item.name.startswith(package_name.replace("-", "_")):
                        return True

        return False

    def _is_development_source(self, package_path: Path) -> bool:
        """Check if path is a development source directory.

        Args:
            package_path: Path to check

        Returns:
            True if this appears to be a development source directory
        """
        if not package_path.is_dir():
            return False

        # Check for build configuration files
        build_files = [
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "Cargo.toml",  # Rust projects with Python bindings
            "CMakeLists.txt",  # C/C++ projects with Python bindings
        ]

        return any((package_path / build_file).exists() for build_file in build_files)

    def _has_build_configuration(self, package_path: Path) -> bool:
        """Check if directory has build configuration files.

        Args:
            package_path: Path to check

        Returns:
            True if build configuration is present
        """
        if not package_path.is_dir():
            return False

        config_files = [
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "requirements.txt",
            "Pipfile",
            "poetry.lock",
        ]

        return any(
            (package_path / config_file).exists() for config_file in config_files
        )

    def _detect_installed_package_info(self, package_path: Path) -> PackageInfo:
        """Extract package information from installed package directory.

        Args:
            package_path: Path to installed package directory

        Returns:
            Package information for installed package
        """
        package_name = package_path.name
        package_version = "unknown"

        # Try to find .dist-info or .egg-info directory
        if package_path.parent.exists():
            for item in package_path.parent.iterdir():
                if item.is_dir() and (
                    item.name.endswith(".dist-info") or item.name.endswith(".egg-info")
                ):
                    # Parse package name and version from dist-info name
                    dist_name = item.name
                    if item.name.endswith(".dist-info"):
                        dist_name = dist_name[:-10]  # Remove .dist-info
                    elif item.name.endswith(".egg-info"):
                        dist_name = dist_name[:-9]  # Remove .egg-info

                    # Try to parse name-version format
                    parts = dist_name.split("-")
                    if len(parts) >= 2:
                        candidate_name = parts[0]
                        candidate_version = parts[1]

                        # Check if name matches (accounting for name normalization)
                        normalized_package = package_name.replace("-", "_").lower()
                        normalized_candidate = candidate_name.replace("-", "_").lower()

                        if normalized_package == normalized_candidate:
                            package_name = candidate_name
                            package_version = candidate_version
                            break

        return PackageInfo(
            name=package_name,
            version=package_version,
            path=package_path,
            package_type="installed_package",
            size_bytes=self._calculate_directory_size(package_path),
        )

    def _detect_wheel_info(self, wheel_path: Path) -> PackageInfo:
        """Extract package information from wheel filename.

        Wheel filename format: {name}-{version}(-{build tag})?-{python tag}-{abi tag}-{platform tag}.whl

        Args:
            wheel_path: Path to wheel file

        Returns:
            Package information extracted from wheel
        """
        filename = wheel_path.stem  # Remove .whl extension
        parts = filename.split("-")

        if len(parts) < 5:
            raise ValueError(f"Invalid wheel filename format: {wheel_path.name}")

        name = parts[0]
        version = parts[1]

        # Handle build tags (optional)
        if len(parts) > 5:
            # Build tag present, adjust indices
            version = parts[1]

        return PackageInfo(
            name=name,
            version=version,
            path=wheel_path,
            package_type="wheel",
            size_bytes=wheel_path.stat().st_size,
        )

    def _detect_source_info(self, source_path: Path) -> PackageInfo:
        """Extract package information from source directory.

        Args:
            source_path: Path to source directory

        Returns:
            Package information extracted from source
        """
        # Try to find pyproject.toml first
        pyproject_path = source_path / "pyproject.toml"
        if pyproject_path.exists():
            return self._extract_from_pyproject(pyproject_path, source_path)

        # Fallback to setup.py
        setup_path = source_path / "setup.py"
        if setup_path.exists():
            return self._extract_from_setup_py(setup_path, source_path)

        # Fallback to directory name
        return PackageInfo(
            name=source_path.name,
            version="unknown",
            path=source_path,
            package_type="source",
            size_bytes=self._calculate_directory_size(source_path),
        )

    def _extract_from_pyproject(
        self, pyproject_path: Path, source_path: Path
    ) -> PackageInfo:
        """Extract package info from pyproject.toml.

        Args:
            pyproject_path: Path to pyproject.toml
            source_path: Path to source directory

        Returns:
            Package information from pyproject.toml
        """
        try:
            import tomllib
        except ImportError:
            # Python < 3.11 fallback
            try:
                import tomli as tomllib  # type: ignore
            except ImportError:
                logger.warning("No TOML parser available, using directory name")
                return PackageInfo(
                    name=source_path.name,
                    version="unknown",
                    path=source_path,
                    package_type="source",
                    size_bytes=self._calculate_directory_size(source_path),
                )

        try:
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)

            project = data.get("project", {})
            name = project.get("name", source_path.name)
            version = project.get("version", "unknown")

            return PackageInfo(
                name=name,
                version=version,
                path=source_path,
                package_type="source",
                size_bytes=self._calculate_directory_size(source_path),
            )
        except Exception as e:
            logger.warning(f"Failed to parse pyproject.toml: {e}")
            return PackageInfo(
                name=source_path.name,
                version="unknown",
                path=source_path,
                package_type="source",
                size_bytes=self._calculate_directory_size(source_path),
            )

    def _extract_from_setup_py(
        self, setup_path: Path, source_path: Path
    ) -> PackageInfo:
        """Extract package info from setup.py (basic extraction).

        Args:
            setup_path: Path to setup.py
            source_path: Path to source directory

        Returns:
            Package information from setup.py
        """
        # For now, just use directory name as parsing setup.py is complex
        # In a full implementation, we could use ast to parse setup.py safely
        logger.info("Found setup.py, using directory name for package info")

        return PackageInfo(
            name=source_path.name,
            version="unknown",
            path=source_path,
            package_type="source",
            size_bytes=self._calculate_directory_size(source_path),
        )

    def _calculate_directory_size(self, directory: Path) -> int:
        """Calculate total size of directory in bytes.

        Args:
            directory: Directory to calculate size for

        Returns:
            Total size in bytes
        """
        total_size = 0
        try:
            for file_path in directory.rglob("*"):
                if file_path.is_file():
                    total_size += file_path.stat().st_size
        except (OSError, PermissionError) as e:
            logger.warning(f"Could not calculate directory size: {e}")

        return total_size
