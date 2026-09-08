"""Type annotation analysis using mypy and AST parsing."""

import ast
import json
from pathlib import Path
from typing import Any

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ..wheel_path import is_readable_wheel
from .base import AnalysisResult, BaseAnalyzer


class TypeAnalyzer(BaseAnalyzer):
    """Analyzer for type annotations using mypy and AST analysis.

    Replaces placeholder type annotation coverage values with real measurements
    by analyzing Python source code for type hints and running mypy.
    """

    @property
    def tool_name(self) -> str:
        return "mypy"

    @property
    def required_commands(self) -> list[str]:
        return ["mypy"]

    def get_installation_instructions(self) -> str:
        return "Install mypy: pip install mypy"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze type annotations for the package.

        Args:
            package_path: Path to package directory or wheel file

        Returns:
            AnalysisResult with type annotation metrics
        """
        try:
            # Handle wheel files vs source directories
            if is_readable_wheel(package_path):
                return self._analyze_wheel_types(package_path)
            else:
                return self._analyze_source_types(package_path)

        except Exception as e:
            return self.create_error_result(f"Type analysis failed: {e}")

    def _analyze_source_types(self, package_path: Path) -> AnalysisResult:
        """Analyze type annotations for a source directory.

        Args:
            package_path: Path to source directory

        Returns:
            AnalysisResult with type annotation metrics
        """
        # Find Python files to analyze
        python_files = self._find_python_files(package_path)

        if not python_files:
            return self.create_success_result(
                {
                    "annotation_coverage": 100.0,
                    "total_functions": 0,
                    "annotated_functions": 0,
                    "total_parameters": 0,
                    "annotated_parameters": 0,
                    "mypy_score": 100.0,
                    "note": "No Python files found",
                }
            )

        # Analyze type annotations using AST
        ast_results = self._analyze_ast_annotations(python_files)

        # Run mypy analysis if available
        mypy_results = self._run_mypy_analysis(package_path, python_files)

        # Combine results
        total_functions = ast_results["total_functions"]
        annotated_functions = ast_results["annotated_functions"]
        total_parameters = ast_results["total_parameters"]
        annotated_parameters = ast_results["annotated_parameters"]

        # Calculate annotation coverage
        if total_functions > 0:
            function_coverage = (annotated_functions / total_functions) * 100
        else:
            function_coverage = 100.0

        if total_parameters > 0:
            parameter_coverage = (annotated_parameters / total_parameters) * 100
        else:
            parameter_coverage = 100.0

        # Overall annotation coverage (weighted average)
        annotation_coverage = function_coverage * 0.6 + parameter_coverage * 0.4

        return self.create_success_result(
            {
                "annotation_coverage": round(annotation_coverage, 1),
                "function_coverage": round(function_coverage, 1),
                "parameter_coverage": round(parameter_coverage, 1),
                "total_functions": total_functions,
                "annotated_functions": annotated_functions,
                "total_parameters": total_parameters,
                "annotated_parameters": annotated_parameters,
                "mypy_score": mypy_results.get("score", 0.0),
                "mypy_errors": mypy_results.get("errors", 0),
                "files_analyzed": len(python_files),
                "ast_details": ast_results,
                "mypy_details": mypy_results,
            }
        )

    def _analyze_wheel_types(self, wheel_path: Path) -> AnalysisResult:
        """Analyze type annotations for a wheel file.

        For wheel files, we can't analyze source code directly.

        Args:
            wheel_path: Path to wheel file

        Returns:
            AnalysisResult with limited type metrics
        """
        return self.create_success_result(
            {
                "annotation_coverage": None,  # Cannot measure from wheel
                "function_coverage": None,
                "parameter_coverage": None,
                "total_functions": None,
                "annotated_functions": None,
                "total_parameters": None,
                "annotated_parameters": None,
                "mypy_score": None,
                "wheel_analysis": True,
                "note": "Type analysis requires source code",
            }
        )

    def _find_python_files(self, package_path: Path) -> list[Path]:
        """Find Python files to analyze.

        Args:
            package_path: Path to search for Python files

        Returns:
            List of Python file paths
        """
        python_files = []

        # Which directories hold no source is the vocabulary's to say —
        # this was a set literal, the third place these names were
        # spelled out. `tests`/`test` are added here rather than to the
        # shared grouping because other scanners DO read them; the
        # egg-info suffix stays separate because it is a glob, not a name.
        exclude_dirs = ProjectDirectory.names_holding_no_source() | {
            ProjectDirectory.TESTS.value,
            "test",
        }

        for py_file in package_path.rglob("*.py"):
            # Skip files in excluded directories
            if any(excluded in py_file.parts for excluded in exclude_dirs) or any(
                part.endswith(EGG_INFO_SUFFIX) for part in py_file.parts
            ):
                continue
            # Skip test files
            if py_file.name.startswith("test_") or py_file.name.endswith("_test.py"):
                continue
            python_files.append(py_file)

        return python_files

    def _analyze_ast_annotations(self, python_files: list[Path]) -> dict[str, Any]:
        """Analyze type annotations using AST parsing.

        Args:
            python_files: List of Python files to analyze

        Returns:
            Dictionary with AST analysis results
        """
        total_functions = 0
        annotated_functions = 0
        total_parameters = 0
        annotated_parameters = 0
        files_with_errors = 0

        for py_file in python_files:
            try:
                with open(py_file, encoding="utf-8") as f:
                    source = f.read()

                tree = ast.parse(source, filename=str(py_file))

                # Analyze functions and methods
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                        total_functions += 1

                        # Check if function has return annotation
                        has_return_annotation = node.returns is not None

                        # Check parameter annotations
                        param_annotations = 0
                        total_params = len(node.args.args)

                        # Skip 'self' and 'cls' parameters
                        if total_params > 0 and node.args.args[0].arg in (
                            "self",
                            "cls",
                        ):
                            total_params -= 1
                            start_idx = 1
                        else:
                            start_idx = 0

                        for arg in node.args.args[start_idx:]:
                            total_parameters += 1
                            if arg.annotation is not None:
                                param_annotations += 1
                                annotated_parameters += 1

                        # Consider function annotated if it has return annotation
                        # and most parameters are annotated
                        if has_return_annotation and (
                            total_params == 0 or param_annotations / total_params >= 0.5
                        ):
                            annotated_functions += 1

            except Exception as e:
                files_with_errors += 1
                self.logger.debug(f"Error parsing {py_file}: {e}")

        return {
            "total_functions": total_functions,
            "annotated_functions": annotated_functions,
            "total_parameters": total_parameters,
            "annotated_parameters": annotated_parameters,
            "files_with_errors": files_with_errors,
            "files_analyzed": len(python_files) - files_with_errors,
        }

    def _run_mypy_analysis(
        self, package_path: Path, python_files: list[Path]
    ) -> dict[str, Any]:
        """Run mypy type checking analysis.

        Args:
            package_path: Base package path
            python_files: List of Python files to analyze

        Returns:
            Dictionary with mypy results
        """
        if not self.is_available():
            return {
                "score": 0.0,
                "errors": 0,
                "warnings": 0,
                "notes": 0,
                "note": "mypy not available",
            }

        try:
            # Run mypy with JSON output
            cmd = [
                "mypy",
                "--show-error-codes",
                "--no-error-summary",
                "--output-format",
                "json",
            ] + [str(f) for f in python_files]

            result = self.run_command(cmd, cwd=package_path, timeout=120)

            # Parse mypy output
            errors = 0
            warnings = 0
            notes = 0
            issues = []

            if result.stdout:
                for line in result.stdout.strip().split("\n"):
                    if line.strip():
                        try:
                            issue = json.loads(line)
                            issues.append(issue)

                            severity = issue.get("severity", "error").lower()
                            if severity == "error":
                                errors += 1
                            elif severity == "warning":
                                warnings += 1
                            elif severity == "note":
                                notes += 1

                        except json.JSONDecodeError:
                            # Fall back to text parsing
                            if "error:" in line.lower():
                                errors += 1
                            elif "warning:" in line.lower():
                                warnings += 1
                            elif "note:" in line.lower():
                                notes += 1

            # Calculate mypy score based on issues
            total_issues = errors + warnings
            if len(python_files) > 0:
                issue_ratio = total_issues / len(python_files)
                score = max(
                    100 - (issue_ratio * 15), 0
                )  # 15 points penalty per issue per file
            else:
                score = 100.0

            return {
                "score": round(score, 1),
                "errors": errors,
                "warnings": warnings,
                "notes": notes,
                "total_issues": total_issues,
                "issues": issues[:20],  # Limit to first 20 issues
                "files_checked": len(python_files),
            }

        except Exception as e:
            self.logger.warning(f"Mypy analysis failed: {e}")
            return {
                "score": 0.0,
                "errors": 0,
                "warnings": 0,
                "notes": 0,
                "error": str(e),
            }
