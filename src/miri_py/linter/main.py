"""Main MIRI linter orchestrator.

This module provides the primary MIRILinter class that coordinates all validation
layers and produces comprehensive validation reports.
"""

import logging
from pathlib import Path
from typing import Optional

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

        Args:
            wheel_path: Path to wheel file

        Returns:
            Linter report for wheel file
        """
        if not wheel_path.suffix == ".whl":
            raise ValueError(f"File is not a wheel: {wheel_path}")

        return self.validate(wheel_path)

    def _detect_package_info(self, package_path: Path) -> PackageInfo:
        """Detect package information from path.

        Args:
            package_path: Path to package file or directory

        Returns:
            Package information
        """
        if package_path.is_file() and package_path.suffix == ".whl":
            return self._detect_wheel_info(package_path)
        elif package_path.is_dir():
            return self._detect_source_info(package_path)
        else:
            raise ValueError(f"Unsupported package format: {package_path}")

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
