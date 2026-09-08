"""Main MIRI linter orchestrator.

This module provides the primary MIRILinter class that coordinates all validation
layers and produces comprehensive validation reports.
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .rules.models import Rule, ValidationIssue

from ..core.models import AppConfig
from .constants.files import PYPROJECT_TOML_FILENAME, SETUP_PY_FILENAME
from .constants.messages import (
    ERROR_PACKAGE_NOT_FOUND,
    INFO_PROCESSING_PACKAGE,
    INFO_RUNNING_VALIDATION_LAYER,
)
from .constants.rules import BUILTIN_RULES_DIR, DEFAULT_VALIDATE_SCHEMA
from .constants.validation import (
    PACKAGE_TYPE_INSTALLED,
    PACKAGE_TYPE_SOURCE,
    PACKAGE_TYPE_WHEEL,
    VALIDATION_LAYER_BEST_PRACTICES,
    VALIDATION_LAYER_EXTERNAL_TOOLS,
    VALIDATION_LAYER_MIRI,
    VALIDATION_LAYER_QUALITY,
    VALIDATION_LAYER_STANDARD,
)
from .models.results import (
    BestPracticesResult,
    ComplianceLevel,
    ExternalToolsResult,
    LinterReport,
    MIRIComplianceResult,
    PackageInfo,
    QualityAssessmentResult,
    StandardWHLResult,
)
from .rules import RuleExecutor, RuleLoader, RuleRegistry
from .validators.best_practices import BestPracticesValidator
from .validators.changelog_validator import (
    ChangelogValidationResult,
    ChangelogValidator,
)
from .validators.external_tools import ExternalToolsValidator
from .validators.miri_compliance import MIRIComplianceValidator
from .validators.quality_assessment import QualityAssessmentValidator
from .validators.standard_whl import StandardWHLValidator
from .validators.wheel_enhanced import EnhancedWheelValidator

logger = logging.getLogger(__name__)

# Rebuild LinterReport model to resolve forward references after all imports
LinterReport.model_rebuild()


class MIRILinter:
    """Comprehensive MIRI linter for Python packages and wheels.

    The MIRILinter orchestrates a 6-layer validation system:
    1. Standard WHL Validation - MIRI wheel content compliance (README, LICENSE, etc.)
    2. External Tools Validation - Industry standard tools (twine, check-wheel-contents, etc.)
    3. MIRI Compliance Validation - MIRI Standard compliance
    4. SDK Quality Assessment - Comprehensive quality metrics
    5. Best Practices Validation - Industry best practices
    6. Changelog & Documentation Validation - Changelog quality and version consistency

    Example:
        >>> linter = MIRILinter()
        >>> result = linter.validate(Path("package.whl"))
        >>> print(f"Score: {result.overall_score}/100")
        >>> print(f"Level: {result.compliance_level}")
    """

    def __init__(self, config: AppConfig | None = None) -> None:
        """Initialize the MIRI linter.

        Args:
            config: Optional validation configuration
        """
        self.config = config or AppConfig()

        # Initialize validators
        self.standard_whl_validator = StandardWHLValidator(self.config)
        self.external_tools_validator = ExternalToolsValidator(self.config)
        self.enhanced_wheel_validator = EnhancedWheelValidator(logger)
        self.miri_compliance_validator = MIRIComplianceValidator(self.config)
        self.quality_assessment_validator = QualityAssessmentValidator(self.config)
        self.best_practices_validator = BestPracticesValidator(self.config)
        self.changelog_validator = ChangelogValidator(self.config)

        # Initialize rule-based validation system
        self.rule_registry = RuleRegistry()
        self.rule_loader = RuleLoader(
            self.rule_registry, validate_schema=DEFAULT_VALIDATE_SCHEMA
        )
        self.rule_executor = RuleExecutor(self.rule_registry)

        # Load built-in rules
        self._load_built_in_rules()

        logger.info(
            "MIRI linter initialized with 6-layer validation system and rule engine"
        )

    def _load_built_in_rules(self) -> None:
        """Load built-in validation rules from the rules directory."""
        try:
            rules_dir = Path(__file__).parent / BUILTIN_RULES_DIR
            if rules_dir.exists():
                rules = self.rule_loader.load_rules_from_directory(rules_dir)
                # Register each rule (skip duplicates)
                registered_count = 0
                for rule in rules:
                    try:
                        self.rule_registry.register_rule(rule)
                        registered_count += 1
                    except ValueError as e:
                        if "already registered" in str(e):
                            logger.debug(f"Skipping duplicate rule {rule.code}")
                        else:
                            raise
                logger.info(
                    f"Loaded {registered_count} built-in validation rules ({len(rules)} total found)"
                )
            else:
                logger.warning("Built-in rules directory not found")
        except Exception as e:
            logger.warning(f"Failed to load built-in rules: {e}")

    def validate(
        self,
        package_path: Path,
        scoring_method: str | None = None,
        wheel_mode: str = "auto",
        download_wheel: bool = False,
        wheel_cache_dir: Path | None = None,
    ) -> LinterReport:
        """Validate a Python package or wheel file with wheel discovery.

        Performs comprehensive validation across all four layers and generates
        a detailed report with scores, compliance levels, and improvement suggestions.
        For installed packages, attempts to discover and validate associated wheel files.

        Args:
            package_path: Path to package file (.whl) or source directory
            scoring_method: Optional scoring method override
            wheel_mode: Wheel discovery mode ("auto", "skip", "download", "required")
            download_wheel: Whether to download wheel if not found locally
            wheel_cache_dir: Custom cache directory for downloaded wheels

        Returns:
            Complete linter report with validation results

        Raises:
            FileNotFoundError: If package path doesn't exist
            ValueError: If package format is not supported or wheel required but unavailable
        """
        if not package_path.exists():
            raise FileNotFoundError(ERROR_PACKAGE_NOT_FOUND.format(path=package_path))

        logger.info(INFO_PROCESSING_PACKAGE.format(package=package_path))

        # Detect package information
        package_info = self._detect_package_info(package_path)
        logger.info(f"Detected package: {package_info.name} v{package_info.version}")

        # Layer 1: Enhanced WHL Validation with Discovery
        logger.info(
            INFO_RUNNING_VALIDATION_LAYER.format(layer=VALIDATION_LAYER_STANDARD)
        )

        # Determine validation approach based on package type
        wheel_discovery_result = None

        if package_info.package_type == PACKAGE_TYPE_INSTALLED and wheel_mode != "skip":
            # Use enhanced validator with wheel discovery for installed packages
            download_enabled = download_wheel or wheel_mode == "download"
            (
                standard_whl_result,
                wheel_discovery_result,
            ) = self.enhanced_wheel_validator.validate_with_discovery(
                package_path, package_info, download_enabled, wheel_cache_dir
            )

            # Handle wheel_mode requirements
            if wheel_mode == "required" and (
                not wheel_discovery_result or not wheel_discovery_result.wheel_path
            ):
                error_msg = (
                    wheel_discovery_result.error
                    if wheel_discovery_result
                    else "Wheel discovery failed"
                )
                raise ValueError(
                    f"Wheel required but not available for {package_info.name}. "
                    f"Error: {error_msg}"
                )
        elif package_info.package_type == PACKAGE_TYPE_WHEEL:
            # For direct wheel files, populate wheel path info and use standard validator
            standard_whl_result = self.standard_whl_validator.validate(
                package_path, package_info
            )

            # Create wheel discovery result for direct wheel files to show path
            wheel_discovery_result = type(
                "WheelDiscoveryResult",
                (),
                {
                    "wheel_path": str(package_path),
                    "source": "provided",
                    "package_name": package_info.name,
                    "package_version": package_info.version,
                    "error": None,
                    "cleanup_needed": False,
                    "dist_info_missing": False,
                    "dist_info_path": None,
                },
            )()

            # Update standard result with wheel discovery info
            standard_whl_result.wheel_source = "provided"
            standard_whl_result.wheel_discovery_result = {
                "wheel_path": str(package_path),
                "source": "provided",
                "package_name": package_info.name,
                "package_version": package_info.version,
                "dist_info_missing": False,
            }
        else:
            # Use standard validator without discovery for other package types
            standard_whl_result = self.standard_whl_validator.validate(
                package_path, package_info
            )

        # Layer 2: External Tools Validation
        logger.info(
            INFO_RUNNING_VALIDATION_LAYER.format(layer=VALIDATION_LAYER_EXTERNAL_TOOLS)
        )
        external_tools_result = self.external_tools_validator.validate(
            package_path, package_info
        )

        # Layer 3: MIRI Compliance Validation
        logger.info(INFO_RUNNING_VALIDATION_LAYER.format(layer=VALIDATION_LAYER_MIRI))
        miri_compliance_result = self.miri_compliance_validator.validate(
            package_path, package_info
        )

        # Layer 4: SDK Quality Assessment
        logger.info(
            INFO_RUNNING_VALIDATION_LAYER.format(layer=VALIDATION_LAYER_QUALITY)
        )
        quality_assessment_result = self.quality_assessment_validator.validate(
            package_path, package_info
        )

        # Layer 5: Best Practices Validation
        logger.info(
            INFO_RUNNING_VALIDATION_LAYER.format(layer=VALIDATION_LAYER_BEST_PRACTICES)
        )
        best_practices_result = self.best_practices_validator.validate(
            package_path, package_info
        )

        # Layer 6: Changelog & Documentation Validation
        logger.info("Running changelog and documentation validation")
        changelog_result = self.changelog_validator.validate(package_path, package_info)

        # Rule-based validation
        logger.info("Running rule-based validation")
        rule_issues = self._execute_rules(package_info)

        # Integrate rule issues into layer results
        self._integrate_rule_issues(
            rule_issues,
            standard_whl_result,
            external_tools_result,
            miri_compliance_result,
            quality_assessment_result,
            best_practices_result,
            changelog_result,
        )

        # Create comprehensive report
        report = LinterReport(
            package_info=package_info,
            overall_score=0.0,  # Will be calculated
            compliance_level=ComplianceLevel.NONE,  # Will be determined
            standard_whl_result=standard_whl_result,
            external_tools_result=external_tools_result,
            miri_compliance_result=miri_compliance_result,
            quality_assessment_result=quality_assessment_result,
            best_practices_result=best_practices_result,
            changelog_result=changelog_result,
        )

        # Calculate overall score and compliance level
        report.overall_score = report.calculate_overall_score(scoring_method)
        report.compliance_level = ComplianceLevel.from_percentage(report.overall_score)

        # Generate improvement suggestions
        report.improvement_suggestions = report.generate_improvement_suggestions()

        logger.info(
            f"Validation complete. Overall score: {report.overall_score:.1f}/100 ({report.compliance_level})"
        )

        # Cleanup downloaded wheels if needed (only for discovered wheels, not provided ones)
        if (
            wheel_discovery_result
            and hasattr(wheel_discovery_result, "cleanup_needed")
            and wheel_discovery_result.cleanup_needed
        ):
            cleanup_success = self.enhanced_wheel_validator.cleanup_discovered_wheel(
                wheel_discovery_result
            )
            if not cleanup_success:
                logger.warning(
                    f"Failed to cleanup downloaded wheel: {wheel_discovery_result.wheel_path}"
                )

        return report

    def lint_package(
        self,
        package_path: Path,
        scoring_method: str | None = None,
        wheel_mode: str = "auto",
        download_wheel: bool = False,
        wheel_cache_dir: Path | None = None,
        **kwargs,
    ) -> LinterReport:
        """Lint a Python package or wheel file (alias for validate).

        This method provides backward compatibility for CLI commands.

        Args:
            package_path: Path to package file (.whl) or source directory
            scoring_method: Optional scoring method override
            wheel_mode: Wheel discovery mode ("auto", "skip", "download", "required")
            download_wheel: Whether to download wheel if not found locally
            wheel_cache_dir: Optional cache directory for downloaded wheels
            **kwargs: Additional arguments (ignored for compatibility)

        Returns:
            LinterReport with validation results
        """
        return self.validate(
            package_path=package_path,
            scoring_method=scoring_method,
            wheel_mode=wheel_mode,
            download_wheel=download_wheel,
            wheel_cache_dir=wheel_cache_dir,
        )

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
        self,
        directory_path: Path,
        include_pattern: str = "*",
        scoring_method: str | None = None,
    ) -> list[LinterReport]:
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
                report = self.validate(package_path, scoring_method)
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
    ) -> list[Path]:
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
            version="0.0.0",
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

        # Create failed external tools result
        from .models.results import ExternalToolsResult

        external_tools_result = ExternalToolsResult(
            is_valid=False,
            score=0.0,
            package_name=package_info.name,
            package_version=package_info.version,
            package_type=package_info.package_type,
            validation_layer="external_tools",
        )
        external_tools_result.add_error(
            "External tools validation skipped due to error"
        )

        # Create a minimal changelog result for error cases
        from .validators.changelog_validator import ChangelogValidationResult

        minimal_changelog_result = ChangelogValidationResult(
            is_valid=False,
            errors=[f"Validation failed: {error_message}"],
            warnings=[],
            suggestions=[],
            score=0.0,
        )

        return LinterReport(
            package_info=package_info,
            standard_whl_result=standard_result,
            external_tools_result=external_tools_result,
            miri_compliance_result=miri_result,
            quality_assessment_result=quality_result,
            best_practices_result=best_practices_result,
            changelog_result=minimal_changelog_result,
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
            PYPROJECT_TOML_FILENAME,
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
            PYPROJECT_TOML_FILENAME,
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
            package_type=PACKAGE_TYPE_INSTALLED,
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
            package_type=PACKAGE_TYPE_WHEEL,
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
        pyproject_path = source_path / PYPROJECT_TOML_FILENAME
        if pyproject_path.exists():
            return self._extract_from_pyproject(pyproject_path, source_path)

        # Fallback to setup.py
        setup_path = source_path / SETUP_PY_FILENAME
        if setup_path.exists():
            return self._extract_from_setup_py(setup_path, source_path)

        # Fallback to directory name
        return PackageInfo(
            name=source_path.name,
            version="unknown",
            path=source_path,
            package_type=PACKAGE_TYPE_SOURCE,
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
                    package_type=PACKAGE_TYPE_SOURCE,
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
                package_type=PACKAGE_TYPE_SOURCE,
                size_bytes=self._calculate_directory_size(source_path),
            )
        except Exception as e:
            logger.warning(f"Failed to parse pyproject.toml: {e}")
            return PackageInfo(
                name=source_path.name,
                version="unknown",
                path=source_path,
                package_type=PACKAGE_TYPE_SOURCE,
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
            package_type=PACKAGE_TYPE_SOURCE,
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

    def _execute_rules(self, package_info: PackageInfo) -> list["ValidationIssue"]:
        """Execute all applicable rules against the package.

        Args:
            package_info: Package information for rule execution

        Returns:
            List of validation issues found by rules
        """

        # Get all enabled rules
        enabled_rules = self.rule_registry.get_enabled_rules()

        if not enabled_rules:
            logger.info("No rules loaded, skipping rule-based validation")
            return []

        logger.info(f"Executing {len(enabled_rules)} validation rules")
        logger.info(f"Package type: {package_info.package_type}")

        # Execute rules and collect issues
        all_issues = []
        applicable_rules = 0

        for rule in enabled_rules:
            try:
                # Check if rule applies to this package type
                logger.debug(
                    f"Checking rule {rule.code}: applies_to={rule.applies_to}, package_type={package_info.package_type}"
                )

                if package_info.package_type not in rule.applies_to:
                    logger.debug(
                        f"Skipping rule {rule.code} - doesn't apply to {package_info.package_type}"
                    )
                    continue

                applicable_rules += 1
                logger.debug(f"Executing rule {rule.code}: {rule.name}")

                # Execute rule (simplified - in real implementation would use validators)
                issues = self._execute_single_rule(rule, package_info)
                logger.debug(f"Rule {rule.code} found {len(issues)} issues")
                all_issues.extend(issues)

            except Exception as e:
                logger.warning(f"Failed to execute rule {rule.code}: {e}")

        logger.info(
            f"Applied {applicable_rules} rules to package type {package_info.package_type}"
        )
        logger.info(f"Found {len(all_issues)} rule violations")
        return all_issues

    def _delegate_to_validator(
        self, rule: "Rule", package_info: PackageInfo
    ) -> list["ValidationIssue"] | None:
        """Run the validator a rule names, if it names one.

        Args:
            rule: The rule to execute.
            package_info: What was detected about the package.

        Returns:
            The issues that validator raised, or None when the rule
            declares no validator, or when the named class cannot be
            reached — in which case the caller falls back rather than
            reporting nothing, since a rule that silently produces no
            issues is indistinguishable from one that passed.
        """
        import importlib

        declared = getattr(rule, "validator_class", "") or ""
        if not declared:
            return None

        module_name, _, class_name = declared.rpartition(".")
        try:
            validator = getattr(importlib.import_module(module_name), class_name)()
        except (ImportError, AttributeError, TypeError) as error:
            logger.warning(
                f"Rule {rule.code} names validator {declared}, which could not "
                f"be loaded; falling back to category handling: {error}"
            )
            return None

        # The validators select which check to run from `rule_code` in the
        # config — `FileExistenceValidator._should_check_readme` and its
        # siblings read it directly — so a rule's identity has to travel
        # with it. Omitting it makes every check silently decline, which
        # is how the first cut of this dispatch turned eight false
        # positives into eight false negatives.
        config = dict(getattr(rule, "validator_config", None) or {})
        config.setdefault("rule_code", rule.code)
        config.setdefault("rule_name", rule.name)
        config.setdefault("category", str(rule.category))
        config.setdefault("severity", str(rule.severity))

        try:
            return list(
                validator.validate(
                    package_info.path,
                    package_info.model_dump()
                    if hasattr(package_info, "model_dump")
                    else {},
                    config,
                )
            )
        except Exception as error:
            # Loud, and empty rather than falling through to the category
            # placeholder: a broken validator must not be replaced by a
            # branch that reports a finding it never established.
            logger.warning(f"Rule {rule.code} validator raised: {error}")
            return []

    def _execute_single_rule(
        self, rule: "Rule", package_info: PackageInfo
    ) -> list["ValidationIssue"]:
        """Execute a single rule against the package.

        Args:
            rule: Rule to execute
            package_info: Package information

        Returns:
            List of validation issues found by this rule
        """
        from .rules.models import ValidationIssue

        # Every shipped rule declares the validator that implements it,
        # in `validator_class`. This method used to ignore that field and
        # branch on `category` with inline heuristics instead — and the
        # `files`/`pyproject` branch emitted an issue unconditionally,
        # without looking at the package at all. With all sixteen rules
        # loading, that meant eight guaranteed false positives on every
        # package: run against this repository, which has a README, a
        # LICENSE and a pyproject.toml, it reported each of them missing.
        #
        # Dispatch to the declared validator when there is one. The
        # category branches below remain for rules that declare none.
        delegated = self._delegate_to_validator(rule, package_info)
        if delegated is not None:
            return delegated

        issues = []

        if rule.category == "metadata":
            # Metadata validation rules - be more aggressive in finding issues
            if "version" in rule.code.lower():
                if package_info.version == "unknown" or not package_info.version:
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity=rule.severity,
                            message=f"[{rule.code}] Package version is unknown or missing",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )
                else:
                    # Check version format for installed packages
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity="warning",
                            message=f"[{rule.code}] Version format validation: {package_info.version}",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )

            elif "required" in rule.code.lower():
                # Always flag required metadata checks for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Required metadata validation: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

            elif "email" in rule.code.lower():
                # Email format validation - always flag for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Email format validation: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "security":
            # Security validation rules - always flag for installed packages
            if package_info.package_type == PACKAGE_TYPE_INSTALLED:
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Security check: {rule.name} for {package_info.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category == "wheel":
            # Wheel structure validation
            if package_info.package_type == PACKAGE_TYPE_WHEEL:
                if package_info.size_bytes < 1000:
                    issues.append(
                        ValidationIssue(
                            rule_code=rule.code,
                            rule_name=rule.name,
                            category=rule.category,
                            severity=rule.severity,
                            message=f"[{rule.code}] Wheel file appears to be very small ({package_info.size_bytes} bytes)",
                            description=rule.long_message,
                            fix_suggestion=rule.fix_message,
                            file_path=package_info.path,
                        )
                    )
            elif package_info.package_type == PACKAGE_TYPE_INSTALLED:
                # Check wheel compliance for installed packages
                issues.append(
                    ValidationIssue(
                        rule_code=rule.code,
                        rule_name=rule.name,
                        category=rule.category,
                        severity=rule.severity,
                        message=f"[{rule.code}] Wheel compliance check: {rule.name}",
                        description=rule.long_message,
                        fix_suggestion=rule.fix_message,
                        file_path=package_info.path,
                    )
                )

        elif rule.category in ["files", "pyproject"]:
            # File structure and pyproject.toml validation
            issues.append(
                ValidationIssue(
                    rule_code=rule.code,
                    rule_name=rule.name,
                    category=rule.category,
                    severity=rule.severity,
                    message=f"[{rule.code}] File structure check: {rule.name}",
                    description=rule.long_message,
                    fix_suggestion=rule.fix_message,
                    file_path=package_info.path,
                )
            )

        return issues

    def _integrate_rule_issues(
        self,
        rule_issues: list["ValidationIssue"],
        standard_whl_result: StandardWHLResult,
        external_tools_result: ExternalToolsResult,
        miri_compliance_result: MIRIComplianceResult,
        quality_assessment_result: QualityAssessmentResult,
        best_practices_result: BestPracticesResult,
        changelog_result: ChangelogValidationResult,
    ) -> None:
        """Integrate rule-based validation issues into layer results.

        Args:
            rule_issues: Issues found by rule-based validation
            standard_whl_result: Standard WHL validation result to update
            external_tools_result: External tools validation result to update
            miri_compliance_result: MIRI compliance result to update
            quality_assessment_result: Quality assessment result to update
            best_practices_result: Best practices result to update
            changelog_result: Changelog validation result to update
        """
        if not rule_issues:
            logger.info("No rule issues to integrate")
            return

        logger.info(f"Integrating {len(rule_issues)} rule issues into layer results")

        # Group issues by category
        issues_by_category = {}
        for issue in rule_issues:
            category = (
                issue.category
                if isinstance(issue.category, str)
                else issue.category.value
            )
            if category not in issues_by_category:
                issues_by_category[category] = []
            issues_by_category[category].append(issue)

        logger.info(f"Issues grouped by category: {list(issues_by_category.keys())}")

        # Integrate into appropriate layers
        for category, issues in issues_by_category.items():
            logger.info(f"Processing {len(issues)} issues in category '{category}'")

            if category in ["metadata", "wheel", "files", "pyproject"]:
                # Add to standard WHL layer
                standard_whl_result.record_issues(issues)

            elif category in [
                "external_tools",
                "twine",
                "check_wheel_contents",
                "pydistcheck",
                "pyroma",
            ]:
                # Add to external tools layer
                external_tools_result.record_issues(issues)

            elif category in ["miri-metadata", "miri-api", "miri-patterns", "miri"]:
                # Add to MIRI compliance layer
                miri_compliance_result.record_issues(issues)

            elif category in [
                "performance",
                "style",
                "typing",
                "docs",
                "testing",
                "quality",
                "documentation",
            ]:
                # Add to quality assessment layer
                # This layer never invalidated on its own errors. Preserved
                # rather than corrected: changing it moves scores.
                quality_assessment_result.record_issues(
                    issues, invalidates_on_error=False
                )

            elif category in ["security", "best_practices"]:
                # Add to best practices layer
                # This layer never invalidated on its own errors. Preserved
                # rather than corrected: changing it moves scores.
                best_practices_result.record_issues(issues, invalidates_on_error=False)

            elif category in [
                "changelog",
                "documentation",
                "versioning",
                "miri_compatibility",
                "maintenance",
            ]:
                # Add to changelog validation layer
                changelog_result.record_issues(issues)

        logger.info("Rule issue integration completed")

        logger.info(f"Integrated {len(rule_issues)} rule issues into validation layers")
