"""Security analysis using bandit, safety, and pip-audit."""

import ast
import json
import logging
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ..wheel_path import is_readable_wheel
from .base import (
    MAX_REPORTED_ISSUES,
    QUICK_TOOL_TIMEOUT_SECONDS,
    TOOL_TIMEOUT_SECONDS,
    AnalysisResult,
    BaseAnalyzer,
)
from .findings import (
    NOTE_BANDIT_UNAVAILABLE,
    BanditFindings,
    BanditIssue,
    BanditReport,
    ComplexityMeasurement,
    DocstringCoverage,
    RadonFunction,
)

# The tallies `_docstring_counts` keeps, named rather than spelled at
# each of the eight sites that incremented or read them.
TOTAL_FUNCTIONS: Final[str] = "total_functions"
DOCUMENTED_FUNCTIONS: Final[str] = "documented_functions"
TOTAL_CLASSES: Final[str] = "total_classes"
DOCUMENTED_CLASSES: Final[str] = "documented_classes"

# A leading underscore marks a definition as private.
PRIVATE_PREFIX: Final[str] = "_"


def _radon_complexities(stdout: str, logger: logging.Logger) -> list[int]:
    """Every function complexity in radon's JSON output.

    The walk that stood here kept `functions_count` as its own counter
    alongside the list it counted.

    Args:
        stdout: radon's raw stdout.
        logger: Where to report unparseable output.

    Returns:
        One complexity per function measured.
    """
    if not stdout:
        return []

    try:
        measured = json.loads(stdout)
    except json.JSONDecodeError:
        logger.warning("Failed to parse radon cc JSON output")
        return []

    return [
        RadonFunction.model_validate(function).complexity
        for functions in measured.values()
        for function in functions
    ]


def _docstring_counts(tree: ast.AST) -> Counter[str]:
    """Documented and total definitions in one module.

    Private functions are skipped, as before; private classes are not,
    which is how the walk this replaces behaved.

    Args:
        tree: The parsed module.

    Returns:
        The four tallies for this module.
    """
    counts: Counter[str] = Counter()

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            counts[TOTAL_CLASSES] += 1
            if ast.get_docstring(node):
                counts[DOCUMENTED_CLASSES] += 1
            continue

        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name.startswith(PRIVATE_PREFIX):
            continue

        counts[TOTAL_FUNCTIONS] += 1
        if ast.get_docstring(node):
            counts[DOCUMENTED_FUNCTIONS] += 1

    return counts


class BanditSeverity(StrEnum):
    """A severity bandit reports.

    Counted by a three-arm if/elif into three separately-named counters,
    which is the same tally written three times.
    """

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


