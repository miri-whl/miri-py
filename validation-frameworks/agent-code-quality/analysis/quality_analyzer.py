"""Real quality analyzer using industry-standard Python tools."""

import json
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass
class QualityMetrics:
    """Quality metrics for code analysis."""

    overall_score: float = 0.0
    pylint_score: float = 0.0
    complexity_score: float = 0.0
    documentation_score: float = 0.0
    security_score: float = 0.0
    style_score: float = 0.0
    lines_of_code: int = 0
    cyclomatic_complexity: float = 0.0
    maintainability_index: float = 0.0
    security_issues: int = 0
    style_violations: int = 0
    docstring_coverage: float = 0.0
    analysis_timestamp: float = field(default_factory=lambda: time.time())

    # Additional detailed metrics
    tool_outputs: dict[str, Any] = field(default_factory=dict)
    error_messages: list[str] = field(default_factory=list)
    raw_results: dict[str, Any] = field(default_factory=dict)


class QualityAnalyzer:
    """Real quality analyzer using industry-standard Python tools."""

    def __init__(self) -> None:
        """Initialize analyzer with tool availability checks."""
        self.available_tools = self._check_tool_availability()

    def _check_tool_availability(self) -> dict[str, bool]:
        """Check which quality analysis tools are available."""
        tools = {
            "pylint": self._check_command("pylint"),
            "flake8": self._check_command("flake8"),
            "bandit": self._check_command("bandit"),
            "radon": self._check_command("radon"),
            "pydocstyle": self._check_command("pydocstyle"),
        }
        print(f"📋 Available quality tools: {[k for k, v in tools.items() if v]}")
        return tools

    def _check_command(self, command: str) -> bool:
        """Check if a command is available in the system."""
        return shutil.which(command) is not None

    def analyze_code(
        self, code_content: str, filename: str = "code.py"
    ) -> QualityMetrics:
        """Analyze code quality using real tools."""
        metrics = QualityMetrics()

        # Create temporary file for analysis
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False
        ) as temp_file:
            temp_file.write(code_content)
            temp_path = Path(temp_file.name)

        try:
            # Run all available analysis tools
            if self.available_tools.get("pylint"):
                metrics.pylint_score = self._run_pylint(temp_path, metrics)
            else:
                metrics.pylint_score = self._simple_pylint_alternative(code_content)

            if self.available_tools.get("radon"):
                self._run_radon(temp_path, metrics)
            else:
                self._simple_complexity_analysis(code_content, metrics)

            if self.available_tools.get("bandit"):
                self._run_bandit(temp_path, metrics)
            else:
                self._simple_security_analysis(code_content, metrics)

            if self.available_tools.get("flake8"):
                self._run_flake8(temp_path, metrics)
            else:
                self._simple_style_analysis(code_content, metrics)

            if self.available_tools.get("pydocstyle"):
                self._run_pydocstyle(temp_path, metrics)
            else:
                self._simple_documentation_analysis(code_content, metrics)

            # Calculate basic metrics
            metrics.lines_of_code = len(
                [
                    line
                    for line in code_content.splitlines()
                    if line.strip() and not line.strip().startswith("#")
                ]
            )

            # Calculate overall score
            metrics.overall_score = self._calculate_overall_score(metrics)

        except Exception as e:
            metrics.error_messages.append(f"Analysis error: {str(e)}")
        finally:
            # Clean up temporary file
            temp_path.unlink(missing_ok=True)

        return metrics

    def _run_pylint(self, file_path: Path, metrics: QualityMetrics) -> float:
        """Run Pylint analysis."""
        try:
            result = subprocess.run(
                ["pylint", str(file_path), "--output-format=json", "--score=yes"],
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.stdout:
                # Try to extract JSON output
                try:
                    pylint_data = json.loads(result.stdout)
                    metrics.tool_outputs["pylint"] = pylint_data
                except json.JSONDecodeError:
                    pass

            # Extract score from stderr (where pylint puts the score)
            score_match = re.search(
                r"Your code has been rated at ([\d\.-]+)/10", result.stderr
            )

            if score_match:
                score = float(score_match.group(1))
                return max(0.0, score)  # Ensure non-negative

            return 5.0  # Default if can't parse score

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
            metrics.error_messages.append(f"Pylint error: {str(e)}")
            return 5.0

    def _simple_pylint_alternative(self, code_content: str) -> float:
        """Simple alternative when pylint is not available."""
        score = 8.0

        # Basic code quality checks
        if "import *" in code_content:
            score -= 1.0
        if len(re.findall(r"^\s*def\s+\w+.*:\s*$", code_content, re.MULTILINE)) > 0:
            # Check for functions without docstrings
            functions_without_docs = len(
                re.findall(
                    r'^\s*def\s+\w+.*:\s*\n(?!\s*""")', code_content, re.MULTILINE
                )
            )
            if functions_without_docs > 0:
                score -= 0.5

        return max(0.0, score)

    def _run_radon(self, file_path: Path, metrics: QualityMetrics) -> None:
        """Run Radon complexity analysis."""
        try:
            # Cyclomatic complexity
            result = subprocess.run(
                ["radon", "cc", str(file_path), "-j"],
                capture_output=True,
                text=True,
                timeout=15,
            )

            if result.stdout:
                try:
                    cc_data = json.loads(result.stdout)
                    if str(file_path) in cc_data:
                        file_data = cc_data[str(file_path)]
                        if isinstance(file_data, list):
                            complexities = [
                                item.get("complexity", 1)
                                if isinstance(item, dict)
                                else 1
                                for item in file_data
                            ]
                            if complexities:
                                metrics.cyclomatic_complexity = sum(complexities) / len(
                                    complexities
                                )
                                # Convert to 0-10 scale (lower complexity = higher score)
                                metrics.complexity_score = max(
                                    0, 10 - metrics.cyclomatic_complexity
                                )
                except json.JSONDecodeError:
                    pass

            # Maintainability index
            result = subprocess.run(
                ["radon", "mi", str(file_path), "-j"],
                capture_output=True,
                text=True,
                timeout=15,
            )

            if result.stdout:
                try:
                    mi_data = json.loads(result.stdout)
                    if str(file_path) in mi_data:
                        mi_value = mi_data[str(file_path)].get("mi")
                        if mi_value is not None:
                            metrics.maintainability_index = float(mi_value)
                except json.JSONDecodeError:
                    pass

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
            metrics.error_messages.append(f"Radon error: {str(e)}")

    def _simple_complexity_analysis(
        self, code_content: str, metrics: QualityMetrics
    ) -> None:
        """Simple complexity analysis when radon is not available."""
        # Count control flow statements
        control_statements = (
            code_content.count("if ")
            + code_content.count("elif ")
            + code_content.count("for ")
            + code_content.count("while ")
            + code_content.count("try:")
            + code_content.count("except")
        )

        function_count = code_content.count("def ")
        if function_count > 0:
            metrics.cyclomatic_complexity = (control_statements / function_count) + 1
        else:
            metrics.cyclomatic_complexity = 1.0

        # Simple complexity score (lower complexity = higher score)
        metrics.complexity_score = max(0, 10 - metrics.cyclomatic_complexity)
        metrics.maintainability_index = max(
            0, 100 - (metrics.cyclomatic_complexity * 10)
        )

    def _run_bandit(self, file_path: Path, metrics: QualityMetrics) -> None:
        """Run Bandit security analysis."""
        try:
            result = subprocess.run(
                ["bandit", "-f", "json", str(file_path)],
                capture_output=True,
                text=True,
                timeout=15,
            )

            if result.stdout:
                try:
                    bandit_data = json.loads(result.stdout)
                    metrics.tool_outputs["bandit"] = bandit_data

                    # Count security issues
                    results = bandit_data.get("results", [])
                    metrics.security_issues = len(results)

                    # Calculate security score (10 = no issues, decreases with issues)
                    if metrics.security_issues == 0:
                        metrics.security_score = 10.0
                    else:
                        # Penalty based on number and severity of issues
                        penalty = min(metrics.security_issues * 2, 10)
                        metrics.security_score = max(0, 10 - penalty)

                except json.JSONDecodeError:
                    metrics.security_score = 8.0  # Default for unparseable output
            else:
                metrics.security_score = 10.0  # No issues found

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
            metrics.error_messages.append(f"Bandit error: {str(e)}")
            metrics.security_score = 8.0

    def _simple_security_analysis(
        self, code_content: str, metrics: QualityMetrics
    ) -> None:
        """Simple security analysis when bandit is not available."""
        security_issues = 0

        # Check for common security issues
        if "eval(" in code_content:
            security_issues += 1
        if "exec(" in code_content:
            security_issues += 1
        if "shell=True" in code_content:
            security_issues += 1
        if "md5" in code_content.lower():
            security_issues += 1

        metrics.security_issues = security_issues
        metrics.security_score = max(0, 10 - (security_issues * 2))

    def _run_flake8(self, file_path: Path, metrics: QualityMetrics) -> None:
        """Run Flake8 style analysis."""
        try:
            result = subprocess.run(
                ["flake8", str(file_path)], capture_output=True, text=True, timeout=15
            )

            violation_count = (
                len(result.stdout.strip().splitlines()) if result.stdout.strip() else 0
            )

            metrics.style_violations = violation_count

            # Calculate style score (10 = no violations, decreases with violations)
            if violation_count == 0:
                metrics.style_score = 10.0
            else:
                # Penalty based on number of violations relative to code length
                penalty = min(
                    (violation_count / max(metrics.lines_of_code, 1)) * 10, 10
                )
                metrics.style_score = max(0, 10 - penalty)

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
            metrics.error_messages.append(f"Flake8 error: {str(e)}")
            metrics.style_score = 8.0

    def _simple_style_analysis(
        self, code_content: str, metrics: QualityMetrics
    ) -> None:
        """Simple style analysis when flake8 is not available."""
        style_issues = 0

        lines = code_content.splitlines()
        for line in lines:
            if len(line) > 88:  # Line length
                style_issues += 1
            if line.endswith(" "):  # Trailing whitespace
                style_issues += 1

        metrics.style_violations = style_issues
        metrics.style_score = max(0, 10 - (style_issues / max(len(lines), 1)) * 10)

    def _run_pydocstyle(self, file_path: Path, metrics: QualityMetrics) -> None:
        """Run Pydocstyle documentation analysis."""
        try:
            result = subprocess.run(
                ["pydocstyle", str(file_path)],
                capture_output=True,
                text=True,
                timeout=15,
            )

            # Count docstring violations
            doc_violations = (
                len(result.stdout.strip().splitlines()) if result.stdout.strip() else 0
            )

            # Simple docstring coverage estimation
            with open(file_path) as f:
                content = f.read()

            self._calculate_docstring_metrics(content, metrics, doc_violations)

        except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
            metrics.error_messages.append(f"Pydocstyle error: {str(e)}")
            metrics.documentation_score = 8.0

    def _simple_documentation_analysis(
        self, code_content: str, metrics: QualityMetrics
    ) -> None:
        """Simple documentation analysis when pydocstyle is not available."""
        self._calculate_docstring_metrics(code_content, metrics, 0)

    def _calculate_docstring_metrics(
        self, content: str, metrics: QualityMetrics, violations: int = 0
    ) -> None:
        """Calculate docstring coverage and documentation score."""
        # Count functions and classes
        function_count = len(re.findall(r"^\s*def\s+\w+", content, re.MULTILINE))
        class_count = len(re.findall(r"^\s*class\s+\w+", content, re.MULTILINE))
        total_definitions = function_count + class_count

        # Count docstrings (simple estimation)
        docstring_count = len(re.findall(r'""".*?"""', content, re.DOTALL))
        docstring_count += len(re.findall(r"'''.*?'''", content, re.DOTALL))

        if total_definitions > 0:
            coverage = (docstring_count / total_definitions) * 100
            metrics.docstring_coverage = min(coverage, 100)

            # Documentation score based on coverage and violations
            coverage_score = coverage / 10  # 0-10 scale
            violation_penalty = min(violations, 5)  # Max penalty of 5
            metrics.documentation_score = max(0, coverage_score - violation_penalty)
        else:
            metrics.docstring_coverage = 100.0  # No functions/classes to document
            metrics.documentation_score = 10.0

    def _calculate_overall_score(self, metrics: QualityMetrics) -> float:
        """Calculate weighted overall quality score."""
        weights = {
            "pylint": 0.3,
            "complexity": 0.2,
            "security": 0.2,
            "documentation": 0.15,
            "style": 0.15,
        }

        weighted_sum = (
            metrics.pylint_score * weights["pylint"]
            + metrics.complexity_score * weights["complexity"]
            + metrics.security_score * weights["security"]
            + metrics.documentation_score * weights["documentation"]
            + metrics.style_score * weights["style"]
        )

        return round(weighted_sum, 2)
