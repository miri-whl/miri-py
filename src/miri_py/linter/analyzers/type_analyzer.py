"""Type annotation analysis using mypy and AST parsing."""

import ast
import json
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ...core.json_types import JsonObject
from ...core.wheel_path import is_readable_wheel
from .base import (
    MAX_REPORTED_ISSUES,
    REPORTED_PRECISION,
    TOOL_TIMEOUT_SECONDS,
    AnalysisResult,
    BaseAnalyzer,
)
from .findings import AnnotationCoverage, MypyFindings, MypyRecord
from .findings.documents import AnnotationMetrics

# The tallies `_annotation_counts` keeps, named rather than spelled at
# each of the ten sites that incremented or read them.
TOTAL_FUNCTIONS: Final[str] = "total_functions"
ANNOTATED_FUNCTIONS: Final[str] = "annotated_functions"
TOTAL_PARAMETERS: Final[str] = "total_parameters"
ANNOTATED_PARAMETERS: Final[str] = "annotated_parameters"

# A method's first parameter is the receiver, not part of the signature
# a caller sees.
RECEIVER_PARAMETERS: Final[frozenset[str]] = frozenset({"self", "cls"})

# A function counts as annotated when it declares a return type and at
# least this share of its parameters carry one. It was a bare `0.5`
# with the rule stated in a comment beside it.
ANNOTATED_PARAMETER_SHARE: Final[float] = 0.5


@dataclass(frozen=True)
class FunctionAnnotations:
    """How much of one function's signature is annotated.

    Attributes:
        parameters: Parameters a caller passes, receiver excluded.
        annotated_parameters: How many of them carry an annotation.
        is_annotated: Whether the function counts as annotated.
    """

    parameters: int
    annotated_parameters: int
    is_annotated: bool


def _declared_parameters(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ast.arg]:
    """The parameters a caller passes.

    Args:
        node: The function definition.

    Returns:
        Its arguments, without a leading `self` or `cls`.
    """
    args = node.args.args
    if args and args[0].arg in RECEIVER_PARAMETERS:
        return args[1:]
    return args


