"""Standard WHL validation layer.

This validator integrates with existing industry-standard tools to validate
Python wheel files and packages for compliance with packaging standards.
"""

import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from ..integrations.check_wheel_contents import CheckWheelContentsIntegration
from ..integrations.pydistcheck import PyDistCheckIntegration
from ..integrations.pyroma import PyromaIntegration
from ..integrations.twine_check import TwineCheckIntegration
from ..models.results import PackageInfo, StandardWHLResult
from .base import BaseValidator


class StandardWHLValidator(BaseValidator):
    """Layer 1: Standard WHL compliance validation.

    Validates Python packages and wheels against industry standards using
    established tools like check-wheel-contents, twine, pydistcheck, and pyroma.

    This layer ensures that packages meet basic Python packaging requirements
    before proceeding to MIRI-specific validation.
    """

    def __init__(self, config) -> None:
        """Initialize the standard WHL validator.

        Args:
            config: Validation configuration
        """
        super().__init__(config)

        # Initialize external tool integrations
        self.check_wheel_contents = CheckWheelContentsIntegration()
        self.twine_check = TwineCheckIntegration()
        self.pydistcheck = PyDistCheckIntegration()
        self.pyroma = PyromaIntegration()

        self.logger.info(
            "Standard WHL validator initialized with external tool integrations"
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
        """Validate a wheel file using external tools.

        Args:
            wheel_path: Path to wheel file
            package_info: Package information
            result: Result object to update
        """
        self.logger.info("Validating wheel file with external tools")

        # 1. check-wheel-contents validation
        if self.check_wheel_contents.is_available():
            self.logger.info("Running check-wheel-contents validation")
            check_result = self.check_wheel_contents.validate(wheel_path)
            result.check_wheel_contents_result = check_result

            if check_result.get("passed", False):
                result.wheel_structure_valid = True
            else:
                result.add_error(
                    "Wheel structure validation failed (check-wheel-contents)"
                )
                for issue in check_result.get("issues", []):
                    result.add_warning(f"Wheel structure: {issue}")
        else:
            result.add_warning(
                "check-wheel-contents not available, skipping wheel structure validation"
            )

        # 2. twine check validation
        if self.twine_check.is_available():
            self.logger.info("Running twine check validation")
            twine_result = self.twine_check.validate(wheel_path)
            result.twine_check_result = twine_result

            if twine_result.get("passed", False):
                result.metadata_complete = True
            else:
                result.add_error("Metadata validation failed (twine check)")
                for issue in twine_result.get("issues", []):
                    result.add_warning(f"Metadata: {issue}")
        else:
            result.add_warning("twine not available, skipping metadata validation")

        # 3. pydistcheck validation
        if self.pydistcheck.is_available():
            self.logger.info("Running pydistcheck validation")
            pydist_result = self.pydistcheck.validate(wheel_path)
            result.pydistcheck_result = pydist_result

            if pydist_result.get("passed", False):
                result.dependencies_valid = True
                result.platform_compatible = True
            else:
                result.add_warning("Distribution check found issues (pydistcheck)")
                for issue in pydist_result.get("issues", []):
                    result.add_warning(f"Distribution: {issue}")
        else:
            result.add_warning(
                "pydistcheck not available, skipping distribution validation"
            )

        # 4. pyroma validation
        if self.pyroma.is_available():
            self.logger.info("Running pyroma validation")
            pyroma_result = self.pyroma.validate(wheel_path)
            result.pyroma_result = pyroma_result

            if pyroma_result.get("passed", False):
                # pyroma success doesn't directly map to our core validations
                # but we can use it as a quality indicator
                pass
            else:
                # Check if it's unavailable due to wheel format or actual issues
                if not pyroma_result.get("available", True):
                    result.add_warning(
                        "Pyroma validation not available for wheel files"
                    )
                else:
                    result.add_warning("Package quality issues found (pyroma)")
                for issue in pyroma_result.get("issues", []):
                    result.add_warning(f"Quality: {issue}")
        else:
            result.add_warning("pyroma not available, skipping quality validation")

        # 5. Basic wheel structure validation (fallback)
        if not result.wheel_structure_valid:
            if self._validate_wheel_structure_basic(wheel_path):
                result.wheel_structure_valid = True
            else:
                result.add_error("Basic wheel structure validation failed")

        # 5. Basic metadata validation (fallback)
        if not result.metadata_complete:
            if self._validate_wheel_metadata_basic(wheel_path, package_info):
                result.metadata_complete = True
            else:
                result.add_error("Basic metadata validation failed")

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

    def _build_temporary_wheel(self, source_path: Path) -> Optional[Path]:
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
                    timeout=60,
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
        agent_focus_msg = f"Installed package validation focuses on AI agent usability, not wheel compliance."

        result.check_wheel_contents_result = {
            "passed": None,
            "available": False,
            "reason": "Agent-focused validation: Checking package discoverability instead",
            "suggestion": f"For wheel validation, use: miri lint /path/to/{package_info.name}.whl",
            "agent_check": "Package structure analysis for AI tools",
            "issues": [],
        }

        result.twine_check_result = {
            "passed": None,
            "available": False,
            "reason": "Agent-focused validation: Checking metadata completeness instead",
            "suggestion": f"For PyPI validation, use: miri lint /path/to/{package_info.name}.whl",
            "agent_check": "API documentation availability for AI tools",
            "issues": [],
        }

        result.pydistcheck_result = {
            "passed": None,
            "available": False,
            "reason": "Agent-focused validation: Checking usage patterns instead",
            "suggestion": f"For distribution validation, use: miri lint /path/to/{package_info.name}.whl",
            "agent_check": "Code examples and usage patterns for AI tools",
            "issues": [],
        }

        result.pyroma_result = {
            "passed": None,
            "available": False,
            "reason": "Agent-focused validation: Checking MIRI compliance instead",
            "suggestion": f"For PyPI quality, use: miri lint /path/to/{package_info.name}.whl",
            "agent_check": "MIRI metadata files for AI agent integration",
            "issues": [],
        }

    def _validate_installed_package_metadata(
        self, package_path: Path, package_info: PackageInfo
    ) -> bool:
        """Validate metadata for an installed package.

        Args:
            package_path: Path to installed package
            package_info: Package information

        Returns:
            True if metadata is found and valid
        """
        try:
            # Look for .dist-info or .egg-info in parent directory
            if package_path.parent.exists():
                for item in package_path.parent.iterdir():
                    if item.is_dir() and (
                        item.name.endswith(".dist-info")
                        or item.name.endswith(".egg-info")
                    ):
                        # Check if this metadata belongs to our package
                        dist_name = item.name
                        if item.name.endswith(".dist-info"):
                            dist_name = dist_name[:-10]  # Remove .dist-info
                        elif item.name.endswith(".egg-info"):
                            dist_name = dist_name[:-9]  # Remove .egg-info

                        # Parse name from dist-info
                        parts = dist_name.split("-")
                        if len(parts) >= 1:
                            candidate_name = parts[0]

                            # Check if name matches (accounting for normalization)
                            normalized_package = package_info.name.replace(
                                "-", "_"
                            ).lower()
                            normalized_candidate = candidate_name.replace(
                                "-", "_"
                            ).lower()

                            if normalized_package == normalized_candidate:
                                # Found matching metadata directory
                                metadata_file = item / "METADATA"
                                if metadata_file.exists():
                                    return True
                                # For egg-info, check PKG-INFO
                                pkg_info_file = item / "PKG-INFO"
                                if pkg_info_file.exists():
                                    return True

            return False

        except Exception as e:
            self.logger.warning(f"Error validating installed package metadata: {e}")
            return False

    def _validate_wheel_structure_basic(self, wheel_path: Path) -> bool:
        """Basic wheel structure validation (fallback).

        Args:
            wheel_path: Path to wheel file

        Returns:
            True if wheel structure is valid
        """
        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                files = wheel_zip.namelist()

                # Check for required files
                has_metadata = any(f.endswith(".dist-info/METADATA") for f in files)
                has_wheel = any(f.endswith(".dist-info/WHEEL") for f in files)

                return has_metadata and has_wheel

        except Exception as e:
            self.logger.warning(f"Failed to validate wheel structure: {e}")
            return False

    def _validate_wheel_metadata_basic(
        self, wheel_path: Path, package_info: PackageInfo
    ) -> bool:
        """Basic wheel metadata validation (fallback).

        Args:
            wheel_path: Path to wheel file
            package_info: Package information

        Returns:
            True if metadata is valid
        """
        try:
            with zipfile.ZipFile(wheel_path, "r") as wheel_zip:
                # Find METADATA file
                metadata_files = [
                    f for f in wheel_zip.namelist() if f.endswith(".dist-info/METADATA")
                ]

                if not metadata_files:
                    return False

                # Read metadata
                metadata_content = wheel_zip.read(metadata_files[0]).decode("utf-8")

                # Check for required fields
                required_fields = ["Name:", "Version:"]
                for field in required_fields:
                    if field not in metadata_content:
                        return False

                return True

        except Exception as e:
            self.logger.warning(f"Failed to validate wheel metadata: {e}")
            return False

    def _calculate_standard_whl_score(self, result: StandardWHLResult) -> float:
        """Calculate overall standard WHL compliance score.

        Args:
            result: Validation result to score

        Returns:
            Score from 0-100
        """
        # Base score from core validations
        core_checks = [
            result.wheel_structure_valid,
            result.metadata_complete,
            result.dependencies_valid,
            result.platform_compatible,
        ]

        base_score = self._calculate_score(sum(core_checks), len(core_checks))

        # Bonus points for external tool validations
        external_tools_passed = result.external_tools_passed
        external_tools_available = sum(
            [
                self.check_wheel_contents.is_available(),
                self.twine_check.is_available(),
                self.pydistcheck.is_available(),
                self.pyroma.is_available(),
            ]
        )

        if external_tools_available > 0:
            external_bonus = (external_tools_passed / external_tools_available) * 10
            base_score = min(100.0, base_score + external_bonus)

        # Penalty for errors
        error_penalty = min(len(result.errors) * 5, 30)  # Max 30 point penalty
        final_score = max(0.0, base_score - error_penalty)

        return final_score
