"""Code style analysis using flake8, black, and isort."""

import json
from pathlib import Path

from pydantic import JsonValue

from ...constants.files import EGG_INFO_SUFFIX, ProjectDirectory
from ...core.wheel_path import is_readable_wheel
from .base import (
    MAX_DIFF_CHARS,
    QUICK_TOOL_TIMEOUT_SECONDS,
    REPORTED_PRECISION,
    VERSION_CHECK_TIMEOUT_SECONDS,
    AnalysisResult,
    BaseAnalyzer,
)
from .findings import (
    Flake8Findings,
    Flake8Record,
    Flake8TextIssue,
    FormatterCheck,
    FormatterTool,
    StyleMetrics,
)
from .findings.documents import StyleDocument


def _issue_filename(issue: JsonValue) -> str:
    """The file one flake8 record names.

    Args:
        issue: One record, from flake8's JSON or the text fallback.

    Returns:
        Its filename, or "" when the record carries none.
    """
    if isinstance(issue, dict):
        return Flake8Record.model_validate(issue).filename
    return ""


def _flake8_issues(stdout: str) -> list[JsonValue]:
    """Every finding in flake8's output.

    flake8 is asked for JSON; when it answers with plain text the lines
    are parsed instead, which is the fallback the runner had inline.

    Args:
        stdout: flake8's raw stdout.

    Returns:
        One record per finding.
    """
    if not stdout.strip():
        return []

    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        return _flake8_text_issues(stdout)

    return list(parsed)


def _flake8_text_issues(stdout: str) -> list[JsonValue]:
    """Findings parsed from flake8's plain-text output.

    Args:
        stdout: flake8's raw stdout.

    Returns:
        One record per `file:line:col: message` line.
    """
    issues: list[JsonValue] = []

    for line in stdout.split("\n"):
        if not line.strip():
            continue
        parts = line.split(TEXT_FIELD_SEPARATOR, TEXT_FIELD_COUNT - 1)
        if len(parts) < TEXT_FIELD_COUNT:
            continue
        issues.append(
            Flake8TextIssue(
                filename=parts[0],
                line=parts[1],
                column=parts[2],
                message=parts[3].strip(),
            ).model_dump(mode="json")
        )

    return issues


# flake8's text output is `file:line:column: message`.
TEXT_FIELD_SEPARATOR: str = ":"
TEXT_FIELD_COUNT: int = 4

# The flags each formatter is run with in check mode.
CHECK_FLAGS: dict[FormatterTool, tuple[str, ...]] = {
    FormatterTool.BLACK: ("--check", "--diff"),
    FormatterTool.ISORT: ("--check-only", "--diff"),
}


class StyleAnalyzer(BaseAnalyzer[StyleDocument]):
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
            return self.create_success_result(StyleMetrics.no_files())

        # Run style analysis tools
        flake8_result = self._run_flake8_analysis(package_path, python_files)
        black_result = self._run_formatter_check(
            FormatterTool.BLACK, package_path, python_files
        )
        isort_result = self._run_formatter_check(
            FormatterTool.ISORT, package_path, python_files
        )

        style = StyleMetrics(
            flake8=flake8_result,
            black=black_result,
            isort=isort_result,
            total_files=len(python_files),
        )

        # `StyleDocument`, not a dict keyed by `AnalyzerMetric`. Its
        # field names already were these ten keys, so this was the model
        # written out a second time in another notation — the one shape
        # in this package that built its document by hand while its five
        # siblings constructed theirs.
        #
        # No defaults here. Each runner always sets its field, so a
        # default could only fire if the shape changed — and `100.0`
        # would then report an unmeasured tool as perfect. `black` and
        # `isort` already report None when the tool is absent.
        return self.create_success_result(
            StyleDocument(
                pep8_compliance=round(style.pep8_compliance(), REPORTED_PRECISION),
                total_files=style.total_files,
                files_with_issues=flake8_result.files_with_issues,
                total_issues=flake8_result.total_issues,
                flake8_score=flake8_result.score(),
                black_compliance=black_result.compliance(),
                isort_compliance=isort_result.compliance(),
                flake8_details=flake8_result.as_details(),
                black_details=black_result.as_details(),
                isort_details=isort_result.as_details(),
            )
        )

    def _analyze_wheel_style(self, wheel_path: Path) -> AnalysisResult:
        """Analyze style for a wheel file.

        For wheel files, we can't analyze source code style directly.

        Args:
            wheel_path: Path to wheel file

        Returns:
            AnalysisResult with limited style metrics
        """
        return self.create_success_result(StyleMetrics.not_measurable())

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
    ) -> Flake8Findings:
        """Run flake8 analysis.

        Args:
            package_path: Base package path.
            python_files: The files to check.

        Returns:
            What flake8 reported, or an empty result carrying the reason
            it could not be run.
        """
        try:
            cmd = ["flake8", "--format=json", *[str(f) for f in python_files]]
            result = self.run_command(
                cmd, cwd=package_path, timeout=QUICK_TOOL_TIMEOUT_SECONDS
            )

            if result.returncode == 0:
                return Flake8Findings(file_count=len(python_files))

            issues = _flake8_issues(result.stdout)
            return Flake8Findings(
                total_issues=len(issues),
                files_with_issues=len({_issue_filename(i) for i in issues}),
                issues=issues,
                file_count=len(python_files),
            )

        except Exception as e:
            self.logger.warning(f"Flake8 analysis failed: {e}")
            return Flake8Findings(error=str(e))

    def _run_formatter_check(
        self,
        tool: FormatterTool,
        package_path: Path,
        python_files: list[Path],
    ) -> FormatterCheck:
        """Run one formatter in check mode.

        This was `_run_black_analysis` and `_run_isort_analysis`: the
        same availability guard, the same return-code branch and the
        same compliance division written twice, differing only in which
        stream carries the count, what to count in it, and what the
        report calls the result.

        Args:
            tool: Which formatter to run.
            package_path: Base package path.
            python_files: The files to check.

        Returns:
            What the formatter reported.
        """
        if not self._has_tool(tool):
            return FormatterCheck.unavailable(tool)

        try:
            cmd = [str(tool), *CHECK_FLAGS[tool], *[str(f) for f in python_files]]
            result = self.run_command(
                cmd, cwd=package_path, timeout=QUICK_TOOL_TIMEOUT_SECONDS
            )

            if result.returncode == 0:
                return FormatterCheck(tool=tool, total_files=len(python_files))

            output = result.stderr if tool.reads_stderr else result.stdout
            return FormatterCheck(
                tool=tool,
                files_needing_change=output.count(tool.marker),
                total_files=len(python_files),
                diff=output[:MAX_DIFF_CHARS],
            )

        except Exception as e:
            self.logger.warning(f"{tool} analysis failed: {e}")
            return FormatterCheck.unavailable(tool)

    def _has_tool(self, tool: FormatterTool) -> bool:
        """Whether a formatter is installed.

        `_has_black` and `_has_isort` were the same five lines twice.

        Args:
            tool: Which formatter.

        Returns:
            True when it answers `--version`.
        """
        try:
            result = self.run_command(
                [str(tool), "--version"], timeout=VERSION_CHECK_TIMEOUT_SECONDS
            )
            return result.returncode == 0
        except Exception:
            return False
