"""External Tools Validator for industry-standard wheel validation.

This validator runs external tools like twine, check-wheel-contents, pydistcheck,
and pyroma to validate wheel files against industry standards. This is separate
from the StandardWHL validator which focuses on MIRI-specific wheel content.
"""

import logging
from pathlib import Path

from ..constants.validation import VALIDATION_LAYER_EXTERNAL_TOOLS
from ..integrations.check_wheel_contents import CheckWheelContentsIntegration
from ..integrations.pydistcheck import PyDistCheckIntegration
from ..integrations.pyroma import PyromaIntegration
from ..integrations.twine_check import TwineCheckIntegration

# The linter's PackageInfo, not core.models' -- they share a name and
# not a shape. This file read `.package_type`, which only the linter's
# has, while annotating the other; it worked because the caller passes
# the right one, and the annotation simply said otherwise.
from ..models.results import ExternalToolsResult, PackageInfo
from .base import BaseValidator


class ExternalToolsValidator(BaseValidator[ExternalToolsResult]):
    """Validator for external industry-standard tools.

    This validator runs external tools that check wheel files against
    industry standards and packaging best practices. Each tool validates
    different aspects:

    - twine check: PyPI upload readiness and metadata compliance
    - check-wheel-contents: Wheel structure and content validation
    - pydistcheck: Distribution quality and consistency checks
    - pyroma: Package metadata quality assessment

    This is separate from StandardWHL validation which focuses on
    MIRI-specific content requirements.
    """

    def __init__(self, config=None) -> None:
        """Initialize external tools validator."""
        super().__init__(config)
        self.logger = logging.getLogger(__name__)

        # Initialize external tool integrations
        self.check_wheel_contents = CheckWheelContentsIntegration()
        self.twine_check = TwineCheckIntegration()
        self.pydistcheck = PyDistCheckIntegration()
        self.pyroma = PyromaIntegration()

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> ExternalToolsResult:
        """Validate package using external industry-standard tools.

        Args:
            package_path: Path to package (wheel file, source dir, or installed package)
            package_info: Package information

        Returns:
            ExternalToolsResult with tool validation results and overall assessment
        """
        self.logger.info(f"Running external tools validation for {package_info.name}")

        result = ExternalToolsResult(
            is_valid=True,
            score=0.0,
            package_name=package_info.name,
            package_version=package_info.version,
            package_type=package_info.package_type,
            validation_layer=VALIDATION_LAYER_EXTERNAL_TOOLS,
        )

        # Determine if we can run tools (only on wheel files)
        can_run_tools = package_path.suffix.lower() == ".whl"

        if not can_run_tools:
            self._set_tools_not_available_for_package_type(result, package_info)
            return result

        # Run each external tool
        self._run_check_wheel_contents(package_path, result)
        self._run_twine_check(package_path, result)
        self._run_pydistcheck(package_path, result)
        self._run_pyroma(package_path, result)

        # Calculate overall score
        result.score = self._calculate_external_tools_score(result)

        self.logger.info(
            f"External tools validation complete. Score: {result.score:.1f}/100"
        )
        return result

    def _run_check_wheel_contents(
        self, wheel_path: Path, result: ExternalToolsResult
    ) -> None:
        """Run check-wheel-contents validation."""
        if self.check_wheel_contents.is_available():
            self.logger.info("Running check-wheel-contents validation")
            check_result = self.check_wheel_contents.validate(wheel_path)
            result.check_wheel_contents_result = check_result

            if not check_result.get("passed", False):
                for issue in check_result.get("issues", []):
                    result.add_warning(f"Wheel structure: {issue}")
        else:
            result.check_wheel_contents_result = {
                "passed": None,
                "available": False,
                "reason": "Tool not installed",
                "suggestion": "Install with: pip install check-wheel-contents",
                "issues": [],
            }

    def _run_twine_check(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run twine check validation."""
        if self.twine_check.is_available():
            self.logger.info("Running twine check validation")
            twine_result = self.twine_check.validate(wheel_path)
            result.twine_check_result = twine_result

            if not twine_result.get("passed", False):
                for issue in twine_result.get("issues", []):
                    result.add_warning(f"PyPI readiness: {issue}")
        else:
            result.twine_check_result = {
                "passed": None,
                "available": False,
                "reason": "Tool not installed",
                "suggestion": "Install with: pip install twine",
                "issues": [],
            }

    def _run_pydistcheck(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run pydistcheck validation."""
        if self.pydistcheck.is_available():
            self.logger.info("Running pydistcheck validation")
            pydist_result = self.pydistcheck.validate(wheel_path)
            result.pydistcheck_result = pydist_result

            if not pydist_result.get("passed", False):
                for issue in pydist_result.get("issues", []):
                    result.add_warning(f"Distribution quality: {issue}")
        else:
            result.pydistcheck_result = {
                "passed": None,
                "available": False,
                "reason": "Tool not installed",
                "suggestion": "Install with: pip install pydistcheck",
                "issues": [],
            }

    def _run_pyroma(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run pyroma validation."""
        if self.pyroma.is_available():
            self.logger.info("Running pyroma validation")
            pyroma_result = self.pyroma.validate(wheel_path)
            result.pyroma_result = pyroma_result

            if not pyroma_result.get("passed", False):
                # Check if it's unavailable due to wheel format limitations
                if not pyroma_result.get("available", True):
                    result.add_warning(
                        "Pyroma validation not available for wheel files"
                    )
                else:
                    result.add_warning("Package quality issues found (pyroma)")

                for issue in pyroma_result.get("issues", []):
                    result.add_warning(f"Metadata quality: {issue}")
        else:
            result.pyroma_result = {
                "passed": None,
                "available": False,
                "reason": "Tool not installed",
                "suggestion": "Install with: pip install pyroma",
                "issues": [],
            }

    def _set_tools_not_available_for_package_type(
        self, result: ExternalToolsResult, package_info: PackageInfo
    ) -> None:
        """Set all tools as not available for non-wheel package types."""
        package_type_name = {
            "wheel": "wheel file",
            "source": "source directory",
            "installed": "installed package",
        }.get(package_info.package_type, package_info.package_type)

        reason = f"External tools only work with wheel files, not {package_type_name}"
        suggestion = f"For external tool validation, use: miri lint /path/to/{package_info.name}.whl"

        for tool_name in [
            "check_wheel_contents",
            "twine_check",
            "pydistcheck",
            "pyroma",
        ]:
            setattr(
                result,
                f"{tool_name}_result",
                {
                    "passed": None,
                    "available": False,
                    "reason": reason,
                    "suggestion": suggestion,
                    "issues": [],
                },
            )

        result.add_warning(f"External tools validation skipped for {package_type_name}")

    def _calculate_external_tools_score(self, result: ExternalToolsResult) -> float:
        """Calculate overall external tools score.

        Args:
            result: External tools validation result

        Returns:
            Score from 0-100 based on tool results
        """
        # Get all tool results
        tool_results = [
            result.check_wheel_contents_result,
            result.twine_check_result,
            result.pydistcheck_result,
            result.pyroma_result,
        ]

        # Count available and passing tools
        available_tools = 0
        passed_tools = 0

        for tool_result in tool_results:
            if tool_result and tool_result.get("available", True):
                available_tools += 1
                if tool_result.get("passed", False):
                    passed_tools += 1

        # Calculate base score from tool pass rate
        if available_tools > 0:
            base_score = (passed_tools / available_tools) * 100
        else:
            # No tools available - score based on package type
            base_score = 0.0

        # Apply warning penalties (minor issues don't affect score much)
        warning_penalty = len(result.warnings) * 2  # 2 points per warning
        final_score = max(0.0, base_score - warning_penalty)

        return min(100.0, final_score)
