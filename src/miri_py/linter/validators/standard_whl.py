"""Standard WHL validation layer.

This validator examines wheel file contents and structure using the rule engine
for file requirements (README, LICENSE, etc.) and direct validation for technical
wheel structure. For industry-standard packaging validation, use the ExternalToolsValidator.

Uses the rule engine to apply configurable validation rules instead of hardcoded checks.
"""

import logging
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Final

from ...core.models import AppConfig
from ...core.naming import same_distribution
from ..constants import APPLIES_TO_WHEEL
from ..constants.files import METADATA_FILENAME, PKG_INFO_FILENAME
from ..integrations import ExternalToolResult
from ..models.results import PackageInfo, StandardWHLResult
from ..rules.executor import RuleExecutor
from ..rules.loader import RuleLoader
from ..rules.registry import RuleRegistry
from .base import BaseValidator

logger = logging.getLogger(__name__)

# How the layer's score is split. Structure is worth more than content
# because a wheel that will not install cannot be redeemed by prose.
STRUCTURE_WEIGHT: Final[float] = 0.6
CONTENT_POINTS: Final[float] = 40.0

# What each finding costs against the content half. An error costs five
# times a warning, and three errors exhaust the content score entirely.
ERROR_PENALTY: Final[float] = 15.0
WARNING_PENALTY: Final[float] = 3.0

SCORE_FLOOR: Final[float] = 0.0
SCORE_CEILING: Final[float] = 100.0

# README lengths below which the layer says something. Characters, after
# stripping.
README_VERY_SHORT: Final[int] = 100
README_SHORT: Final[int] = 500

# How long a `pip wheel` build is given before it is abandoned.
BUILD_TIMEOUT_SECONDS: Final[int] = 60

# Metadata directory suffixes, and what a wheel should not carry.
DIST_INFO_SUFFIX: Final[str] = ".dist-info"
EGG_INFO_SUFFIX: Final[str] = ".egg-info"

# A metadata directory is named `<distribution>-<version>.dist-info`.
VERSION_SEPARATOR: Final[str] = "-"

# The file a metadata directory carries; wheels use the first and
# eggs the second.
METADATA_FILENAMES: Final[tuple[str, ...]] = (
    METADATA_FILENAME,
    PKG_INFO_FILENAME,
)

UNWANTED_IN_WHEEL: Final[tuple[str, ...]] = (
    ".pyc",
    "__pycache__",
    ".git",
    ".svn",
    ".hg",
    EGG_INFO_SUFFIX,
)


