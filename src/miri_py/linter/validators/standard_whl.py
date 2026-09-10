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

from ...constants.files import EGG_INFO_SUFFIX
from ...constants.validation import FALLBACK_FILE_RULES
from ...core.models import AppConfig
from ...core.naming import same_distribution
from ..constants import APPLIES_TO_WHEEL
from ..models.layers import StandardWHLResult
from ..models.results import PackageInfo
from ..rules.executor import RuleExecutor
from ..rules.loader import RuleLoader
from ..rules.models import Rule, RuleSeverity, ValidationIssue
from ..rules.registry import RuleRegistry
from ..wheel_path import WHEEL_SUFFIX
from .base import BaseValidator
from .installed_package import InstalledPackageValidation
from .wheel_metadata_text import _metadata_fields

logger = logging.getLogger(__name__)

# How the layer's score is split. Structure is worth more than content
# because a wheel that will not install cannot be redeemed by prose.
# The profile that names the wheel's file checks.
# How a source tree is built into a wheel for inspection.
PIP_WHEEL_COMMAND: Final[tuple[str, ...]] = (
    "python",
    "-m",
    "pip",
    "wheel",
    "--no-deps",
)
PYTHON_SUFFIX: Final[str] = ".py"
PACKAGE_INIT_FILENAME: Final[str] = "__init__.py"
# Where a wheel keeps its core metadata, and the headers it must
# declare there.
DIST_INFO_METADATA_SUFFIX: Final[str] = ".dist-info/METADATA"
METADATA_FIELD_SEPARATOR: Final[str] = ":"
METADATA_FIELD_NAME: Final[str] = "Name"
METADATA_FIELD_VERSION: Final[str] = "Version"

REQUIRED_METADATA_FIELDS: Final[dict[str, str]] = {
    "Name:": "Package name",
    "Version:": "Package version",
    "Summary:": "Package summary/description",
}

README_PREFIX: Final[str] = "readme"

PIP_WHEEL_DIR_FLAG: Final[str] = "--wheel-dir"

WHEEL_COMPLIANCE_PROFILE: Final[str] = "wheel-standard-compliance"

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


UNWANTED_IN_WHEEL: Final[tuple[str, ...]] = (
    ".pyc",
    "__pycache__",
    ".git",
    ".svn",
    ".hg",
    EGG_INFO_SUFFIX,
)


