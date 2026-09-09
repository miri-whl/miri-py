"""Running the external quality tools over a package.

Split out of `analyze_cmd`, which reached 757 lines carrying both the
CLI command and the analyzer it drives.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

from ...linter.integrations import (
    ToolStatus,
    check_wheel_contents,
    pydistcheck,
    pyroma,
    run_tool,
    twine_check,
)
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


class CodeQualityAnalyzer:
    """Comprehensive code quality analyzer using multiple tools."""

    def __init__(
        self, console: Console, verbose: bool = False, quiet: bool = False
    ) -> None:
        """Initialize the analyzer."""
        self.console = console
        self.verbose = verbose
        self.quiet = quiet

        # Tool configurations
        self.available_tools = {
            "pylint": self._run_pylint,
            "mypy": self._run_mypy,
            "ruff": self._run_ruff,
            "bandit": self._run_bandit,
            "radon": self._run_radon,
            "check-wheel-contents": self._run_check_wheel_contents,
            "twine": self._run_twine,
            "pyroma": self._run_pyroma,
            "pydistcheck": self._run_pydistcheck,
        }

    def analyze_package(
        self,
        package_path: Path,
        tools: list[str] | None = None,
        include_miri: bool = True,
        parallel: bool = True,
        timeout: int = 300,
    ) -> dict[str, Any]:
        """Run comprehensive code quality analysis."""

        # Determine which tools to run
        tools_to_run = tools or list(self.available_tools.keys())

        # Filter available tools
        available_tools = [
            tool for tool in tools_to_run if tool in self.available_tools
        ]

        if not available_tools:
            raise ValueError("No valid tools specified")

        report = AnalysisReport(
            package_path=str(package_path),
            tools_run=available_tools,
        )

        # Run tools with progress tracking
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=self.console,
            disable=self.quiet,
        ) as progress:
            main_task = progress.add_task(
                "Running code analysis...", total=len(available_tools)
            )

            for i, tool in enumerate(available_tools):
                progress.update(
                    main_task, description=f"Running {tool}...", completed=i
                )

                try:
                    tool_result = self.available_tools[tool](package_path, timeout)
                    report.record(tool, tool_result)

                    if self.verbose:
                        self.console.print(f"✅ {tool}: {tool_result.status}")

                except Exception as e:
                    report.record(
                        tool, ToolReport(status=ToolStatus.ERROR, error=str(e))
                    )

                    if self.verbose:
                        self.console.print(f"❌ {tool}: {e}")

            progress.update(main_task, completed=len(available_tools))

        # Include MIRI analysis if requested
        if include_miri:
            report.record("miri", self._run_miri_analysis(package_path))

        report.summarise()
        report.timestamp = datetime.now(UTC).isoformat(timespec="seconds")

        return report.to_wire()

    def _run_pylint(self, package_path: Path, timeout: int) -> ToolReport:
        """Run pylint analysis."""
        import json
        import subprocess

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
        import subprocess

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
        import subprocess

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
        import json
        import subprocess

        try:
            cmd = ["bandit", "-r", str(package_path), "-f", "json"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # Parse bandit JSON output
            report = {}
            if result.stdout:
                try:
                    report = json.loads(result.stdout)
                except json.JSONDecodeError:
                    report = {}

            # Extract metrics
            results = report.get("results", [])
            high_severity = len(
                [r for r in results if r.get("issue_severity") == "HIGH"]
            )
            medium_severity = len(
                [r for r in results if r.get("issue_severity") == "MEDIUM"]
            )

            # Scoring based on severity
            score = max(0, 100 - (high_severity * 20 + medium_severity * 10))

            return BanditReport(
                status=ToolStatus.COMPLETED,
                score=score,
                total_issues=len(results),
                high_severity=high_severity,
                medium_severity=medium_severity,
                results=results,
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
        import json
        import subprocess

        try:
            cmd = ["radon", "cc", str(package_path), "-j"]

            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout
            )

            # Parse radon JSON output
            complexity_data = {}
            if result.stdout:
                try:
                    complexity_data = json.loads(result.stdout)
                except json.JSONDecodeError:
                    complexity_data = {}

            # Calculate average complexity
            total_complexity = 0
            function_count = 0

            for file_data in complexity_data.values():
                for item in file_data:
                    if isinstance(item, dict) and "complexity" in item:
                        total_complexity += item["complexity"]
                        function_count += 1

            avg_complexity = (
                total_complexity / function_count if function_count > 0 else 0
            )

            # Scoring: lower complexity = higher score
            score = max(0, 100 - (avg_complexity * 10))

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