class StandardWHLValidator(BaseValidator[StandardWHLResult]):
    """Layer 1: Standard WHL compliance validation.

    Validates Python packages and wheels against industry standards using
    established tools like check-wheel-contents, twine, pydistcheck, and pyroma.

    This layer ensures that packages meet basic Python packaging requirements
    before proceeding to MIRI-specific validation.
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialize the standard WHL validator.

        Args:
            config: Validation configuration
        """
        super().__init__(config)

        # Initialize rule engine for file validation
        self.rule_registry = RuleRegistry()
        self.rule_loader = RuleLoader(
            self.rule_registry, validate_schema=False
        )  # Temporarily disable schema validation

        try:
            self.rule_loader.load_built_in_rules()
            self.logger.info(
                f"Loaded {len(self.rule_registry._rules)} rules successfully"
            )
        except Exception as e:
            self.logger.warning(f"Failed to load some rules: {e}")

        self.rule_executor = RuleExecutor(self.rule_registry)

        self.logger.info(
            "Standard WHL validator initialized for wheel content validation with rule engine"
        )

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> StandardWHLResult:
        """Validate standard WHL compliance.

        Args:
            package_path: Path to package file or directory
            package_info: Package information

        Returns:
            Standard WHL validation results
        """
        self.logger.info(f"Validating standard WHL compliance for {package_info.name}")

        result = StandardWHLResult(
            is_valid=True,
            score=0.0,
            wheel_structure_valid=False,
            metadata_complete=False,
            dependencies_valid=False,
            platform_compatible=False,
        )

        if self._is_wheel_file(package_path):
            self._validate_wheel_file(package_path, package_info, result)
        elif package_info.package_type == "installed_package":
            self._validate_installed_package(package_path, package_info, result)
        elif self._is_source_directory(package_path):
            self._validate_source_directory(package_path, package_info, result)
        else:
            result.add_error(f"Unsupported package format: {package_path}")
            return result

        # Calculate overall score
        result.score = self._calculate_standard_whl_score(result)

        self.logger.info(
            f"Standard WHL validation complete. Score: {result.score:.1f}/100"
        )

        return result

    def _validate_wheel_file(
        self, wheel_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Validate wheel file contents and structure.

        Examines the actual contents of the wheel file to validate:
        - Required files (README, LICENSE, etc.)
        - Wheel structure and metadata
        - Content quality

        Args:
            wheel_path: Path to wheel file
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Validating wheel file contents")

        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                file_list = wheel_zip.namelist()

                # 1. Basic wheel structure validation
                if self._validate_wheel_structure_from_contents(
                    wheel_zip, file_list, result
                ):
                    result.wheel_structure_valid = True

                # 2. Metadata validation
                if self._validate_wheel_metadata_from_contents(
                    wheel_zip, file_list, package_info, result
                ):
                    result.metadata_complete = True

                # 3. Required files validation using rule engine
                self._validate_files_with_rules(wheel_path, package_info, result)

                # 4. Content quality validation
                self._validate_wheel_content_quality(wheel_zip, file_list, result)

                # 5. Set dependencies and platform as valid for well-formed wheels
                # (These are validated by external tools, here we assume they're ok if structure is valid)
                if result.wheel_structure_valid:
                    result.dependencies_valid = True
                    result.platform_compatible = True

        except zipfile.BadZipFile:
            result.add_error("Invalid wheel file: corrupted or not a valid ZIP archive")
        except Exception as e:
            result.add_error(f"Failed to read wheel file: {e}")
            self.logger.warning(f"Error reading wheel file {wheel_path}: {e}")

    def _validate_source_directory(
        self, source_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Validate a source directory by building a temporary wheel.

        Args:
            source_path: Path to source directory
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Validating source directory (will build temporary wheel)")

        # For source directories, we need to build a wheel first
        temp_wheel = self._build_temporary_wheel(source_path)

        if temp_wheel:
            try:
                # Validate the temporary wheel
                self._validate_wheel_file(temp_wheel, package_info, result)
            finally:
                # Clean up temporary wheel
                if temp_wheel.exists():
                    temp_wheel.unlink()
        else:
            # Fallback to basic source validation
            self._validate_source_basic(source_path, package_info, result)

    def _build_temporary_wheel(self, source_path: Path) -> Path | None:
        """Build a temporary wheel from source directory.

        Args:
            source_path: Path to source directory

        Returns:
            Path to temporary wheel file, or None if build failed
        """
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_dir_path = Path(temp_dir)

                # Try to build with pip wheel
                result = subprocess.run(
                    [
                        "python",
                        "-m",
                        "pip",
                        "wheel",
                        str(source_path),
                        "--wheel-dir",
                        str(temp_dir_path),
                        "--no-deps",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=BUILD_TIMEOUT_SECONDS,
                )

                if result.returncode == 0:
                    # Find the built wheel
                    wheel_files = list(temp_dir_path.glob("*.whl"))
                    if wheel_files:
                        # Move wheel to a permanent location
                        wheel_file = wheel_files[0]
                        permanent_wheel = Path(tempfile.gettempdir()) / wheel_file.name
                        wheel_file.rename(permanent_wheel)
                        return permanent_wheel

                self.logger.warning(f"Failed to build wheel: {result.stderr}")
                return None

        except Exception as e:
            self.logger.warning(f"Exception building temporary wheel: {e}")
            return None

    def _validate_source_basic(
        self, source_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Basic validation for source directories (fallback).

        Args:
            source_path: Path to source directory
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Performing basic source directory validation")

        # Check for essential files
        has_pyproject = (source_path / "pyproject.toml").exists()
        has_setup_py = (source_path / "setup.py").exists()
        has_setup_cfg = (source_path / "setup.cfg").exists()

        if has_pyproject or has_setup_py or has_setup_cfg:
            result.metadata_complete = True
        else:
            result.add_error(
                "No packaging configuration found (pyproject.toml, setup.py, or setup.cfg)"
            )

        # Check for Python source files
        python_files = self._find_python_files(source_path)
        if python_files:
            result.wheel_structure_valid = True
        else:
            result.add_error("No Python source files found")

        # Assume dependencies and platform are valid for source
        result.dependencies_valid = True
        result.platform_compatible = True

    def _validate_installed_package(
        self, package_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Validate an installed package without building wheels.

        Args:
            package_path: Path to installed package directory
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Validating installed package (no wheel building)")

        # For installed packages, we can't use external wheel validation tools
        # but we can check the package structure and metadata

        # 1. Check package structure
        python_files = self._find_python_files(package_path)
        if python_files:
            result.wheel_structure_valid = True
        else:
            result.add_warning("No Python files found in installed package")

        # 2. Check for metadata from dist-info/egg-info
        metadata_found = self._validate_installed_package_metadata(
            package_path, package_info
        )
        if metadata_found:
            result.metadata_complete = True
        else:
            result.add_warning("Package metadata not found or incomplete")

        # 3. For installed packages, assume dependencies and platform are valid
        # (they were resolved during installation)
        result.dependencies_valid = True
        result.platform_compatible = True

        # 4. Set integration tool results to show they're not available for installed packages
        self._set_installed_package_integration_results(result, package_info)

        # 5. Add informational note about validation limitations
        result.add_warning(
            "Limited validation for installed package - external tools cannot be used"
        )

    def _set_installed_package_integration_results(
        self, result: StandardWHLResult, package_info: PackageInfo
    ) -> None:
        """Set integration tool results for installed packages with helpful messages.

        Args:
            result: Result object to update
            package_info: Package information
        """
        # For installed packages, focus on agent-friendly validation instead of wheel tools

        result.check_wheel_contents_result = ExternalToolResult(
            passed=None,
            available=False,
            reason="Agent-focused validation: Checking package discoverability instead",
            suggestion=f"For wheel validation, use: miri lint /path/to/{package_info.name}.whl",
            agent_check="Package structure analysis for AI tools",
        )

        result.twine_check_result = ExternalToolResult(
            passed=None,
            available=False,
            reason="Agent-focused validation: Checking metadata completeness instead",
            suggestion=f"For PyPI validation, use: miri lint /path/to/{package_info.name}.whl",
            agent_check="API documentation availability for AI tools",
        )

        result.pydistcheck_result = ExternalToolResult(
            passed=None,
            available=False,
            reason="Agent-focused validation: Checking usage patterns instead",
            suggestion=f"For distribution validation, use: miri lint /path/to/{package_info.name}.whl",
            agent_check="Code examples and usage patterns for AI tools",
        )

        result.pyroma_result = ExternalToolResult(
            passed=None,
            available=False,
            reason="Agent-focused validation: Checking MIRI compliance instead",
            suggestion=f"For PyPI quality, use: miri lint /path/to/{package_info.name}.whl",
            agent_check="MIRI metadata files for AI agent integration",
        )

    def _validate_installed_package_metadata(
        self, package_path: Path, package_info: PackageInfo
    ) -> bool:
        """Whether an installed package's metadata directory is present.

        This was nested seven levels deep and compared names with
        `name.replace("-", "_").lower()`, which is not PEP 503: it maps
        to underscore rather than hyphen and leaves dots alone. A dotted
        distribution such as `zope.interface` installs as
        `zope_interface-x.y.dist-info`, so the comparison never matched
        and the layer reported metadata missing for a package whose
        metadata was sitting right there. `same_distribution` is the
        rule the rest of this codebase uses.

        It also guarded on `len(parts) >= 1` after a `split`, which
        cannot be false.

        Args:
            package_path: Path to installed package
            package_info: Package information

        Returns:
            True if metadata is found and valid
        """
        parent = package_path.parent
        if not parent.exists():
            return False

        try:
            candidates = sorted(parent.iterdir())
        except OSError as error:
            self.logger.warning(f"Error validating installed package metadata: {error}")
            return False

        for item in candidates:
            if not item.is_dir():
                continue
            if not item.name.endswith((DIST_INFO_SUFFIX, EGG_INFO_SUFFIX)):
                continue

            distribution = item.name.removesuffix(DIST_INFO_SUFFIX).removesuffix(
                EGG_INFO_SUFFIX
            )
            if not same_distribution(
                distribution.split(VERSION_SEPARATOR)[0], package_info.name
            ):
                continue

            if any((item / name).exists() for name in METADATA_FILENAMES):
                return True

        return False

    def _validate_wheel_structure_from_contents(
        self, wheel_zip: zipfile.ZipFile, file_list: list, result: StandardWHLResult
    ) -> bool:
        """Validate wheel structure from ZIP contents.

        Args:
            wheel_zip: Open ZipFile object
            file_list: List of files in the wheel
            result: Result object to update with errors

        Returns:
            True if wheel structure is valid
        """
        # Check for required .dist-info directory. Wheels built by pip and
        # setuptools carry no explicit directory entries, so the directory
        # must be detected as a path-prefix component of member names.
        dist_info_dirs = sorted(
            {
                name.split("/", 1)[0]
                for name in file_list
                if "/" in name and name.split("/", 1)[0].endswith(".dist-info")
            }
        )
        if not dist_info_dirs:
            result.add_error("Wheel missing .dist-info directory")
            return False

        dist_info_dir = dist_info_dirs[0]

        # Check for required metadata files in .dist-info
        required_files = ["METADATA", "WHEEL"]
        for req_file in required_files:
            expected_path = f"{dist_info_dir}/{req_file}"
            if expected_path not in file_list:
                result.add_error(f"Missing required file: {expected_path}")
                return False

        # Check for Python code/package directories
        has_python_content = any(
            f.endswith(".py") or "/" in f.rstrip("/")
            for f in file_list
            if not f.startswith(dist_info_dir) and not f.endswith("/")
        )

        if not has_python_content:
            result.add_warning("Wheel appears to contain no Python content")

        return True

    def _validate_wheel_metadata_from_contents(
        self,
        wheel_zip: zipfile.ZipFile,
        file_list: list,
        package_info: PackageInfo,
        result: StandardWHLResult,
    ) -> bool:
        """Validate wheel metadata from ZIP contents.

        Args:
            wheel_zip: Open ZipFile object
            file_list: List of files in the wheel
            package_info: Package information
            result: Result object to update with errors

        Returns:
            True if metadata is valid
        """
        try:
            # Find METADATA file
            metadata_files = [f for f in file_list if f.endswith(".dist-info/METADATA")]

            if not metadata_files:
                result.add_error("Missing METADATA file in .dist-info directory")
                return False

            # Read and validate metadata content
            metadata_content = wheel_zip.read(metadata_files[0]).decode("utf-8")

            # Check for required fields
            required_fields = {
                "Name:": "Package name",
                "Version:": "Package version",
                "Summary:": "Package summary/description",
            }

            for field, description in required_fields.items():
                if field not in metadata_content:
                    result.add_error(f"Missing required metadata field: {description}")
                    return False

            # Validate name/version consistency
            lines = metadata_content.split("\n")
            metadata_name = None
            metadata_version = None

            for line in lines:
                if line.startswith("Name:"):
                    metadata_name = line.split(":", 1)[1].strip()
                elif line.startswith("Version:"):
                    metadata_version = line.split(":", 1)[1].strip()

            if metadata_name and metadata_name.lower() != package_info.name.lower():
                result.add_warning(
                    f"Metadata name '{metadata_name}' doesn't match package name '{package_info.name}'"
                )

            if metadata_version and metadata_version != package_info.version:
                result.add_warning(
                    f"Metadata version '{metadata_version}' doesn't match package version '{package_info.version}'"
                )

            return True

        except Exception as e:
            result.add_error(f"Failed to read wheel metadata: {e}")
            return False

    def _validate_files_with_rules(
        self, wheel_path: Path, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Validate wheel files using the rule engine.

        Args:
            wheel_path: Path to wheel file
            package_info: Package information
            result: Result object to update with errors and warnings
        """
        self.logger.debug("Running rule-based file validation on wheel")

        # Get specific file validation rules for wheels
        # For now, manually look for the specific rules we want
        # Use wheel-standard-compliance profile or fallback to specific rules
        from ..rules.profile_loader import ProfileLoader

        profile_loader = ProfileLoader(self.rule_registry)
        profile_loader.load_built_in_profiles()

        try:
            # Try to use wheel-standard-compliance profile
            wheel_file_rules = profile_loader.get_rules_for_profile(
                "wheel-standard-compliance", APPLIES_TO_WHEEL
            )
            self.logger.debug(
                f"Using wheel-standard-compliance profile with {len(wheel_file_rules)} rules"
            )
        except ValueError:
            # Fallback to specific file rules
            target_rule_codes = [
                "FILE-001",
                "FILE-002",
                "FILE-003",
            ]  # README, LICENSE, CHANGELOG
            wheel_file_rules = []
            for code in target_rule_codes:
                rule = self.rule_registry.get_rule(code)
                if (
                    rule
                    and hasattr(rule, "applies_to")
                    and APPLIES_TO_WHEEL in rule.applies_to
                ):
                    wheel_file_rules.append(rule)
                    self.logger.debug(f"Found rule {code}: {rule.name}")
            self.logger.debug(
                f"Using fallback file rules: {len(wheel_file_rules)} rules"
            )

        if not wheel_file_rules:
            self.logger.warning("No wheel file validation rules found")
            return

        # Prepare package context for rule execution
        package_context = {
            "package_path": wheel_path,
            "package_type": APPLIES_TO_WHEEL,
            "package_info": (
                package_info.model_dump()
                if hasattr(package_info, "model_dump")
                else package_info.__dict__
            ),
            "config": self.config,
        }

        # Execute the rules and collect violations
        violations = []
        for rule in wheel_file_rules:
            self.logger.debug(f"Executing rule {rule.code}: {rule.name}")
            try:
                rule_violations = self.rule_executor.execute_rule(
                    rule,
                    package_context["package_path"],
                    package_context["package_info"],
                    config=None,  # Use default config for now
                )
                violations.extend(rule_violations)
            except Exception as e:
                self.logger.error(f"Failed to execute rule {rule.code}: {e}")
                # Add the execution error as a validation error
                result.add_error(f"Rule execution failed: {e}")

        # Convert rule violations to StandardWHL result format
        for violation in violations:
            if violation.severity == "error":
                result.add_error(violation.message)
            elif violation.severity == "warning":
                result.add_warning(violation.message)
            elif violation.severity == "critical":
                result.add_error(f"CRITICAL: {violation.message}")
            # Info level violations are typically not added to results

    def _validate_wheel_content_quality(
        self, wheel_zip: zipfile.ZipFile, file_list: list, result: StandardWHLResult
    ) -> None:
        """Validate quality of wheel contents.

        Args:
            wheel_zip: Open ZipFile object
            file_list: List of files in the wheel
            result: Result object to update with warnings
        """
        # Check README content if present
        readme_files = [f for f in file_list if f.lower().startswith("readme")]
        if readme_files:
            try:
                readme_content = wheel_zip.read(readme_files[0]).decode(
                    "utf-8", errors="ignore"
                )
                readme_length = len(readme_content.strip())
                if readme_length < README_VERY_SHORT:
                    result.add_warning(
                        f"README file is very short (less than "
                        f"{README_VERY_SHORT} characters)"
                    )
                elif readme_length < README_SHORT:
                    result.add_warning(
                        f"README file is quite short (less than "
                        f"{README_SHORT} characters)"
                    )
            except Exception:
                result.add_warning("Unable to read README file content")

        # Check for suspicious files
        for pattern in UNWANTED_IN_WHEEL:
            if any(pattern in f for f in file_list):
                result.add_warning(
                    f"Wheel contains potentially unwanted files: {pattern}"
                )

        # Check for proper package structure
        python_files = [f for f in file_list if f.endswith(".py")]
        if python_files:
            # Check if there are any __init__.py files
            init_files = [f for f in file_list if f.endswith("__init__.py")]
            if not init_files:
                result.add_warning(
                    "No __init__.py files found - package may not be importable"
                )

    def _calculate_standard_whl_score(self, result: StandardWHLResult) -> float:
        """Calculate standard WHL compliance score based on wheel content validation.

        This scoring is based on actual wheel content examination:
        - Basic structure validation (metadata, wheel files)
        - Required files (README, LICENSE)
        - Content quality assessment

        Args:
            result: Validation result to score

        Returns:
            Score from 0-100
        """
        # Start with base score from core structure validation (60% of score)
        core_checks = [
            result.wheel_structure_valid,
            result.metadata_complete,
            result.dependencies_valid,
            result.platform_compatible,
        ]

        passed_core_checks = sum(core_checks)
        base_percentage = self._calculate_score(passed_core_checks, len(core_checks))
        base_score = base_percentage * STRUCTURE_WEIGHT

        content_score = CONTENT_POINTS

        error_penalty = len(result.errors) * ERROR_PENALTY
        content_score = max(SCORE_FLOOR, content_score - error_penalty)

        warning_penalty = len(result.warnings) * WARNING_PENALTY
        content_score = max(SCORE_FLOOR, content_score - warning_penalty)

        # Final score is combination of structure + content
        final_score = base_score + content_score

        return min(SCORE_CEILING, max(SCORE_FLOOR, final_score))
