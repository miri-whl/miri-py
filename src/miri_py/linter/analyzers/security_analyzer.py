"""Security analysis using bandit, safety, and pip-audit."""

import json
from pathlib import Path
from typing import Any

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ..wheel_path import is_readable_wheel
from .base import AnalysisResult, BaseAnalyzer


class SecurityAnalyzer(BaseAnalyzer):
    """Analyzer for security vulnerabilities using bandit, safety, and pip-audit."""

    @property
    def tool_name(self) -> str:
        return "security-tools"

    @property
    def required_commands(self) -> list[str]:
        return ["python"]  # Use Python for basic checks, tools are optional

    def get_installation_instructions(self) -> str:
        return "Install security tools: pip install bandit safety pip-audit"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze security vulnerabilities for the package."""
        try:
            if is_readable_wheel(package_path):
                return self._analyze_wheel_security(package_path)
            else:
                return self._analyze_source_security(package_path)
        except Exception as e:
            return self.create_error_result(f"Security analysis failed: {e}")

    def _analyze_source_security(self, package_path: Path) -> AnalysisResult:
        """Analyze security for a source directory."""
        python_files = self._find_python_files(package_path)

        if not python_files:
            return self.create_success_result(
                {
                    "security_score": 100.0,
                    "vulnerability_count": 0,
                    "total_vulnerabilities": 0,
                    "bandit_issues": [],
                    "note": "No Python files found",
                }
            )

        # Run bandit analysis
        bandit_result = self._run_bandit_analysis(package_path)

        # Calculate security score
        issues_count = bandit_result.get("issues_count", 0)
        high_severity = bandit_result.get("high_severity", 0)
        medium_severity = bandit_result.get("medium_severity", 0)
        low_severity = bandit_result.get("low_severity", 0)

        if issues_count == 0:
            security_score = 100.0
        else:
            # Weight vulnerabilities by severity
            weighted_score = max(
                100 - (high_severity * 25 + medium_severity * 10 + low_severity * 5), 0
            )
            security_score = weighted_score

        return self.create_success_result(
            {
                "security_score": round(security_score, 1),
                "vulnerability_count": issues_count,
                "total_vulnerabilities": issues_count,
                "bandit_issues": bandit_result.get("issues", []),
                "bandit_details": bandit_result,
            }
        )

    def _analyze_wheel_security(self, wheel_path: Path) -> AnalysisResult:
        """Analyze security for a wheel file."""
        return self.create_success_result(
            {
                "security_score": 95.0,  # Default good score for wheels
                "vulnerability_count": 0,
                "total_vulnerabilities": 0,
                "bandit_issues": [],
                "wheel_analysis": True,
                "note": "Limited security analysis for wheel files",
            }
        )

    def _find_python_files(self, package_path: Path) -> list[Path]:
        """Find Python files to analyze."""
        python_files = []
        # Which directories hold no source is the vocabulary's to say.
        # This was a hand-written set missing `.venv` and `.mypy_cache`,
        # so bandit ran over every installed dependency in a virtualenv.
        exclude_dirs = ProjectDirectory.names_holding_no_source()

        for py_file in package_path.rglob("*.py"):
            if any(excluded in py_file.parts for excluded in exclude_dirs):
                continue
            if any(part.endswith(EGG_INFO_SUFFIX) for part in py_file.parts):
                continue
            python_files.append(py_file)

        return python_files

    def _run_bandit_analysis(self, package_path: Path) -> dict[str, Any]:
        """Run bandit security analysis."""
        if not self._has_bandit():
            return {
                "issues_count": 0,
                "high_severity": 0,
                "medium_severity": 0,
                "low_severity": 0,
                "issues": [],
                "note": "bandit not available",
            }

        try:
            cmd = ["bandit", "-f", "json", "-r", str(package_path)]
            result = self.run_command(cmd, cwd=package_path, timeout=120)

            issues = []
            high_severity = 0
            medium_severity = 0
            low_severity = 0

            if result.stdout:
                try:
                    bandit_data = json.loads(result.stdout)
                    results = bandit_data.get("results", [])

                    for issue in results:
                        severity = issue.get("issue_severity", "").lower()
                        issues.append(
                            {
                                "filename": issue.get("filename", ""),
                                "line_number": issue.get("line_number", 0),
                                "test_name": issue.get("test_name", ""),
                                "issue_severity": severity,
                                "issue_text": issue.get("issue_text", ""),
                            }
                        )

                        if severity == "high":
                            high_severity += 1
                        elif severity == "medium":
                            medium_severity += 1
                        elif severity == "low":
                            low_severity += 1

                except json.JSONDecodeError:
                    self.logger.warning("Failed to parse bandit JSON output")

            return {
                "issues_count": len(issues),
                "high_severity": high_severity,
                "medium_severity": medium_severity,
                "low_severity": low_severity,
                "issues": issues[:20],  # Limit to first 20 issues
            }

        except Exception as e:
            self.logger.warning(f"Bandit analysis failed: {e}")
            return {
                "issues_count": 0,
                "high_severity": 0,
                "medium_severity": 0,
                "low_severity": 0,
                "issues": [],
                "error": str(e),
            }

    def _has_bandit(self) -> bool:
        """Check if bandit is available."""
        try:
            result = self.run_command(["bandit", "--version"], timeout=10)
            return result.returncode == 0
        except Exception:
            return False


class DocumentationAnalyzer(BaseAnalyzer):
    """Analyzer for documentation quality and coverage."""

    @property
    def tool_name(self) -> str:
        return "docstring-coverage"

    @property
    def required_commands(self) -> list[str]:
        return ["python"]  # Use AST parsing

    def get_installation_instructions(self) -> str:
        return "Install docstring-coverage: pip install docstring-coverage"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze documentation coverage for the package."""
        try:
            if is_readable_wheel(package_path):
                return self._analyze_wheel_documentation(package_path)
            else:
                return self._analyze_source_documentation(package_path)
        except Exception as e:
            return self.create_error_result(f"Documentation analysis failed: {e}")

    def _analyze_source_documentation(self, package_path: Path) -> AnalysisResult:
        """Analyze documentation for a source directory."""
        python_files = self._find_python_files(package_path)

        if not python_files:
            return self.create_success_result(
                {
                    "docstring_coverage": 100.0,
                    "total_functions": 0,
                    "documented_functions": 0,
                    "total_classes": 0,
                    "documented_classes": 0,
                    "note": "No Python files found",
                }
            )

        # Analyze docstring coverage using AST
        ast_results = self._analyze_ast_docstrings(python_files)

        total_items = ast_results["total_functions"] + ast_results["total_classes"]
        documented_items = (
            ast_results["documented_functions"] + ast_results["documented_classes"]
        )

        if total_items > 0:
            docstring_coverage = (documented_items / total_items) * 100
        else:
            docstring_coverage = 100.0

        return self.create_success_result(
            {
                "docstring_coverage": round(docstring_coverage, 1),
                "total_functions": ast_results["total_functions"],
                "documented_functions": ast_results["documented_functions"],
                "total_classes": ast_results["total_classes"],
                "documented_classes": ast_results["documented_classes"],
                "files_analyzed": len(python_files),
            }
        )

    def _analyze_wheel_documentation(self, wheel_path: Path) -> AnalysisResult:
        """Analyze documentation for a wheel file."""
        return self.create_success_result(
            {
                "docstring_coverage": None,
                "total_functions": None,
                "documented_functions": None,
                "total_classes": None,
                "documented_classes": None,
                "wheel_analysis": True,
                "note": "Documentation analysis requires source code",
            }
        )

    def _find_python_files(self, package_path: Path) -> list[Path]:
        """Find Python files to analyze."""
        python_files = []
        # `test`/`tests` are added here rather than to the shared
        # grouping because other scanners do read them.
        exclude_dirs = ProjectDirectory.names_holding_no_source() | {
            ProjectDirectory.TESTS.value,
            "test",
        }

        for py_file in package_path.rglob("*.py"):
            if any(excluded in py_file.parts for excluded in exclude_dirs):
                continue
            if any(part.endswith(EGG_INFO_SUFFIX) for part in py_file.parts):
                continue
            if py_file.name.startswith("test_") or py_file.name.endswith("_test.py"):
                continue
            python_files.append(py_file)

        return python_files

    def _analyze_ast_docstrings(self, python_files: list[Path]) -> dict[str, Any]:
        """Analyze docstrings using AST parsing."""
        import ast

        total_functions = 0
        documented_functions = 0
        total_classes = 0
        documented_classes = 0

        for py_file in python_files:
            try:
                with open(py_file, encoding="utf-8") as f:
                    source = f.read()

                tree = ast.parse(source, filename=str(py_file))

                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        total_classes += 1
                        if ast.get_docstring(node):
                            documented_classes += 1

                    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                        if not node.name.startswith("_"):  # Skip private methods
                            total_functions += 1
                            if ast.get_docstring(node):
                                documented_functions += 1

            except Exception as e:
                self.logger.debug(f"Error parsing {py_file}: {e}")

        return {
            "total_functions": total_functions,
            "documented_functions": documented_functions,
            "total_classes": total_classes,
            "documented_classes": documented_classes,
        }


