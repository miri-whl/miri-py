"""MIRI analyze-code command - Comprehensive code quality analysis."""

from pathlib import Path
from typing import Any

import click
from pydantic import BaseModel, ConfigDict, Field
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ...linter.integrations import (
    check_wheel_contents,
    pydistcheck,
    pyroma,
    twine_check,
)
from ..main import MIRIContext
from ..output import ErrorCode, emit_error, emit_success, json_output_option


class AnalyzePayload(BaseModel):
    """Machine payload for `miri analyze-code`.

    The tool results arrive as nested dicts from a dozen external
    programs with no shared shape, so `results` is a genuine boundary
    value and stays typed as such rather than being forced into a model
    that would misrepresent what those tools return.
    """

    model_config = ConfigDict(frozen=True)

    command: str = Field(default="analyze-code")
    package: str = Field(default="")
    tools_requested: list[str] = Field(default_factory=list)
    results: dict[str, Any] = Field(default_factory=dict)


@click.command("analyze-code")
@click.argument("package_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--tools",
    multiple=True,
    type=click.Choice(
        [
            "pylint",
            "mypy",
            "ruff",
            "bandit",
            "radon",
            "check-wheel-contents",
            "twine",
            "pyroma",
            "pydistcheck",
        ]
    ),
    help="Specific tools to run (default: all available)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output file for results (JSON format)",
)
@click.option(
    "--format",
    type=click.Choice(["rich", "json", "csv", "table"]),
    default="rich",
    help="Output format",
)
@click.option(
    "--include-miri", is_flag=True, default=True, help="Include MIRI-specific analysis"
)
@click.option(
    "--parallel",
    is_flag=True,
    default=True,
    help="Run tools in parallel for faster analysis",
)
@click.option(
    "--timeout", type=int, default=300, help="Timeout for each tool in seconds"
)
@json_output_option
@click.pass_context
def analyze_code(
    ctx: click.Context,
    package_path: Path,
    tools: list[str],
    output: Path | None,
    format: str,
    include_miri: bool,
    parallel: bool,
    timeout: int,
) -> dict[str, Any]:
    """📊 Analyze code quality using multiple tools.

    Runs comprehensive code analysis including static analysis, type checking,
    security scanning, complexity analysis, and package quality assessment.

    \b
    Available Tools:
        • pylint          - Code quality and style analysis
        • mypy            - Static type checking
        • ruff            - Fast Python linter and formatter
        • bandit          - Security vulnerability scanner
        • radon           - Code complexity analysis
        • check-wheel-contents - Wheel structure validation
        • twine           - Package distribution checks
        • pyroma          - Package quality rating
        • pydistcheck     - Distribution validation

    \b
    Examples:
        miri analyze-code ./my-package                    # Run all tools
        miri analyze-code ./pkg --tools pylint,mypy      # Specific tools
        miri analyze-code ./pkg --format json -o results.json
        miri analyze-code ./pkg --no-include-miri        # Skip MIRI analysis

    \b
    Output Formats:
        rich    - Beautiful terminal output (default)
        json    - Machine-readable JSON format
        csv     - Spreadsheet-compatible CSV format
        table   - Simple table format
    """
    miri_ctx = MIRIContext.of(ctx)
    console = miri_ctx.console

    if not miri_ctx.quiet and not miri_ctx.json_output:
        console.print(
            Panel(
                f"📊 [bold cyan]Code Quality Analysis[/bold cyan]\n"
                f"Package: [green]{package_path}[/green]\n"
                f"Tools: [yellow]{', '.join(tools) if tools else 'all available'}[/yellow]",
                title="Analysis Started",
                border_style="cyan",
            )
        )

    # Initialize analyzer
    # Machine mode silences decoration as well as prose: a progress bar
    # is Rich writing cursor moves to stdout, which corrupts the payload
    # just as surely as a banner would (MIRI-CLI-011).
    analyzer = CodeQualityAnalyzer(
        console=console,
        verbose=miri_ctx.verbose,
        quiet=miri_ctx.quiet or miri_ctx.json_output,
    )

    # Run analysis
    try:
        results = analyzer.analyze_package(
            package_path=package_path,
            tools=list(tools) if tools else None,
            include_miri=include_miri,
            parallel=parallel,
            timeout=timeout,
        )
    except Exception as e:
        # A failure reported as an empty success is the exact shape
        # MIRI-CLI-013 exists to stop: a caller cannot tell "analyzed and
        # found nothing" from "did not analyze".
        if miri_ctx.json_output:
            emit_error(
                ErrorCode.ANALYSIS_FAILED,
                f"analysis failed for {package_path}: {e}",
                command="analyze-code",
            )
        console.print(f"❌ [red]Analysis error: {e}[/red]")
        if miri_ctx.verbose:
            console.print_exception()
        raise click.exceptions.Exit(1) from e

    # Display results
    if miri_ctx.json_output:
        # The shared flag puts the payload on stdout. `--format json`
        # keeps its own behaviour — it writes a file — which is why the
        # two are not folded together here.
        emit_success(
            AnalyzePayload(
                package=str(package_path),
                tools_requested=sorted(tools) if tools else [],
                results=results,
            )
        )
    elif format == "rich":
        display_rich_analysis(console, results, miri_ctx.verbose)
    elif format == "json" or output:
        save_json_analysis(results, output or Path("code-analysis-results.json"))
        if not miri_ctx.quiet:
            console.print(
                f"✅ Results saved to: {output or 'code-analysis-results.json'}"
            )
    elif format == "csv":
        save_csv_analysis(results, output or Path("code-analysis-results.csv"))
        if not miri_ctx.quiet:
            console.print(
                f"✅ Results saved to: {output or 'code-analysis-results.csv'}"
            )
    elif format == "table":
        display_table_analysis(console, results)

    return results


