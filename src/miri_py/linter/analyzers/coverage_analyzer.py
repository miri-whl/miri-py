"""Test coverage analysis using coverage.py."""

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from .base import AnalysisResult, BaseAnalyzer


class CoverageAnalyzer(BaseAnalyzer):
    """Analyzer for test coverage using coverage.py.

    Replaces placeholder test coverage values with real measurements
    by running coverage.py on the package's test suite.
    """

    @property
    def tool_name(self) -> str:
        return "coverage"

    @property
    def required_commands(self) -> List[str]:
        return ["coverage", "python"]

    def get_installation_instructions(self) -> str:
        return "Install coverage: pip install coverage"

    def analyze(self, package_path: Path) -> AnalysisResult:
        """Analyze test coverage for the package.

        Args:
            package_path: Path to package directory or wheel file

        Returns:
            AnalysisResult with coverage metrics
        """
        if not self.is_available():
            return self.create_error_result(
                f"Coverage tool not available. {self.get_installation_instructions()}"
            )

        try:
            # Handle wheel files vs source directories
            if package_path.is_file() and package_path.suffix == ".whl":
                return self._analyze_wheel_coverage(package_path)
            else:
                return self._analyze_source_coverage(package_path)

        except Exception as e:
            return self.create_error_result(f"Coverage analysis failed: {e}")

    def _analyze_source_coverage(self, package_path: Path) -> AnalysisResult:
        """Analyze coverage for a source directory.

        Args:
            package_path: Path to source directory

        Returns:
            AnalysisResult with coverage metrics
        """
        # Look for common test directories and files
        test_paths = self._find_test_paths(package_path)

        if not test_paths:
            return self.create_success_result(
                {
                    "line_coverage": 0.0,
                    "branch_coverage": 0.0,
                    "total_lines": 0,
                    "covered_lines": 0,
                    "missing_lines": 0,
                    "has_tests": False,
                    "test_files_found": 0,
                }
            )

        # Run coverage analysis
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)

            try:
                # Run coverage with pytest or unittest
                coverage_result = self._run_coverage_analysis(
                    package_path, test_paths, temp_path
                )
                return coverage_result

            except Exception as e:
                self.logger.warning(f"Coverage analysis failed: {e}")
                return self.create_success_result(
                    {
                        "line_coverage": 0.0,
                        "branch_coverage": 0.0,
                        "total_lines": 0,
                        "covered_lines": 0,
                        "missing_lines": 0,
                        "has_tests": True,
                        "test_files_found": len(test_paths),
                        "analysis_error": str(e),
                    }
                )

    def _analyze_wheel_coverage(self, wheel_path: Path) -> AnalysisResult:
        """Analyze coverage for a wheel file.

        For wheel files, we can't run tests directly, so we provide
        metadata about test presence and estimate coverage potential.

        Args:
            wheel_path: Path to wheel file

        Returns:
            AnalysisResult with limited coverage metrics
        """
        # For wheels, we can only check if test files are included
        # Real coverage would require extracting and running tests

        return self.create_success_result(
            {
                "line_coverage": None,  # Cannot measure from wheel
                "branch_coverage": None,  # Cannot measure from wheel
                "total_lines": None,
                "covered_lines": None,
                "missing_lines": None,
                "has_tests": False,  # Wheels typically don't include tests
                "test_files_found": 0,
                "wheel_analysis": True,
                "note": "Coverage analysis requires source code with tests",
            }
        )

    def _find_test_paths(self, package_path: Path) -> List[Path]:
        """Find test files and directories.

        Args:
            package_path: Path to search for tests

        Returns:
            List of paths containing tests
        """
        test_paths = []

        # Common test directory patterns
        test_dirs = ["tests", "test", "testing"]
        test_file_patterns = ["test_*.py", "*_test.py", "test*.py"]

        # Look for test directories
        for test_dir in test_dirs:
            test_path = package_path / test_dir
            if test_path.exists() and test_path.is_dir():
                test_paths.append(test_path)

        # Look for test files in root directory
        for pattern in test_file_patterns:
            test_files = list(package_path.glob(pattern))
            test_paths.extend(test_files)

        # Look for test files in subdirectories
        for pattern in test_file_patterns:
            test_files = list(package_path.glob(f"**/{pattern}"))
            test_paths.extend(test_files)

        # Remove duplicates and return
        return list(set(test_paths))

    def _run_coverage_analysis(
        self, package_path: Path, test_paths: List[Path], temp_path: Path
    ) -> AnalysisResult:
        """Run actual coverage analysis.

        Args:
            package_path: Path to package source
            test_paths: Paths to test files/directories
            temp_path: Temporary directory for coverage files

        Returns:
            AnalysisResult with coverage metrics
        """
        coverage_file = temp_path / ".coverage"

        # Try to run coverage with pytest first, then unittest
        success = False
        raw_output = ""

        # Attempt pytest
        if self._has_pytest():
            try:
                # Run coverage with pytest
                cmd = [
                    "coverage",
                    "run",
                    "--data-file",
                    str(coverage_file),
                    "--source",
                    str(package_path),
                    "-m",
                    "pytest",
                ] + [str(p) for p in test_paths]

                result = self.run_command(cmd, cwd=package_path, timeout=120)
                raw_output += f"pytest output:\n{result.stdout}\n{result.stderr}\n"

                if result.returncode == 0:
                    success = True

            except Exception as e:
                raw_output += f"pytest failed: {e}\n"

        # Attempt unittest if pytest failed
        if not success:
            try:
                # Run coverage with unittest discover
                cmd = [
                    "coverage",
                    "run",
                    "--data-file",
                    str(coverage_file),
                    "--source",
                    str(package_path),
                    "-m",
                    "unittest",
                    "discover",
                ]

                result = self.run_command(cmd, cwd=package_path, timeout=120)
                raw_output += f"unittest output:\n{result.stdout}\n{result.stderr}\n"

                if result.returncode == 0:
                    success = True

            except Exception as e:
                raw_output += f"unittest failed: {e}\n"

        # Generate coverage report
        if success and coverage_file.exists():
            try:
                # Generate JSON report
                json_report_cmd = [
                    "coverage",
                    "json",
                    "--data-file",
                    str(coverage_file),
                    "-o",
                    str(temp_path / "coverage.json"),
                ]

                result = self.run_command(json_report_cmd, cwd=package_path)

                if result.returncode == 0:
                    # Parse JSON report
                    json_file = temp_path / "coverage.json"
                    if json_file.exists():
                        with open(json_file) as f:
                            coverage_data = json.load(f)

                        return self.create_success_result(
                            {
                                "line_coverage": coverage_data.get("totals", {}).get(
                                    "percent_covered", 0.0
                                ),
                                "branch_coverage": coverage_data.get("totals", {}).get(
                                    "percent_covered_display", 0.0
                                ),
                                "total_lines": coverage_data.get("totals", {}).get(
                                    "num_statements", 0
                                ),
                                "covered_lines": coverage_data.get("totals", {}).get(
                                    "covered_lines", 0
                                ),
                                "missing_lines": coverage_data.get("totals", {}).get(
                                    "missing_lines", 0
                                ),
                                "has_tests": True,
                                "test_files_found": len(test_paths),
                                "files_analyzed": len(coverage_data.get("files", {})),
                            },
                            raw_output,
                        )

            except Exception as e:
                raw_output += f"JSON report generation failed: {e}\n"

        # If we get here, coverage analysis failed but tests exist
        return self.create_success_result(
            {
                "line_coverage": 0.0,
                "branch_coverage": 0.0,
                "total_lines": 0,
                "covered_lines": 0,
                "missing_lines": 0,
                "has_tests": True,
                "test_files_found": len(test_paths),
                "analysis_failed": True,
            },
            raw_output,
        )

    def _has_pytest(self) -> bool:
        """Check if pytest is available."""
        try:
            result = self.run_command(["pytest", "--version"], timeout=10)
            return result.returncode == 0
        except:
            return False
