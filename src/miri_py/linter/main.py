"""Main MIRI linter orchestrator.

This module provides the primary MIRILinter class that coordinates all validation
layers and produces comprehensive validation reports.
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import JsonValue

if TYPE_CHECKING:
    pass

from ..constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ..constants.metadata import DIST_INFO_SUFFIX
from ..core.models import AppConfig
from .constants.files import PYPROJECT_TOML_FILENAME
from .constants.messages import (
    ERROR_PACKAGE_NOT_FOUND,
    INFO_PROCESSING_PACKAGE,
    INFO_RUNNING_VALIDATION_LAYER,
)
from .constants.rules import DEFAULT_VALIDATE_SCHEMA
from .constants.validation import (
    VALIDATION_LAYER_BEST_PRACTICES,
    VALIDATION_LAYER_EXTERNAL_TOOLS,
    VALIDATION_LAYER_MIRI,
    VALIDATION_LAYER_QUALITY,
    VALIDATION_LAYER_STANDARD,
    PackageType,
    WheelDiscoveryMode,
)
from .discovery_policy import ProvidedWheel, WheelDiscoveryPolicy
from .linting import PackageDetection, RuleExecution
from .models.layers import StandardWHLResult
from .models.report import LinterReport
from .models.results import ComplianceLevel, PackageInfo
from .rules import RuleExecutor, RuleLoader, RuleRegistry
from .validators.best_practices import BestPracticesValidator
from .validators.changelog_validator import (
    ChangelogValidator,
)
from .validators.external_tools import ExternalToolsValidator
from .validators.miri_compliance import MIRIComplianceValidator
from .validators.quality_assessment import QualityAssessmentValidator
from .validators.standard_whl import StandardWHLValidator
from .validators.wheel_enhanced import EnhancedWheelValidator
from .wheel_discovery import WheelDiscoveryResult
from .wheel_path import names_a_wheel

logger = logging.getLogger(__name__)

# Directory entries that are never a package to lint: editor and
# tooling state. `__pycache__` was listed twice — once as its own
# guard and again inside the exclusion list.
NON_PACKAGE_DIRECTORY_NAMES: Final[frozenset[str]] = frozenset(
    {
        ".git",
        ".vscode",
        ".idea",
        "node_modules",
        ProjectDirectory.PYCACHE,
    }
)

# An installed distribution's metadata directory sits beside its
# package and is not one.
INSTALLED_METADATA_SUFFIXES: Final[tuple[str, ...]] = (
    DIST_INFO_SUFFIX,
    EGG_INFO_SUFFIX,
)


class MIRILinter(PackageDetection, RuleExecution):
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
        # Every sibling here is handed `self.config`; this one alone was
        # handed the logger, which the base validator stored as its
        # config. Nothing read it back, so it never raised.
        self.enhanced_wheel_validator = EnhancedWheelValidator(self.config, logger)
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

    def validate(
        self,
        package_path: Path,
        scoring_method: str | None = None,
        wheel_mode: WheelDiscoveryMode = WheelDiscoveryMode.AUTO,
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
            wheel_mode: How hard to try to find a wheel for an installed
                package. See `WheelDiscoveryMode`.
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

        # Either the discovery engine's result or, when the caller
        # handed us a wheel directly, the record standing in for one.
        # Both carry `cleanup_needed`, which is what the cleanup below
        # reads.
        wheel_discovery_result: WheelDiscoveryResult | ProvidedWheel | None = None

        # The four questions below were assembled here from three
        # parameters that only ever travel together. They are the
        # policy's to answer.
        policy = WheelDiscoveryPolicy(
            mode=wheel_mode,
            download_requested=download_wheel,
            cache_dir=wheel_cache_dir,
        )

        if policy.applies_to(package_info):
            (
                standard_whl_result,
                wheel_discovery_result,
            ) = self.enhanced_wheel_validator.validate_with_discovery(
                package_path, package_info, policy.allows_download, policy.cache_dir
            )

            if policy.is_unsatisfied_by(wheel_discovery_result):
                raise ValueError(
                    f"Wheel required but not available for {package_info.name}. "
                    f"Error: {policy.failure_reason(wheel_discovery_result)}"
                )
        elif package_info.is_wheel:
            # For direct wheel files, populate wheel path info and use standard validator
            standard_whl_result = self.standard_whl_validator.validate(
                package_path, package_info
            )

            # Nothing was discovered — the caller handed us the wheel —
            # but the report still shows the path.
            provided = ProvidedWheel.at(package_path, package_info)
            wheel_discovery_result = provided

            standard_whl_result.wheel_source = provided.source
            standard_whl_result.wheel_discovery_result = provided.summary()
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
        if wheel_discovery_result and wheel_discovery_result.cleanup_needed:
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
        wheel_mode: WheelDiscoveryMode = WheelDiscoveryMode.AUTO,
        download_wheel: bool = False,
        wheel_cache_dir: Path | None = None,
        **kwargs: JsonValue,
    ) -> LinterReport:
        """Lint a Python package or wheel file (alias for validate).

        This method provides backward compatibility for CLI commands.

        Args:
            package_path: Path to package file (.whl) or source directory
            scoring_method: Optional scoring method override
            wheel_mode: How hard to try to find a wheel for an installed
                package. See `WheelDiscoveryMode`.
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
        if not names_a_wheel(wheel_path):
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
            List of package paths found, wheels and directories together,
            ordered by name. An unreadable directory yields nothing and
            is logged, which is what the `except Exception` did — but it
            no longer also swallows a bug in `_matches_pattern`.
        """
        try:
            wheels = list(directory_path.glob(f"{include_pattern}.whl"))
            directories = [
                item
                for item in directory_path.iterdir()
                if self._is_package_candidate(item, include_pattern)
            ]
        except OSError as error:
            logger.warning(f"Error discovering packages in {directory_path}: {error}")
            return []

        return sorted(wheels + directories, key=lambda path: path.name.lower())

    def _is_package_candidate(self, item: Path, include_pattern: str) -> bool:
        """Whether a directory entry could be a package to lint.

        Args:
            item: The entry to judge.
            include_pattern: Pattern for package selection.

        Returns:
            True for a directory that matches the pattern and is not
            tooling state or an installed distribution's metadata.
        """
        if not item.is_dir():
            return False
        if item.name in NON_PACKAGE_DIRECTORY_NAMES:
            return False
        if item.name.endswith(INSTALLED_METADATA_SUFFIXES):
            return False

        return self._matches_pattern(item.name, include_pattern)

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
        from .models.layers import (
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
            package_type=PackageType.ERROR,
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
        from .models.layers import ExternalToolsResult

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