def _bandit_findings(
    stdout: str, logger: logging.Logger
) -> tuple[Counter[BanditSeverity], list[BanditIssue]]:
    """The findings in bandit's JSON output.

    Args:
        stdout: bandit's raw stdout.
        logger: Where to report unparseable output.

    Returns:
        A count per severity, and the findings, in order.
    """
    counts: Counter[BanditSeverity] = Counter()
    findings: list[BanditIssue] = []

    if not stdout:
        return counts, findings

    try:
        report = BanditReport.model_validate_json(stdout)
    except (json.JSONDecodeError, ValidationError):
        logger.warning("Failed to parse bandit JSON output")
        return counts, findings

    for issue in report.results:
        findings.append(issue)
        for member in BanditSeverity:
            if issue.issue_severity == member:
                counts[member] += 1
                break

    return counts, findings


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
            return self.create_success_result(BanditFindings.no_files())

        # Run bandit analysis
        bandit_result = self._run_bandit_analysis(package_path)

        # The severity weights, the floor and the perfect score were
        # four bare numbers in one expression here, over counts read
        # back out of a dict by name.
        return self.create_success_result(bandit_result.as_metrics())

    def _analyze_wheel_security(self, wheel_path: Path) -> AnalysisResult:
        """Analyze security for a wheel file."""
        return self.create_success_result(BanditFindings.not_measurable())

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

    def _run_bandit_analysis(self, package_path: Path) -> BanditFindings:
        """Run bandit security analysis."""
        if not self._has_bandit():
            return BanditFindings(note=NOTE_BANDIT_UNAVAILABLE)

        try:
            cmd = ["bandit", "-f", "json", "-r", str(package_path)]
            result = self.run_command(
                cmd, cwd=package_path, timeout=TOOL_TIMEOUT_SECONDS
            )

            counts, findings = _bandit_findings(result.stdout, self.logger)

            return BanditFindings(
                high_severity=counts[BanditSeverity.HIGH],
                medium_severity=counts[BanditSeverity.MEDIUM],
                low_severity=counts[BanditSeverity.LOW],
                issues=findings[:MAX_REPORTED_ISSUES],
            )

        except Exception as e:
            self.logger.warning(f"Bandit analysis failed: {e}")
            return BanditFindings(error=str(e))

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
            return self.create_success_result(DocstringCoverage.no_files())

        # Analyze docstring coverage using AST
        ast_results = self._analyze_ast_docstrings(python_files)

        # The sum, the division and the empty guard were all here,
        # over four counts read back out of a dict by name.
        return self.create_success_result(ast_results.as_metrics())

    def _analyze_wheel_documentation(self, wheel_path: Path) -> AnalysisResult:
        """Analyze documentation for a wheel file."""
        return self.create_success_result(DocstringCoverage.not_measurable())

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

    def _analyze_ast_docstrings(self, python_files: list[Path]) -> DocstringCoverage:
        """Docstring coverage across a set of files.

        Args:
            python_files: The files to read.

        Returns:
            Counts of documented and total functions and classes.

        The nesting here reached depth 7 because one loop opened a file,
        parsed it, walked it and classified each node in a single body.
        """
        totals: Counter[str] = Counter()

        for py_file in python_files:
            try:
                source = py_file.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(py_file))
            except (OSError, SyntaxError) as error:
                self.logger.debug(f"Error parsing {py_file}: {error}")
                continue
            totals.update(_docstring_counts(tree))

        return DocstringCoverage(
            total_functions=totals[TOTAL_FUNCTIONS],
            documented_functions=totals[DOCUMENTED_FUNCTIONS],
            total_classes=totals[TOTAL_CLASSES],
            documented_classes=totals[DOCUMENTED_CLASSES],
            files_analyzed=len(python_files),
        )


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
            return self.create_success_result(ComplexityMeasurement.tool_unavailable())

        try:
            if is_readable_wheel(package_path):
                return self._analyze_wheel_complexity(package_path)
            else:
                return self._analyze_source_complexity(package_path)
        except Exception as e:
            return self.create_error_result(f"Complexity analysis failed: {e}")

    def _analyze_source_complexity(self, package_path: Path) -> AnalysisResult:
        """Analyze complexity for a source directory."""
        # The three bands, the linear fall-off past them and the two
        # assumed defaults were bare numbers here, and the defaults were
        # spelled again in each of `_run_cyclomatic_complexity`'s three
        # return paths.
        return self.create_success_result(
            self._run_cyclomatic_complexity(package_path).as_metrics()
        )

    def _analyze_wheel_complexity(self, wheel_path: Path) -> AnalysisResult:
        """Analyze complexity for a wheel file."""
        return self.create_success_result(ComplexityMeasurement.not_measurable())

    def _run_cyclomatic_complexity(self, package_path: Path) -> ComplexityMeasurement:
        """Run radon cyclomatic complexity analysis.

        Args:
            package_path: The directory to measure.

        Returns:
            What radon measured. A run that produced nothing falls back
            to the assumed defaults, which are the model's own — they
            were spelled out separately in each of the three paths that
            returned them.
        """
        try:
            cmd = ["radon", "cc", "--json", str(package_path)]
            result = self.run_command(
                cmd, cwd=package_path, timeout=QUICK_TOOL_TIMEOUT_SECONDS
            )

            if result.returncode != 0:
                return ComplexityMeasurement()

            complexities = _radon_complexities(result.stdout, self.logger)
            if not complexities:
                return ComplexityMeasurement()

            return ComplexityMeasurement(
                average_complexity=sum(complexities) / len(complexities),
                max_complexity=max(complexities),
                functions_count=len(complexities),
            )

        except Exception as e:
            self.logger.warning(f"Radon cc analysis failed: {e}")
            return ComplexityMeasurement(error=str(e))