def _function_annotations(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> FunctionAnnotations:
    """How annotated one function is.

    Args:
        node: The function definition.

    Returns:
        Its parameter counts and whether it counts as annotated. A
        function with no parameters needs only its return type.
    """
    parameters = _declared_parameters(node)
    annotated = sum(1 for arg in parameters if arg.annotation is not None)
    enough = not parameters or annotated / len(parameters) >= ANNOTATED_PARAMETER_SHARE

    return FunctionAnnotations(
        parameters=len(parameters),
        annotated_parameters=annotated,
        is_annotated=node.returns is not None and enough,
    )


def _annotation_counts(tree: ast.AST) -> Counter[str]:
    """Annotation tallies for one module.

    Args:
        tree: The parsed module.

    Returns:
        The four tallies for this module.
    """
    counts: Counter[str] = Counter()

    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue

        counts[TOTAL_FUNCTIONS] += 1
        measured = _function_annotations(node)
        counts[TOTAL_PARAMETERS] += measured.parameters
        counts[ANNOTATED_PARAMETERS] += measured.annotated_parameters
        if measured.is_annotated:
            counts[ANNOTATED_FUNCTIONS] += 1

    return counts


class MypySeverity(StrEnum):
    """A severity mypy reports.

    Written out twice: once as `severity == "error"` against the JSON
    output, and once as `"error:" in line` against the text fallback.
    Two spellings of one closed set, in branches that must agree — a
    severity added to one would be counted by neither in the other.
    """

    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"


# In text output mypy writes the severity followed by a colon.
TEXT_SEVERITY_SUFFIX: Final[str] = ":"

# A perfect score, and what each issue-per-file costs against it.
PERFECT_SCORE: Final[float] = 100.0
PENALTY_PER_ISSUE_RATIO: Final[float] = 15.0

# The severities that count against the score. Notes are informational.
PENALISED_SEVERITIES: Final[frozenset[MypySeverity]] = frozenset(
    {MypySeverity.ERROR, MypySeverity.WARNING}
)


def _text_severity(line: str) -> MypySeverity | None:
    """The severity a plain-text mypy line reports.

    Args:
        line: One line of mypy's text output.

    Returns:
        Its severity, or None when the line names none.
    """
    lowered = line.lower()
    for severity in MypySeverity:
        if f"{severity}{TEXT_SEVERITY_SUFFIX}" in lowered:
            return severity
    return None


def _json_severity(record: JsonObject) -> MypySeverity:
    """The severity a mypy JSON record declares.

    Args:
        record: One parsed JSON line.

    Returns:
        Its severity, defaulting to ERROR as the chain did.
    """
    declared = MypyRecord.model_validate(record).severity
    for severity in MypySeverity:
        if declared == severity:
            return severity
    return MypySeverity.ERROR


def _parse_mypy_output(stdout: str) -> tuple[Counter[MypySeverity], list[JsonValue]]:
    """The severities and records in mypy's output.

    mypy is asked for JSON, but a line that is not JSON is still read
    for its severity — the fallback the chain here had.

    Args:
        stdout: mypy's raw stdout.

    Returns:
        A count per severity, and the JSON records that parsed.
    """
    counts: Counter[MypySeverity] = Counter()
    records: list[JsonValue] = []

    for raw_line in stdout.strip().split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            severity = _text_severity(line)
            if severity is not None:
                counts[severity] += 1
            continue

        records.append(record)
        counts[_json_severity(record)] += 1

    return counts, records


def _mypy_score(penalised: int, file_count: int) -> float:
    """The score a count of penalised findings earns.

    Args:
        penalised: How many errors and warnings were found.
        file_count: How many files were checked.

    Returns:
        The score, floored at zero. No files checked is a perfect score
        rather than a division.
    """
    if file_count <= 0:
        return PERFECT_SCORE
    ratio = penalised / file_count
    return max(PERFECT_SCORE - (ratio * PENALTY_PER_ISSUE_RATIO), 0.0)


class TypeAnalyzer(BaseAnalyzer[AnnotationMetrics]):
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
            return self.create_success_result(AnnotationCoverage.no_files())

        # Analyze type annotations using AST
        ast_results = self._analyze_ast_annotations(python_files)

        # Run mypy analysis if available
        mypy_results = self._run_mypy_analysis(package_path, python_files)

        # The three coverage figures were computed here, from four
        # counts read back out of a dict by name; they belong to the
        # thing that holds the counts.
        return self.create_success_result(
            ast_results.as_metrics(mypy_results, len(python_files))
        )

    def _analyze_wheel_types(self, wheel_path: Path) -> AnalysisResult:
        """Analyze type annotations for a wheel file.

        For wheel files, we can't analyze source code directly.

        Args:
            wheel_path: Path to wheel file

        Returns:
            AnalysisResult with limited type metrics
        """
        return self.create_success_result(AnnotationCoverage.not_measurable())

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

    def _analyze_ast_annotations(self, python_files: list[Path]) -> AnnotationCoverage:
        """Annotation coverage across a set of files.

        Args:
            python_files: The files to read.

        Returns:
            The counts, and how many files could not be parsed.

        The body here reached nesting depth 6 and mutated five counters,
        because one loop opened a file, parsed it, walked it, classified
        each function and did the receiver arithmetic inline.
        """
        totals: Counter[str] = Counter()
        files_with_errors = 0

        for py_file in python_files:
            try:
                source = py_file.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(py_file))
            except (OSError, ValueError, SyntaxError) as error:
                files_with_errors += 1
                self.logger.debug(f"Error parsing {py_file}: {error}")
                continue
            totals.update(_annotation_counts(tree))

        return AnnotationCoverage(
            total_functions=totals[TOTAL_FUNCTIONS],
            annotated_functions=totals[ANNOTATED_FUNCTIONS],
            total_parameters=totals[TOTAL_PARAMETERS],
            annotated_parameters=totals[ANNOTATED_PARAMETERS],
            files_with_errors=files_with_errors,
            files_analyzed=len(python_files) - files_with_errors,
        )

    def _run_mypy_analysis(
        self, package_path: Path, python_files: list[Path]
    ) -> MypyFindings:
        """Run mypy type checking analysis.

        Args:
            package_path: Base package path
            python_files: List of Python files to analyze

        Returns:
            What mypy reported, or an empty result carrying the reason
            it could not be run.
        """
        if not self.is_available():
            return MypyFindings.unavailable()

        try:
            cmd = [
                "mypy",
                "--show-error-codes",
                "--no-error-summary",
                "--output-format",
                "json",
            ] + [str(f) for f in python_files]

            result = self.run_command(
                cmd, cwd=package_path, timeout=TOOL_TIMEOUT_SECONDS
            )

            counts, records = _parse_mypy_output(result.stdout)
            penalised = sum(counts[severity] for severity in PENALISED_SEVERITIES)

            return MypyFindings(
                score=round(
                    _mypy_score(penalised, len(python_files)), REPORTED_PRECISION
                ),
                errors=counts[MypySeverity.ERROR],
                warnings=counts[MypySeverity.WARNING],
                notes=counts[MypySeverity.NOTE],
                total_issues=penalised,
                issues=records[:MAX_REPORTED_ISSUES],
                files_checked=len(python_files),
            )

        except Exception as e:
            self.logger.warning(f"Mypy analysis failed: {e}")
            return MypyFindings.failed(str(e))
