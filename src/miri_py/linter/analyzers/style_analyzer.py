"""Code style analysis using flake8, black, and isort."""

import json
from pathlib import Path
from typing import Any

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ..constants.metrics import AnalyzerMetric
from ..wheel_path import is_readable_wheel
from .base import AnalysisResult, BaseAnalyzer


class StyleAnalyzer(BaseAnalyzer):
    """Analyzer for code style using flake8, black, and isort.

    Replaces placeholder PEP 8 compliance values with real measurements
    by running style checking tools on the package source code.
    """

    @property
    def tool_name(self) -> str:
        return "style-tools"

    @property
    def required_commands(self) -> list[str]:
        return ["flake8"]  # Minimum requirement

    def get_installation_instructions(self) -> str:
        return "Install style tools: pip install flake8 black isort"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze code style for the package.

        Args:
            package_path: Path to package directory or wheel file

        Returns:
            AnalysisResult with style metrics
        """
        if not self.is_available():
            return self.create_error_result(
                f"Style tools not available. {self.get_installation_instructions()}"
            )

        try:
            # Handle wheel files vs source directories
            if is_readable_wheel(package_path):
                return self._analyze_wheel_style(package_path)
            else:
                return self._analyze_source_style(package_path)

        except Exception as e:
            return self.create_error_result(f"Style analysis failed: {e}")

    def _analyze_source_style(self, package_path: Path) -> AnalysisResult:
        """Analyze style for a source directory.

        Args:
            package_path: Path to source directory

        Returns:
            AnalysisResult with style metrics
        """
        # Find Python files to analyze
        python_files = self._find_python_files(package_path)

        if not python_files:
            return self.create_success_result(
                {
                    "pep8_compliance": 100.0,
                    "total_files": 0,
                    "files_with_issues": 0,
                    "total_issues": 0,
                    "flake8_score": 100.0,
                    "black_compliance": 100.0,
                    "isort_compliance": 100.0,
                    "note": "No Python files found",
                }
            )

        # Run style analysis tools
        flake8_result = self._run_flake8_analysis(package_path, python_files)
        black_result = self._run_black_analysis(package_path, python_files)
        isort_result = self._run_isort_analysis(package_path, python_files)

        # Combine results
        total_issues = flake8_result.get("total_issues", 0)
        total_files = len(python_files)
        files_with_issues = flake8_result.get("files_with_issues", 0)

        # Calculate overall PEP 8 compliance score
        if total_files > 0:
            # Base score on files without issues
            file_compliance = ((total_files - files_with_issues) / total_files) * 100

            # Adjust based on issue density
            if total_issues > 0:
                issue_penalty = min(
                    total_issues / total_files * 10, 50
                )  # Max 50% penalty
                pep8_compliance = max(file_compliance - issue_penalty, 0)
            else:
                pep8_compliance = file_compliance
        else:
            pep8_compliance = 100.0

        return self.create_success_result(
            {
                AnalyzerMetric.PEP8_COMPLIANCE: round(pep8_compliance, 1),
                AnalyzerMetric.TOTAL_FILES: total_files,
                AnalyzerMetric.FILES_WITH_ISSUES: files_with_issues,
                AnalyzerMetric.TOTAL_ISSUES: total_issues,
                # No defaults here. Each runner always sets its key, so
                # a default could only fire if the shape changed — and
                # `100.0` would then report an unmeasured tool as
                # perfect. `black`/`isort` already return the key set to
                # None when the tool is absent, so the old default was
                # dead as well as wrong: `.get` returns None for a
                # present-but-None key, never the fallback.
                AnalyzerMetric.FLAKE8_SCORE: flake8_result["score"],
                AnalyzerMetric.BLACK_COMPLIANCE: black_result["compliance"],
                AnalyzerMetric.ISORT_COMPLIANCE: isort_result["compliance"],
                AnalyzerMetric.FLAKE8_DETAILS: flake8_result,
                AnalyzerMetric.BLACK_DETAILS: black_result,
                AnalyzerMetric.ISORT_DETAILS: isort_result,
            }
        )

    def _analyze_wheel_style(self, wheel_path: Path) -> AnalysisResult:
        """Analyze style for a wheel file.

        For wheel files, we can't analyze source code style directly.

        Args:
            wheel_path: Path to wheel file

        Returns:
            AnalysisResult with limited style metrics
        """
        return self.create_success_result(
            {
                "pep8_compliance": None,  # Cannot measure from wheel
                "total_files": None,
                "files_with_issues": None,
                "total_issues": None,
                "flake8_score": None,
                "black_compliance": None,
                "isort_compliance": None,
                "wheel_analysis": True,
                "note": "Style analysis requires source code",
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

        # The shared vocabulary, which this set was missing `.venv` and
        # `.mypy_cache` from. `*.egg-info` was listed as if it were a
        # directory name, but it is a suffix — `demo.egg-info` never
        # equals the literal `*.egg-info`, so that entry excluded
        # nothing. Matched as a suffix here.
        exclude_dirs = ProjectDirectory.names_holding_no_source()

        for py_file in package_path.rglob("*.py"):
            if any(excluded in py_file.parts for excluded in exclude_dirs):
                continue
            if any(part.endswith(EGG_INFO_SUFFIX) for part in py_file.parts):
                continue
            python_files.append(py_file)

        return python_files

    def _run_flake8_analysis(
        self, package_path: Path, python_files: list[Path]
    ) -> dict[str, Any]:
        """Run flake8 analysis.

        Args:
            package_path: Base package path
            python_files: List of Python files to analyze

        Returns:
            Dictionary with flake8 results
        """
        try:
            # Run flake8 with JSON output if available
            cmd = ["flake8", "--format=json"] + [str(f) for f in python_files]

            result = self.run_command(cmd, cwd=package_path, timeout=60)

            if result.returncode == 0:
                # No issues found
                return {
                    "score": 100.0,
                    "total_issues": 0,
                    "files_with_issues": 0,
                    "issues": [],
                }
            else:
                # Parse flake8 output
                issues = []
                files_with_issues = set()

                # Try to parse JSON output
                try:
                    if result.stdout.strip():
                        issues_data = json.loads(result.stdout)
                        for issue in issues_data:
                            issues.append(issue)
                            files_with_issues.add(issue.get("filename", ""))
                except json.JSONDecodeError:
                    # Fall back to parsing text output
                    for line in result.stdout.split("\n"):
                        if line.strip() and ":" in line:
                            parts = line.split(":", 3)
                            if len(parts) >= 4:
                                filename = parts[0]
                                files_with_issues.add(filename)
                                issues.append(
                                    {
                                        "filename": filename,
                                        "line": parts[1],
                                        "column": parts[2],
                                        "message": parts[3].strip(),
                                    }
                                )

                total_issues = len(issues)
                files_with_issues_count = len(files_with_issues)

                # Calculate score based on issue density
                if len(python_files) > 0:
                    issue_ratio = total_issues / len(python_files)
                    score = max(
                        100 - (issue_ratio * 10), 0
                    )  # 10 points per issue per file
                else:
                    score = 100.0

                return {
                    "score": round(score, 1),
                    "total_issues": total_issues,
                    "files_with_issues": files_with_issues_count,
                    "issues": issues[:50],  # Limit to first 50 issues
                }

        except Exception as e:
            self.logger.warning(f"Flake8 analysis failed: {e}")
            # None, not 0.0. A tool that did not run has not measured
            # anything, and a fabricated zero is indistinguishable from a
            # package that genuinely failed every check — the exact
            # "cannot tell working from unused" confusion this project
            # exists to remove. `black` and `isort` already answered None
            # for the same condition; three tools reported it three ways.
            return {
                "score": None,
                "total_issues": 0,
                "files_with_issues": 0,
                "issues": [],
                "error": str(e),
            }

    def _run_black_analysis(
        self, package_path: Path, python_files: list[Path]
    ) -> dict[str, Any]:
        """Run black formatting check.

        Args:
            package_path: Base package path
            python_files: List of Python files to analyze

        Returns:
            Dictionary with black results
        """
        try:
            # Check if black is available
            if not self._has_black():
                return {"compliance": None, "note": "black not available"}

            # Run black --check
            cmd = ["black", "--check", "--diff"] + [str(f) for f in python_files]

            result = self.run_command(cmd, cwd=package_path, timeout=60)

            if result.returncode == 0:
                # All files are properly formatted
                return {
                    "compliance": 100.0,
                    "files_needing_format": 0,
                    "total_files": len(python_files),
                }
            else:
                # Count files that need formatting
                files_needing_format = result.stdout.count("would reformat")
                compliance = (
                    (len(python_files) - files_needing_format) / len(python_files)
                ) * 100

                return {
                    "compliance": round(compliance, 1),
                    "files_needing_format": files_needing_format,
                    "total_files": len(python_files),
                    "diff_output": result.stdout[:1000],  # First 1000 chars of diff
                }

        except Exception as e:
            self.logger.warning(f"Black analysis failed: {e}")
            return {"compliance": None, "error": str(e)}

    def _run_isort_analysis(
        self, package_path: Path, python_files: list[Path]
    ) -> dict[str, Any]:
        """Run isort import sorting check.

        Args:
            package_path: Base package path
            python_files: List of Python files to analyze

        Returns:
            Dictionary with isort results
        """
        try:
            # Check if isort is available
            if not self._has_isort():
                return {"compliance": None, "note": "isort not available"}

            # Run isort --check-only
            cmd = ["isort", "--check-only", "--diff"] + [str(f) for f in python_files]

            result = self.run_command(cmd, cwd=package_path, timeout=60)

            if result.returncode == 0:
                # All imports are properly sorted
                return {
                    "compliance": 100.0,
                    "files_needing_sort": 0,
                    "total_files": len(python_files),
                }
            else:
                # Count files that need sorting
                files_needing_sort = result.stderr.count("ERROR:")
                compliance = (
                    (len(python_files) - files_needing_sort) / len(python_files)
                ) * 100

                return {
                    "compliance": round(compliance, 1),
                    "files_needing_sort": files_needing_sort,
                    "total_files": len(python_files),
                    "diff_output": result.stderr[:1000],  # First 1000 chars of diff
                }

        except Exception as e:
            self.logger.warning(f"Isort analysis failed: {e}")
            return {"compliance": None, "error": str(e)}

    def _has_black(self) -> bool:
        """Check if black is available."""
        try:
            result = self.run_command(["black", "--version"], timeout=10)
            return result.returncode == 0
        except Exception:
            return False

    def _has_isort(self) -> bool:
        """Check if isort is available."""
        try:
            result = self.run_command(["isort", "--version"], timeout=10)
            return result.returncode == 0
        except Exception:
            return False
