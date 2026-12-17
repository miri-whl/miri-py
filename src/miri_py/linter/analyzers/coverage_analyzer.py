"""Test coverage analysis using coverage.py."""

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ...core.wheel_path import is_readable_wheel
from .base import (
    TOOL_TIMEOUT_SECONDS,
    VERSION_CHECK_TIMEOUT_SECONDS,
    AnalysisResult,
    BaseAnalyzer,
)
from .findings import CoverageMetrics, CoverageReport
from .findings.documents import CoverageDocument

# The coverage.py invocation, spelled out as bare strings three times —
# once for the pytest attempt, once for the unittest attempt, once for
# the report.
COVERAGE_COMMAND: Final[str] = "coverage"
RUN_SUBCOMMAND: Final[str] = "run"
JSON_SUBCOMMAND: Final[str] = "json"
DATA_FILE_FLAG: Final[str] = "--data-file"
SOURCE_FLAG: Final[str] = "--source"
MODULE_FLAG: Final[str] = "-m"
OUTPUT_FLAG: Final[str] = "-o"

COVERAGE_DATA_FILE: Final[str] = ".coverage"
COVERAGE_JSON_FILE: Final[str] = "coverage.json"


@dataclass(frozen=True)
class CoverageRunner:
    """One way of running a package's tests under coverage.

    Attributes:
        name: What the log calls this attempt.
        module_args: What follows `-m`.
        takes_paths: Whether the discovered test paths are appended.
            `unittest discover` finds its own; pytest is given them.
        probe: The command to check for first, or "" when the runner
            ships with Python and needs no check.
    """

    name: str
    module_args: tuple[str, ...]
    takes_paths: bool
    probe: str = ""


# Tried in order; the first that exits cleanly wins.
COVERAGE_RUNNERS: Final[tuple[CoverageRunner, ...]] = (
    CoverageRunner("pytest", ("pytest",), takes_paths=True, probe="pytest"),
    CoverageRunner("unittest", ("unittest", "discover"), takes_paths=False),
)


class CoverageAnalyzer(BaseAnalyzer[CoverageDocument]):
    """Analyzer for test coverage using coverage.py.

    Replaces placeholder test coverage values with real measurements
    by running coverage.py on the package's test suite.
    """

    @property
    def tool_name(self) -> str:
        return "coverage"

    @property
    def required_commands(self) -> list[str]:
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
            if is_readable_wheel(package_path):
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
            return self.create_success_result(CoverageMetrics.no_tests())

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
                    CoverageMetrics.run_failed(len(test_paths), str(e))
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

        return self.create_success_result(CoverageMetrics.not_measurable())

    def _find_test_paths(self, package_path: Path) -> list[Path]:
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
        self, package_path: Path, test_paths: list[Path], temp_path: Path
    ) -> AnalysisResult:
        """Run actual coverage analysis.

        Args:
            package_path: Path to package source.
            test_paths: Paths to test files/directories.
            temp_path: Temporary directory for coverage files.

        Returns:
            AnalysisResult with coverage metrics. A run that produces no
            readable report reports that, rather than a zero that would
            read as a package with no coverage.
        """
        data_file = temp_path / COVERAGE_DATA_FILE
        log: list[str] = []

        if not self._run_tests_under_coverage(package_path, test_paths, data_file, log):
            return self._no_report(test_paths, log)

        if not data_file.exists():
            return self._no_report(test_paths, log)

        report = self._read_json_report(package_path, data_file, temp_path, log)
        if report is None:
            return self._no_report(test_paths, log)

        return self.create_success_result(
            CoverageMetrics.measured(
                report.totals,
                test_files=len(test_paths),
                files_analyzed=report.file_count(),
            ).as_metrics(),
            "".join(log),
        )

    def _run_tests_under_coverage(
        self,
        package_path: Path,
        test_paths: list[Path],
        data_file: Path,
        log: list[str],
    ) -> bool:
        """Run the package's tests under coverage, by whatever runner works.

        The pytest and unittest attempts were the same block twice over:
        the same command shape, the same run, the same appended output,
        the same `success = True`, the same swallowing `except`. What
        differs is data on `CoverageRunner`.

        Args:
            package_path: Path to package source.
            test_paths: Paths to test files/directories.
            data_file: Where coverage writes its data.
            log: Collects each attempt's output.

        Returns:
            True as soon as one runner exits cleanly.
        """
        for runner in COVERAGE_RUNNERS:
            if runner.probe and not self._has_command(runner.probe):
                continue

            command = [
                COVERAGE_COMMAND,
                RUN_SUBCOMMAND,
                DATA_FILE_FLAG,
                str(data_file),
                SOURCE_FLAG,
                str(package_path),
                MODULE_FLAG,
                *runner.module_args,
            ]
            if runner.takes_paths:
                command.extend(str(path) for path in test_paths)

            try:
                result = self.run_command(
                    command, cwd=package_path, timeout=TOOL_TIMEOUT_SECONDS
                )
            except Exception as error:
                log.append(f"{runner.name} failed: {error}\n")
                continue

            log.append(f"{runner.name} output:\n{result.stdout}\n{result.stderr}\n")
            if result.returncode == 0:
                return True

        return False

    def _read_json_report(
        self,
        package_path: Path,
        data_file: Path,
        temp_path: Path,
        log: list[str],
    ) -> CoverageReport | None:
        """Turn coverage's data file into a report.

        Args:
            package_path: Where to run from.
            data_file: The data coverage wrote.
            temp_path: Where to write the JSON report.
            log: Collects the failure, when there is one.

        Returns:
            The report, or None when one could not be produced or read.
        """
        json_file = temp_path / COVERAGE_JSON_FILE
        command = [
            COVERAGE_COMMAND,
            JSON_SUBCOMMAND,
            DATA_FILE_FLAG,
            str(data_file),
            OUTPUT_FLAG,
            str(json_file),
        ]

        try:
            result = self.run_command(command, cwd=package_path)
            if result.returncode != 0:
                return None
            if not json_file.exists():
                return None
            return CoverageReport.model_validate_json(
                json_file.read_text(encoding="utf-8")
            )
        except Exception as error:
            log.append(f"JSON report generation failed: {error}\n")
            return None

    def _no_report(self, test_paths: list[Path], log: list[str]) -> AnalysisResult:
        """The result when tests exist but coverage produced nothing.

        Args:
            test_paths: Paths to test files/directories.
            log: What the attempts said.

        Returns:
            The result.
        """
        return self.create_success_result(
            CoverageMetrics.produced_no_report(len(test_paths)),
            "".join(log),
        )

    def _has_command(self, command: str) -> bool:
        """Whether a command answers `--version`.

        Args:
            command: The command to probe.

        Returns:
            True when it is installed and runnable.
        """
        try:
            result = self.run_command(
                [command, "--version"], timeout=VERSION_CHECK_TIMEOUT_SECONDS
            )
            return result.returncode == 0
        except Exception:
            return False
