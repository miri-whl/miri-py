"""Running the external quality tools over a package.

Split out of `analyze_cmd`, which reached 757 lines carrying both the
CLI command and the analyzer it drives.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Final, TypeAlias

from pydantic import ValidationError
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

from ...core.json_types import JsonObject
from ...core.timestamps import utc_stamp
from ...linter.analyzers.findings import BanditOutput
from ...linter.integrations import (
    ToolStatus,
    check_wheel_contents,
    pydistcheck,
    pyroma,
    run_tool,
    twine_check,
)
from ...linter.models.layers import BanditSeverity
from .analysis_report import (
    AnalysisReport,
    BanditReport,
    MiriReport,
    MypyReport,
    PylintReport,
    RadonReport,
    RuffReport,
    ToolReport,
    report_for,
)

ERROR_NO_VALID_TOOLS: Final[str] = "No valid tools specified"


class QualityTool(StrEnum):
    """The external tools `analyze-code` can run."""

    PYLINT = "pylint"
    MYPY = "mypy"
    RUFF = "ruff"
    BANDIT = "bandit"
    RADON = "radon"
    CHECK_WHEEL_CONTENTS = "check-wheel-contents"
    TWINE = "twine"
    PYROMA = "pyroma"
    PYDISTCHECK = "pydistcheck"

    @classmethod
    def named(cls, requested: list[str] | None) -> list[QualityTool]:
        """The tools a caller asked for, in declaration order.

        Args:
            requested: The names given on the command line, or None for
                every tool.

        Returns:
            The tools that exist, keeping this enum's order rather than
            the caller's. A name that is not a tool is dropped, which is
            what the membership filter this replaces did.
        """
        if not requested:
            return list(cls)
        wanted = set(requested)
        return [tool for tool in cls if tool.value in wanted]


# What one tool's runner is: it takes the package and a timeout, and
# reports. Spelled out because the dispatch table's values are these.
ToolRunner: TypeAlias = Callable[[Path, int], ToolReport]


# radon's complexity command, asked for JSON.
# What the MIRI analysis is recorded under in the report.
MIRI_TOOL_NAME: Final[str] = "miri"

RADON_COMMAND: Final[str] = "radon"
RADON_SUBCOMMAND: Final[str] = "cc"
RADON_JSON_FLAG: Final[str] = "-j"

FIELD_COMPLEXITY: Final[str] = "complexity"

# Each point of average complexity costs this much of the score.
COMPLEXITY_PENALTY_PER_POINT: Final[float] = 10.0

NO_SCORE: Final[float] = 0.0
PERFECT_SCORE: Final[float] = 100.0

# What one bandit finding costs this command's score. These are not the
# analyzer's penalties (25/10/5 in `findings/security.py`): the two
# scores mean different things and are reported separately, so they are
# named here rather than shared by accident.
BANDIT_HIGH_PENALTY: Final[float] = 20.0
BANDIT_MEDIUM_PENALTY: Final[float] = 10.0


class CodeQualityAnalyzer:
    """Comprehensive code quality analyzer using multiple tools."""

    def __init__(
        self, console: Console, verbose: bool = False, quiet: bool = False
    ) -> None:
        """Initialize the analyzer."""
        self.console = console
        self.verbose = verbose
        self.quiet = quiet

        # Which runner answers for each tool. The nine names were a dict
        # of string keys, so `--tools pylnt` was silently dropped by the
        # `if tool in self.available_tools` filter rather than rejected,
        # and a tool could be advertised here with no runner behind it.
        self.available_tools: dict[QualityTool, ToolRunner] = {
            QualityTool.PYLINT: self._run_pylint,
            QualityTool.MYPY: self._run_mypy,
            QualityTool.RUFF: self._run_ruff,
            QualityTool.BANDIT: self._run_bandit,
            QualityTool.RADON: self._run_radon,
            QualityTool.CHECK_WHEEL_CONTENTS: self._run_check_wheel_contents,
            QualityTool.TWINE: self._run_twine,
            QualityTool.PYROMA: self._run_pyroma,
            QualityTool.PYDISTCHECK: self._run_pydistcheck,
        }

    def analyze_package(
        self,
        package_path: Path,
        tools: list[str] | None = None,
        include_miri: bool = True,
        parallel: bool = True,
        timeout: int = 300,
    ) -> AnalysisReport:
        """Run comprehensive code quality analysis.

        Args:
            package_path: The package to analyse.
            tools: Which tools to run; every available tool by default.
            include_miri: Whether to add the MIRI analysis.
            parallel: Accepted and unused — the tools run in sequence.
            timeout: Seconds each tool is given.

        Returns:
            The report.

        Raises:
            ValueError: If none of the named tools is available.
        """
        available = QualityTool.named(tools)
        if not available:
            raise ValueError(ERROR_NO_VALID_TOOLS)

        report = AnalysisReport(
            package_path=str(package_path),
            tools_run=[tool.value for tool in available],
        )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=self.console,
            disable=self.quiet,
        ) as progress:
            task = progress.add_task("Running code analysis...", total=len(available))

            for index, tool in enumerate(available):
                progress.update(
                    task, description=f"Running {tool.value}...", completed=index
                )
                report.record(tool.value, self._run_one(tool, package_path, timeout))

            progress.update(task, completed=len(available))

        if include_miri:
            report.record(MIRI_TOOL_NAME, self._run_miri_analysis(package_path))

        report.summarise()
        report.timestamp = utc_stamp()

        return report

    def _run_one(
        self, tool: QualityTool, package_path: Path, timeout: int
    ) -> ToolReport:
        """Run one tool, reporting a tool that fails as a tool error.

        Args:
            tool: Which tool to run.
            package_path: The package to analyse.
            timeout: Seconds it is given.

        Returns:
            What it reported, or an error report.
        """
        try:
            result = self.available_tools[tool](package_path, timeout)
        except Exception as error:
            # Each runner shells out; one failing tool must not stop the
            # rest of the analysis.
            if self.verbose:
                self.console.print(f"❌ {tool}: {error}")
            return ToolReport(status=ToolStatus.ERROR, error=str(error))

        if self.verbose:
            self.console.print(f"✅ {tool}: {result.status}")
        return result

    def _run_pylint(self, package_path: Path, timeout: int) -> ToolReport:
        """Run pylint analysis."""
        import json

        try:
            cmd = ["pylint", str(package_path), "--output-format=json", "--score=yes"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # Parse pylint output
            if result.stdout:
                try:
                    messages = json.loads(result.stdout)
                except json.JSONDecodeError:
                    messages = []
            else:
                messages = []

            # Extract score from stderr (pylint outputs score there)
            score = 0.0
            if result.stderr:
                import re

                score_match = re.search(
                    r"Your code has been rated at ([\d.]+)/10", result.stderr
                )
                if score_match:
                    score = float(score_match.group(1)) * 10  # Convert to 0-100 scale

            return PylintReport(
                status=ToolStatus.COMPLETED,
                score=score,
                messages=messages,
                message_count=len(messages),
                exit_code=result.returncode,
            )

        except subprocess.TimeoutExpired:
            return ToolReport(status=ToolStatus.TIMEOUT)
        except FileNotFoundError:
            return ToolReport(status=ToolStatus.UNAVAILABLE)
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))

    def _run_mypy(self, package_path: Path, timeout: int) -> ToolReport:
        """Run mypy type checking."""

        try:
            cmd = ["mypy", str(package_path), "--no-error-summary"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # Count errors and warnings
            lines = result.stdout.split("\n") if result.stdout else []
            error_count = len(
                [line for line in lines if line.strip() and "error:" in line]
            )

            # Simple scoring: fewer errors = higher score
            max_errors = 50  # Arbitrary threshold
            score = max(0, 100 - (error_count / max_errors * 100))

            return MypyReport(
                status=ToolStatus.COMPLETED,
                score=score,
                error_count=error_count,
                output=result.stdout,
                exit_code=result.returncode,
            )

        except subprocess.TimeoutExpired:
            return ToolReport(status=ToolStatus.TIMEOUT)
        except FileNotFoundError:
            return ToolReport(status=ToolStatus.UNAVAILABLE)
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))

    def _run_ruff(self, package_path: Path, timeout: int) -> ToolReport:
        """Run ruff linting."""
        import json

        try:
            cmd = ["ruff", "check", str(package_path), "--format=json"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # Parse ruff JSON output
            violations = []
            if result.stdout:
                try:
                    violations = json.loads(result.stdout)
                except json.JSONDecodeError:
                    violations = []

            # Simple scoring based on violation count
            violation_count = len(violations)
            max_violations = 100  # Arbitrary threshold
            score = max(0, 100 - (violation_count / max_violations * 100))

            return RuffReport(
                status=ToolStatus.COMPLETED,
                score=score,
                violation_count=violation_count,
                violations=violations,
                exit_code=result.returncode,
            )

        except subprocess.TimeoutExpired:
            return ToolReport(status=ToolStatus.TIMEOUT)
        except FileNotFoundError:
            return ToolReport(status=ToolStatus.UNAVAILABLE)
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))

    def _run_bandit(self, package_path: Path, timeout: int) -> ToolReport:
        """Run bandit security analysis."""

        try:
            cmd = ["bandit", "-r", str(package_path), "-f", "json"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # This counted `r.get("issue_severity") == "HIGH"` off raw
            # dicts while the security analyzer counted the same stdout
            # through `BanditSeverity`, whose members are lowercase. Two
            # readers of one document, each with its own vocabulary, and
            # only one of them would survive bandit changing its casing.
            # `raw_results` keeps bandit's entries verbatim for the
            # payload, which republishes them untouched.
            output = _bandit_output(result.stdout)
            high_severity = output.count(BanditSeverity.HIGH)
            medium_severity = output.count(BanditSeverity.MEDIUM)

            score = max(
                0,
                PERFECT_SCORE
                - (
                    high_severity * BANDIT_HIGH_PENALTY
                    + medium_severity * BANDIT_MEDIUM_PENALTY
                ),
            )

            return BanditReport(
                status=ToolStatus.COMPLETED,
                score=score,
                total_issues=len(output.results),
                high_severity=high_severity,
                medium_severity=medium_severity,
                results=output.raw_results,
                exit_code=result.returncode,
            )

        except subprocess.TimeoutExpired:
            return ToolReport(status=ToolStatus.TIMEOUT)
        except FileNotFoundError:
            return ToolReport(status=ToolStatus.UNAVAILABLE)
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))

    def _run_radon(self, package_path: Path, timeout: int) -> ToolReport:
        """Run radon complexity analysis."""

        try:
            result = subprocess.run(
                [RADON_COMMAND, RADON_SUBCOMMAND, str(package_path), RADON_JSON_FLAG],
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            complexity_data = _parse_json_object(result.stdout)
            scores = [
                score
                for file_data in complexity_data.values()
                if isinstance(file_data, list)
                for item in file_data
                if isinstance(item, dict)
                and isinstance(score := item.get(FIELD_COMPLEXITY), int | float)
                and not isinstance(score, bool)
            ]

            function_count = len(scores)
            avg_complexity = sum(scores) / function_count if function_count else 0.0

            # Lower complexity earns a higher score.
            score = max(
                NO_SCORE,
                PERFECT_SCORE - (avg_complexity * COMPLEXITY_PENALTY_PER_POINT),
            )

            return RadonReport(
                status=ToolStatus.COMPLETED,
                score=score,
                average_complexity=avg_complexity,
                function_count=function_count,
                complexity_data=complexity_data,
                exit_code=result.returncode,
            )

        except subprocess.TimeoutExpired:
            return ToolReport(status=ToolStatus.TIMEOUT)
        except FileNotFoundError:
            return ToolReport(status=ToolStatus.UNAVAILABLE)
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))

    def _run_check_wheel_contents(self, package_path: Path, timeout: int) -> ToolReport:
        """Run check-wheel-contents against the package.

        Args:
            package_path: The wheel to analyse.
            timeout: Unused; the integration sets its own.

        Returns:
            The tool's report entry.
        """
        return report_for(
            run_tool(check_wheel_contents.CheckWheelContentsIntegration(), package_path)
        )

    def _run_twine(self, package_path: Path, timeout: int) -> ToolReport:
        """Run twine check against the package.

        Args:
            package_path: The wheel to analyse.
            timeout: Unused; the integration sets its own.

        Returns:
            The tool's report entry.
        """
        return report_for(run_tool(twine_check.TwineCheckIntegration(), package_path))

    def _run_pyroma(self, package_path: Path, timeout: int) -> ToolReport:
        """Run pyroma against the package.

        Args:
            package_path: The wheel to analyse.
            timeout: Unused; the integration sets its own.

        Returns:
            The tool's report entry.
        """
        return report_for(run_tool(pyroma.PyromaIntegration(), package_path))

    def _run_pydistcheck(self, package_path: Path, timeout: int) -> ToolReport:
        """Run pydistcheck against the package.

        Args:
            package_path: The wheel to analyse.
            timeout: Unused; the integration sets its own.

        Returns:
            The tool's report entry.
        """
        return report_for(run_tool(pydistcheck.PyDistCheckIntegration(), package_path))

    def _run_miri_analysis(self, package_path: Path) -> ToolReport:
        """Run MIRI-specific analysis."""
        try:
            from ...linter.main import MIRILinter

            linter = MIRILinter()
            result = linter.lint_package(package_path, profile="standard")

            return MiriReport(
                status=ToolStatus.COMPLETED,
                score=result.overall_score,
                is_valid=result.is_valid,
                errors=result.errors,
                warnings=result.warnings,
                suggestions=result.suggestions,
            )
        except Exception as e:
            return ToolReport(status=ToolStatus.ERROR, error=str(e))


def _bandit_output(stdout: str) -> BanditOutput:
    """bandit's JSON report, or an empty one.

    Args:
        stdout: What bandit printed.

    Returns:
        The parsed report. Unparseable output is an empty report, which
        is what the caller did with a bare `except json.JSONDecodeError`
        — the difference is that the severities are now the closed
        vocabulary the security analyzer already counts by.
    """
    if not stdout:
        return BanditOutput()
    try:
        return BanditOutput.model_validate_json(stdout)
    except (ValueError, ValidationError):
        return BanditOutput()


def _parse_json_object(text: str) -> JsonObject:
    """A tool's JSON output, when it produced a JSON object.

    Args:
        text: What the tool wrote to stdout.

    Returns:
        The object, or an empty one when the tool wrote nothing, wrote
        something that is not JSON, or wrote a JSON value that is not an
        object.
    """
    if not text:
        return {}

    try:
        document = json.loads(text)
    except json.JSONDecodeError:
        return {}

    return document if isinstance(document, dict) else {}