class CodeQualityAnalyzer:
    """Comprehensive code quality analyzer using multiple tools."""

    def __init__(self, console, verbose: bool = False, quiet: bool = False):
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

        results = {
            "package_path": str(package_path),
            "tools_run": available_tools,
            "tool_results": {},
            "summary": {},
            "timestamp": None,
        }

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
                    results["tool_results"][tool] = tool_result

                    if self.verbose:
                        self.console.print(
                            f"✅ {tool}: {tool_result.get('status', 'completed')}"
                        )

                except Exception as e:
                    error_result = {"status": "error", "error": str(e), "score": 0.0}
                    results["tool_results"][tool] = error_result

                    if self.verbose:
                        self.console.print(f"❌ {tool}: {e}")

            progress.update(main_task, completed=len(available_tools))

        # Include MIRI analysis if requested
        if include_miri:
            results["tool_results"]["miri"] = self._run_miri_analysis(package_path)

        # Generate summary
        results["summary"] = self._generate_summary(results["tool_results"])

        # Add timestamp
        from datetime import datetime

        results["timestamp"] = datetime.now().isoformat()

        return results

    def _run_pylint(self, package_path: Path, timeout: int) -> dict[str, Any]:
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

            return {
                "status": "completed",
                "score": score,
                "messages": messages,
                "message_count": len(messages),
                "exit_code": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "score": 0.0}
        except FileNotFoundError:
            return {"status": "not_available", "score": 0.0}
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_mypy(self, package_path: Path, timeout: int) -> dict[str, Any]:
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

            return {
                "status": "completed",
                "score": score,
                "error_count": error_count,
                "output": result.stdout,
                "exit_code": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "score": 0.0}
        except FileNotFoundError:
            return {"status": "not_available", "score": 0.0}
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_ruff(self, package_path: Path, timeout: int) -> dict[str, Any]:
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

            return {
                "status": "completed",
                "score": score,
                "violation_count": violation_count,
                "violations": violations,
                "exit_code": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "score": 0.0}
        except FileNotFoundError:
            return {"status": "not_available", "score": 0.0}
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_bandit(self, package_path: Path, timeout: int) -> dict[str, Any]:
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

            return {
                "status": "completed",
                "score": score,
                "total_issues": len(results),
                "high_severity": high_severity,
                "medium_severity": medium_severity,
                "results": results,
                "exit_code": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "score": 0.0}
        except FileNotFoundError:
            return {"status": "not_available", "score": 0.0}
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_radon(self, package_path: Path, timeout: int) -> dict[str, Any]:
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

            return {
                "status": "completed",
                "score": score,
                "average_complexity": avg_complexity,
                "function_count": function_count,
                "complexity_data": complexity_data,
                "exit_code": result.returncode,
            }

        except subprocess.TimeoutExpired:
            return {"status": "timeout", "score": 0.0}
        except FileNotFoundError:
            return {"status": "not_available", "score": 0.0}
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_check_wheel_contents(
        self, package_path: Path, timeout: int
    ) -> dict[str, Any]:
        """Run check-wheel-contents analysis."""
        try:
            # Use existing integration
            result = check_wheel_contents.CheckWheelContentsIntegration().run_analysis(
                package_path
            )
            return {
                "status": "completed",
                "score": result.get("score", 0.0),
                "issues": result.get("issues", []),
                "suggestions": result.get("suggestions", []),
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_twine(self, package_path: Path, timeout: int) -> dict[str, Any]:
        """Run twine check analysis."""
        try:
            # Use existing integration
            result = twine_check.TwineCheckIntegration().run_analysis(package_path)
            return {
                "status": "completed",
                "score": result.get("score", 0.0),
                "issues": result.get("issues", []),
                "suggestions": result.get("suggestions", []),
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_pyroma(self, package_path: Path, timeout: int) -> dict[str, Any]:
        """Run pyroma analysis."""
        try:
            # Use existing integration
            result = pyroma.PyromaIntegration().run_analysis(package_path)
            return {
                "status": "completed",
                "score": result.get("score", 0.0),
                "rating": result.get("rating", "Unknown"),
                "suggestions": result.get("suggestions", []),
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_pydistcheck(self, package_path: Path, timeout: int) -> dict[str, Any]:
        """Run pydistcheck analysis."""
        try:
            # Use existing integration
            result = pydistcheck.PydistcheckIntegration().run_analysis(package_path)
            return {
                "status": "completed",
                "score": result.get("score", 0.0),
                "issues": result.get("issues", []),
                "suggestions": result.get("suggestions", []),
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _run_miri_analysis(self, package_path: Path) -> dict[str, Any]:
        """Run MIRI-specific analysis."""
        try:
            from ...linter.main import MIRILinter

            linter = MIRILinter()
            result = linter.lint_package(package_path, profile="standard")

            return {
                "status": "completed",
                "score": result.overall_score,
                "is_valid": result.is_valid,
                "errors": result.errors,
                "warnings": result.warnings,
                "suggestions": result.suggestions,
            }
        except Exception as e:
            return {"status": "error", "error": str(e), "score": 0.0}

    def _generate_summary(self, tool_results: dict[str, Any]) -> dict[str, Any]:
        """Generate analysis summary."""
        completed_tools = [
            tool
            for tool, result in tool_results.items()
            if result.get("status") == "completed"
        ]

        scores = [
            result.get("score", 0.0)
            for result in tool_results.values()
            if result.get("status") == "completed" and "score" in result
        ]

        return {
            "tools_run": len(tool_results),
            "tools_completed": len(completed_tools),
            "tools_failed": len(tool_results) - len(completed_tools),
            "average_score": sum(scores) / len(scores) if scores else 0.0,
            "min_score": min(scores) if scores else 0.0,
            "max_score": max(scores) if scores else 0.0,
            "overall_grade": self._calculate_grade(
                sum(scores) / len(scores) if scores else 0.0
            ),
        }

    def _calculate_grade(self, score: float) -> str:
        """Calculate letter grade from score."""
        if score >= 90:
            return "A"
        elif score >= 80:
            return "B"
        elif score >= 70:
            return "C"
        elif score >= 60:
            return "D"
        else:
            return "F"


def display_rich_analysis(console, results: dict[str, Any], verbose: bool) -> None:
    """Display analysis results using Rich formatting."""
    summary = results.get("summary", {})

    # Summary panel
    summary_text = (
        f"Average Score: [bold green]{summary.get('average_score', 0):.1f}/100[/bold green] "
        f"([bold]{summary.get('overall_grade', 'F')}[/bold])\n"
        f"Tools Completed: {summary.get('tools_completed', 0)}/{summary.get('tools_run', 0)}\n"
        f"Score Range: {summary.get('min_score', 0):.1f} - {summary.get('max_score', 0):.1f}"
    )

    console.print(
        Panel(
            summary_text,
            title="📊 Analysis Summary",
            border_style="green" if summary.get("average_score", 0) >= 70 else "yellow",
        )
    )

    # Tool results table
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Tool", style="cyan", no_wrap=True)
    table.add_column("Status", style="white")
    table.add_column("Score", style="white", justify="right")
    table.add_column("Details", style="dim")

    for tool, result in results.get("tool_results", {}).items():
        status = result.get("status", "unknown")
        score = result.get("score", 0.0)

        # Status formatting
        if status == "completed":
            status_display = "✅ PASS"
        elif status == "error":
            status_display = "❌ ERROR"
        elif status == "timeout":
            status_display = "⏱️ TIMEOUT"
        else:
            status_display = f"❓ {status.upper()}"

        # Details
        details = ""
        if status == "completed":
            if "violation_count" in result:
                details = f"{result['violation_count']} issues"
            elif "error_count" in result:
                details = f"{result['error_count']} errors"
            elif "total_issues" in result:
                details = f"{result['total_issues']} issues"
        elif status == "error":
            details = result.get("error", "Unknown error")

        table.add_row(
            tool, status_display, f"{score:.1f}" if score > 0 else "-", details
        )

    console.print("\n")
    console.print(table)


def save_json_analysis(results: dict[str, Any], output_path: Path) -> None:
    """Save analysis results to JSON file."""
    import json

    with output_path.open("w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False, default=str)


def save_csv_analysis(results: dict[str, Any], output_path: Path) -> None:
    """Save analysis results to CSV file."""
    import csv

    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)

        # Header
        writer.writerow(["Tool", "Status", "Score", "Details"])

        # Tool results
        for tool, result in results.get("tool_results", {}).items():
            status = result.get("status", "unknown")
            score = result.get("score", 0.0)

            # Details based on tool type
            details = ""
            if "violation_count" in result:
                details = f"{result['violation_count']} violations"
            elif "error_count" in result:
                details = f"{result['error_count']} errors"
            elif "total_issues" in result:
                details = f"{result['total_issues']} issues"
            elif status == "error":
                details = result.get("error", "Unknown error")

            writer.writerow([tool, status, f"{score:.1f}", details])


def display_table_analysis(console, results: dict[str, Any]) -> None:
    """Display analysis results in simple table format."""
    console.print("\n[bold]Code Quality Analysis Results[/bold]")
    console.print("=" * 50)

    for tool, result in results.get("tool_results", {}).items():
        status = result.get("status", "unknown")
        score = result.get("score", 0.0)

        console.print(f"{tool:20} | {status:10} | {score:6.1f}")

    console.print("=" * 50)

    summary = results.get("summary", {})
    console.print(f"Average Score: {summary.get('average_score', 0):.1f}/100")
    console.print(f"Overall Grade: {summary.get('overall_grade', 'F')}")
