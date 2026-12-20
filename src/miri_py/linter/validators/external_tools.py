"""External Tools Validator for industry-standard wheel validation.

This validator runs external tools like twine, check-wheel-contents, pydistcheck,
and pyroma to validate wheel files against industry standards. This is separate
from the StandardWHL validator which focuses on MIRI-specific wheel content.
"""

import logging
from pathlib import Path
from typing import Final

# The linter's PackageInfo, not core.models' -- they share a name and
# not a shape. This file read `.package_type`, which only the linter's
# has, while annotating the other; it worked because the caller passes
# the right one, and the annotation simply said otherwise.
from ...core.models import AppConfig
from ...features.analyze.engine.integrations import ExternalTool, ExternalToolResult
from ...features.analyze.engine.integrations.check_wheel_contents import (
    CheckWheelContentsIntegration,
)
from ...features.analyze.engine.integrations.pydistcheck import PyDistCheckIntegration
from ...features.analyze.engine.integrations.pyroma import PyromaIntegration
from ...features.analyze.engine.integrations.twine_check import TwineCheckIntegration
from ..layers import ValidationLayer
from ..models.layers import ExternalToolsResult
from ..models.results import PackageInfo
from .base import BaseValidator

# Points one finding from a tool that rejected the wheel costs. Was a bare
# `2` applied to every warning on the layer, which included the line
# saying pyroma cannot read wheels, so every wheel paid it.
ISSUE_PENALTY_POINTS: Final[float] = 2.0

# The layer's score scale.
LAYER_SCORE_MAX: Final[float] = 100.0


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

    def __init__(self, config: AppConfig | None = None) -> None:
        """Initialize external tools validator.

        Args:
            config: Validation configuration. Defaults are read from the
                environment when none is given; the base validator
                requires a real one.
        """
        super().__init__(config if config is not None else AppConfig())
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
            validation_layer=ValidationLayer.EXTERNAL_TOOLS.log_name(),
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

    def _record_tool(
        self,
        tool: ExternalTool,
        wheel_path: Path,
        label: str,
        install_hint: str,
    ) -> ExternalToolResult:
        """Run one tool and record what it says.

        Four methods did this, differing only in the tool, the log line
        and the install hint — and each read the raw dict with `.get`
        before storing it, so the same keys were spelled out four times.

        Warnings are not raised here: pyroma emits a summary line before
        its issues, and folding that in would have reordered the output.

        Args:
            tool: The integration to run.
            wheel_path: The wheel to validate.
            label: What to call the tool in the log.
            install_hint: How to install it, when it is missing.

        Returns:
            The recorded result.
        """
        if not tool.is_available():
            return ExternalToolResult.not_installed(install_hint)

        self.logger.info(f"Running {label} validation")
        return ExternalToolResult.model_validate(tool.validate(wheel_path))

    @staticmethod
    def _warn_issues(
        result: ExternalToolsResult, recorded: ExternalToolResult, prefix: str
    ) -> None:
        """Report each issue a failing tool raised.

        Args:
            result: The layer result to warn into.
            recorded: What the tool reported.
            prefix: What to prefix each issue with.
        """
        if recorded.passed:
            return
        for issue in recorded.issues:
            result.add_warning(f"{prefix}: {issue}")

    def _run_check_wheel_contents(
        self, wheel_path: Path, result: ExternalToolsResult
    ) -> None:
        """Run check-wheel-contents validation.

        Args:
            wheel_path: The wheel to validate.
            result: The layer result to record into.
        """
        recorded = self._record_tool(
            self.check_wheel_contents,
            wheel_path,
            "check-wheel-contents",
            "pip install check-wheel-contents",
        )
        result.check_wheel_contents_result = recorded
        self._warn_issues(result, recorded, "Wheel structure")

    def _run_twine_check(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run twine check validation.

        Args:
            wheel_path: The wheel to validate.
            result: The layer result to record into.
        """
        recorded = self._record_tool(
            self.twine_check, wheel_path, "twine check", "pip install twine"
        )
        result.twine_check_result = recorded
        self._warn_issues(result, recorded, "PyPI readiness")

    def _run_pydistcheck(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run pydistcheck validation.

        Args:
            wheel_path: The wheel to validate.
            result: The layer result to record into.
        """
        recorded = self._record_tool(
            self.pydistcheck, wheel_path, "pydistcheck", "pip install pydistcheck"
        )
        result.pydistcheck_result = recorded
        self._warn_issues(result, recorded, "Distribution quality")

    def _run_pyroma(self, wheel_path: Path, result: ExternalToolsResult) -> None:
        """Run pyroma validation.

        pyroma is the one that differs: it answers `available: False` for
        a wheel rather than failing, which deserves its own message
        instead of being reported as a quality problem. That summary line
        precedes the issues, which is why it is spelled out here.

        Args:
            wheel_path: The wheel to validate.
            result: The layer result to record into.
        """
        recorded = self._record_tool(
            self.pyroma, wheel_path, "pyroma", "pip install pyroma"
        )
        result.pyroma_result = recorded

        if not recorded.passed:
            if not recorded.available:
                # Said "not available for wheel files" whatever the cause,
                # including pyroma simply not being installed.
                result.add_warning(f"Pyroma did not run: {recorded.reason}")
            else:
                result.add_warning("Package quality issues found (pyroma)")
        self._warn_issues(result, recorded, "Metadata quality")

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
        # `miri lint`, named here, was removed in 0.7.0. `analyze-code`
        # is what runs these four tools against a wheel now.
        suggestion = (
            "For external tool validation, use: "
            f"miri analyze-code /path/to/{package_info.name}.whl"
        )

        # These were dicts `setattr` into fields typed
        # `ExternalToolResult | None`. Pydantic does not validate on
        # assignment here, so the fields held dicts and anything reading
        # `.available` off them raised.
        skipped = ExternalToolResult(
            passed=None, available=False, reason=reason, suggestion=suggestion
        )
        result.check_wheel_contents_result = skipped
        result.twine_check_result = skipped
        result.pydistcheck_result = skipped
        result.pyroma_result = skipped

        result.add_warning(f"External tools validation skipped for {package_type_name}")

    def _calculate_external_tools_score(self, result: ExternalToolsResult) -> float:
        """Calculate overall external tools score.

        Over the tools that reached a verdict, not the ones that were
        installed: a tool that timed out or could not be launched used
        to count as one that rejected the wheel. With no verdict at all
        the score is 0.0 and means nothing, which `result.measured()`
        says and `LinterReport.base_score` honours by leaving the layer
        out of the blend.

        Args:
            result: External tools validation result

        Returns:
            Score from 0-100: the pass rate, less a penalty per finding
            from a tool that rejected the wheel.
        """
        verdicts = result.verdicts()
        if not verdicts:
            return 0.0

        passed = sum(1 for verdict in verdicts if verdict.succeeded())
        pass_rate = passed / len(verdicts) * LAYER_SCORE_MAX

        # Counted from the rejecting tools' own findings rather than from
        # `result.warnings`, which also carries lines about tools that
        # never ran.
        findings = sum(len(verdict.issues) for verdict in verdicts if verdict.failed())
        penalised = pass_rate - findings * ISSUE_PENALTY_POINTS

        return min(LAYER_SCORE_MAX, max(0.0, penalised))