# `BaseValidator` comes first deliberately. `InstalledPackageValidation`
# declares `_find_python_files` abstract to state what it needs, and
# `BaseValidator` is what supplies it. With the mixin first, the
# abstract stub wins the MRO lookup, `__abstractmethods__` never
# clears, and the class cannot be instantiated at all.
class StandardWHLValidator(
    BaseValidator[StandardWHLResult], InstalledPackageValidation
):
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
                built = self._pip_wheel_into(source_path, Path(temp_dir))
                if built is None:
                    return None
                # Out of the temporary directory before it is removed.
                permanent = Path(tempfile.gettempdir()) / built.name
                built.rename(permanent)
                return permanent
        except OSError as error:
            self.logger.warning(f"Exception building temporary wheel: {error}")
            return None

    def _pip_wheel_into(self, source_path: Path, target: Path) -> Path | None:
        """Run `pip wheel` and return what it produced.

        Args:
            source_path: The project to build.
            target: Where pip should write the wheel.

        Returns:
            The built wheel, or None when pip failed or wrote nothing.
        """
        try:
            result = subprocess.run(
                [*PIP_WHEEL_COMMAND, str(source_path), PIP_WHEEL_DIR_FLAG, str(target)],
                capture_output=True,
                text=True,
                timeout=BUILD_TIMEOUT_SECONDS,
            )
        except (
            subprocess.TimeoutExpired,
            subprocess.SubprocessError,
            OSError,
        ) as error:
            self.logger.warning(f"Exception building temporary wheel: {error}")
            return None

        if result.returncode != 0:
            self.logger.warning(f"Failed to build wheel: {result.stderr}")
            return None

        built = sorted(target.glob(f"*{WHEEL_SUFFIX}"))
        if not built:
            self.logger.warning(f"Failed to build wheel: {result.stderr}")
            return None

        return built[0]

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
        file_list: list[str],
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
        metadata_files = [
            name for name in file_list if name.endswith(DIST_INFO_METADATA_SUFFIX)
        ]
        if not metadata_files:
            result.add_error("Missing METADATA file in .dist-info directory")
            return False

        try:
            content = wheel_zip.read(metadata_files[0]).decode("utf-8")
        except (KeyError, OSError, UnicodeDecodeError, zipfile.BadZipFile) as error:
            result.add_error(f"Failed to read wheel metadata: {error}")
            return False

        for field, description in REQUIRED_METADATA_FIELDS.items():
            if field not in content:
                result.add_error(f"Missing required metadata field: {description}")
                return False

        self._warn_on_identity_mismatch(content, package_info, result)
        return True

    @staticmethod
    def _warn_on_identity_mismatch(
        content: str, package_info: PackageInfo, result: StandardWHLResult
    ) -> None:
        """Report a METADATA name or version that disagrees with the wheel.

        The name comparison was `metadata_name.lower() != name.lower()`,
        which is not PEP 503 — it leaves separators and dots alone, so a
        distribution written `my_package` in METADATA and `my-package`
        on the wheel was reported as a mismatch. This is the fourth site
        in the package with that comparison; the other three now use
        `same_distribution` too.

        Args:
            content: The METADATA file's text.
            package_info: What the wheel says it is.
            result: Result object to update with warnings.
        """
        declared = _metadata_fields(content)

        name = declared.get(METADATA_FIELD_NAME)
        if name and not same_distribution(name, package_info.name):
            result.add_warning(
                f"Metadata name '{name}' doesn't match package name "
                f"'{package_info.name}'"
            )

        version = declared.get(METADATA_FIELD_VERSION)
        if version and version != package_info.version:
            result.add_warning(
                f"Metadata version '{version}' doesn't match package version "
                f"'{package_info.version}'"
            )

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

        wheel_file_rules = self._wheel_file_rules()
        if not wheel_file_rules:
            self.logger.warning("No wheel file validation rules found")
            return

        # `package_info` is a PackageInfo, so `model_dump` is always
        # there; the `hasattr` fallback to `__dict__` that stood here
        # could never fire. The dict it fed was built only to be
        # subscripted twice on the next lines — its `package_type` and
        # `config` keys were read by nobody — and subscripting a
        # `dict[str, object]` is what made both arguments untyped.
        for rule in wheel_file_rules:
            self.logger.debug(f"Executing rule {rule.code}: {rule.name}")
            for violation in self._violations_of(
                rule, wheel_path, package_info, result
            ):
                self._record_violation(violation, result)

    def _wheel_file_rules(self) -> list[Rule]:
        """The rules that check a wheel's files.

        Returns:
            The `wheel-standard-compliance` profile's rules, or the
            named fallback set when the profile is not registered.
        """
        from ..rules.profile_loader import ProfileLoader

        profile_loader = ProfileLoader(self.rule_registry)
        profile_loader.load_built_in_profiles()

        try:
            rules = profile_loader.get_rules_for_profile(
                WHEEL_COMPLIANCE_PROFILE, APPLIES_TO_WHEEL
            )
        except ValueError:
            rules = [
                rule
                for code in FALLBACK_FILE_RULES
                if (rule := self.rule_registry.get_rule(str(code)))
                and APPLIES_TO_WHEEL in rule.applies_to
            ]
            self.logger.debug(f"Using fallback file rules: {len(rules)} rules")
            return rules

        self.logger.debug(
            f"Using {WHEEL_COMPLIANCE_PROFILE} profile with {len(rules)} rules"
        )
        return rules

    def _violations_of(
        self,
        rule: Rule,
        wheel_path: Path,
        package_info: PackageInfo,
        result: StandardWHLResult,
    ) -> list[ValidationIssue]:
        """What one rule reports, recording a failure to run it.

        Args:
            rule: The rule to execute.
            wheel_path: The wheel to check.
            package_info: Package information.
            result: The layer result, for reporting an execution failure.

        Returns:
            Its findings, or none when the rule could not run.
        """
        try:
            return list(
                self.rule_executor.execute_rule(
                    rule, wheel_path, package_info, config=None
                )
            )
        except Exception as error:
            # A validator is loaded by dotted path and may fail in any
            # way; one broken rule must not stop the rest.
            self.logger.error(f"Failed to execute rule {rule.code}: {error}")
            result.add_error(f"Rule execution failed: {error}")
            return []

    @staticmethod
    def _record_violation(
        violation: ValidationIssue, result: StandardWHLResult
    ) -> None:
        """Record one finding at its severity.

        Info-level findings are not recorded, which is what the chain
        this replaces did by having no branch for them.

        Args:
            violation: The finding.
            result: The layer result to record into.
        """
        if violation.severity == RuleSeverity.CRITICAL:
            result.add_error(f"CRITICAL: {violation.message}")
        elif violation.severity == RuleSeverity.ERROR:
            result.add_error(violation.message)
        elif violation.severity == RuleSeverity.WARNING:
            result.add_warning(violation.message)
            # Info level violations are typically not added to results

    def _validate_wheel_content_quality(
        self,
        wheel_zip: zipfile.ZipFile,
        file_list: list[str],
        result: StandardWHLResult,
    ) -> None:
        """Validate quality of wheel contents.

        Args:
            wheel_zip: Open ZipFile object
            file_list: List of files in the wheel
            result: Result object to update with warnings
        """
        self._warn_about_readme(wheel_zip, file_list, result)

        for pattern in UNWANTED_IN_WHEEL:
            if any(pattern in name for name in file_list):
                result.add_warning(
                    f"Wheel contains potentially unwanted files: {pattern}"
                )

        has_python = any(name.endswith(PYTHON_SUFFIX) for name in file_list)
        has_init = any(name.endswith(PACKAGE_INIT_FILENAME) for name in file_list)
        if has_python and not has_init:
            result.add_warning(
                "No __init__.py files found - package may not be importable"
            )

    @staticmethod
    def _warn_about_readme(
        wheel_zip: zipfile.ZipFile,
        file_list: list[str],
        result: StandardWHLResult,
    ) -> None:
        """Report a README that is too short to be useful.

        Args:
            wheel_zip: Open ZipFile object.
            file_list: List of files in the wheel.
            result: Result object to update with warnings.
        """
        readmes = [name for name in file_list if name.lower().startswith(README_PREFIX)]
        if not readmes:
            return

        try:
            content = wheel_zip.read(readmes[0]).decode("utf-8", errors="ignore")
        except (KeyError, OSError, zipfile.BadZipFile):
            result.add_warning("Unable to read README file content")
            return

        length = len(content.strip())
        if length < README_VERY_SHORT:
            result.add_warning(
                f"README file is very short (less than "
                f"{README_VERY_SHORT} characters)"
            )
        elif length < README_SHORT:
            result.add_warning(
                f"README file is quite short (less than {README_SHORT} characters)"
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