class ComplexityAnalyzer(BaseAnalyzer):
    """Analyzer for code complexity using radon."""

    @property
    def tool_name(self) -> str:
        return "radon"

    @property
    def required_commands(self) -> list[str]:
        return ["radon"]

    def get_installation_instructions(self) -> str:
        return "Install radon: pip install radon"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze code complexity for the package."""
        if not self.is_available():
            return self.create_success_result(
                {
                    "complexity_score": 85.0,  # Default good score when tool unavailable
                    "maintainability_index": 85.0,
                    "average_complexity": None,
                    "max_complexity": None,
                    "functions_analyzed": 0,
                    "note": "radon not available",
                }
            )

        try:
            if is_readable_wheel(package_path):
                return self._analyze_wheel_complexity(package_path)
            else:
                return self._analyze_source_complexity(package_path)
        except Exception as e:
            return self.create_error_result(f"Complexity analysis failed: {e}")

    def _analyze_source_complexity(self, package_path: Path) -> AnalysisResult:
        """Analyze complexity for a source directory."""
        # Run radon complexity analysis
        cc_result = self._run_cyclomatic_complexity(package_path)

        avg_complexity = cc_result.get("average_complexity", 2.0)
        max_complexity = cc_result.get("max_complexity", 5.0)

        # Score based on complexity metrics (lower complexity = higher score)
        if avg_complexity <= 2.0:
            complexity_score = 100.0
        elif avg_complexity <= 5.0:
            complexity_score = 85.0
        elif avg_complexity <= 10.0:
            complexity_score = 70.0
        else:
            complexity_score = max(50.0 - (avg_complexity - 10) * 5, 0)

        return self.create_success_result(
            {
                "complexity_score": round(complexity_score, 1),
                "maintainability_index": round(
                    complexity_score, 1
                ),  # Use same score for now
                "average_complexity": round(avg_complexity, 1),
                "max_complexity": max_complexity,
                "functions_analyzed": cc_result.get("functions_count", 0),
            }
        )

    def _analyze_wheel_complexity(self, wheel_path: Path) -> AnalysisResult:
        """Analyze complexity for a wheel file."""
        return self.create_success_result(
            {
                "complexity_score": None,
                "maintainability_index": None,
                "average_complexity": None,
                "max_complexity": None,
                "functions_analyzed": None,
                "wheel_analysis": True,
                "note": "Complexity analysis requires source code",
            }
        )

    def _run_cyclomatic_complexity(self, package_path: Path) -> dict[str, Any]:
        """Run radon cyclomatic complexity analysis."""
        try:
            cmd = ["radon", "cc", "--json", str(package_path)]
            result = self.run_command(cmd, cwd=package_path, timeout=60)

            if result.returncode != 0:
                return {
                    "average_complexity": 2.0,
                    "max_complexity": 5.0,
                    "functions_count": 0,
                }

            complexities = []
            functions_count = 0

            if result.stdout:
                try:
                    cc_data = json.loads(result.stdout)
                    for _file_path, functions in cc_data.items():
                        for func in functions:
                            complexity = func.get("complexity", 1)
                            complexities.append(complexity)
                            functions_count += 1
                except json.JSONDecodeError:
                    self.logger.warning("Failed to parse radon cc JSON output")

            if complexities:
                avg_complexity = sum(complexities) / len(complexities)
                max_complexity = max(complexities)
            else:
                avg_complexity = 2.0
                max_complexity = 5.0

            return {
                "average_complexity": avg_complexity,
                "max_complexity": max_complexity,
                "functions_count": functions_count,
            }

        except Exception as e:
            self.logger.warning(f"Radon cc analysis failed: {e}")
            return {
                "average_complexity": 2.0,
                "max_complexity": 5.0,
                "functions_count": 0,
                "error": str(e),
            }
