"""The document `analyze-code` produces.

It was a dict literal with five differently-typed values, filled in by
indexed assignment as the run progressed:

    results = {"package_path": str(...), "tools_run": [...],
               "tool_results": {}, "summary": {}, "timestamp": None}

mypy joins those value types into `Collection[str] | None`, so every
later `results["tool_results"][tool] = ...` was an error and the whole
structure was unreadable to a type checker. That is not a mypy quirk —
it is the shape genuinely being five different things at once.

Modelled here, so the report has a type and the runners have a contract.
"""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue, SerializeAsAny

from ....core.json_types import JsonObject
from ..engine.integrations import ToolOutcome, ToolStatus

if TYPE_CHECKING:
    # The old linter is imported only when the MIRI row is asked for.
    from ....linter.models.report import LinterReport

# What a failed tool reports when it gave no reason.
UNKNOWN_ERROR: Final[str] = "Unknown error"

NO_SCORE: Final[float] = 0.0
PERFECT_SCORE: Final[float] = 100.0

# How mypy marks an error line, and how many of them score zero.
MYPY_ERROR_MARK: Final[str] = "error:"
MYPY_ERRORS_AT_NO_SCORE: Final[int] = 50

# Grade boundaries, in percent.
GRADE_A_FLOOR: Final[float] = 90.0
GRADE_B_FLOOR: Final[float] = 80.0
GRADE_C_FLOOR: Final[float] = 70.0
GRADE_D_FLOOR: Final[float] = 60.0

GRADE_A: Final[str] = "A"
GRADE_B: Final[str] = "B"
GRADE_C: Final[str] = "C"
GRADE_D: Final[str] = "D"
GRADE_F: Final[str] = "F"

TIMESTAMP_NOT_SET: Final[str] = ""


def grade_for(score: float) -> str:
    """The letter grade a percentage earns.

    Args:
        score: The score, in percent.

    Returns:
        The letter grade.
    """
    if score >= GRADE_A_FLOOR:
        return GRADE_A
    if score >= GRADE_B_FLOOR:
        return GRADE_B
    if score >= GRADE_C_FLOOR:
        return GRADE_C
    if score >= GRADE_D_FLOOR:
        return GRADE_D
    return GRADE_F


class ToolReport(BaseModel):
    """One tool's entry in the report.

    `extra="allow"`: each runner adds its own keys — pylint's message
    counts, radon's complexity grades — and those reach the JSON output.
    Dropping them here would quietly shrink what the command reports.

    Attributes:
        status: What became of the run.
        score: Its score in percent, absent when the tool did not run.
        error: Why it did not run, when it did not.
        issues: What it complained about.
    """

    model_config = ConfigDict(extra="allow")

    status: ToolStatus = Field(default=ToolStatus.ERROR)
    score: float | None = Field(default=None)
    error: str = Field(default="")
    issues: list[str] = Field(default_factory=list)

    @classmethod
    def from_outcome(cls, outcome: ToolOutcome) -> ToolReport:
        """One external tool's outcome as a report entry.

        Lives here rather than on `ToolOutcome`: the integrations layer
        knows how to run a tool, and should not also know the shape of a
        CLI command's document.

        Args:
            outcome: What `run_tool` produced.

        Returns:
            The entry. A tool that did not run carries no score: reporting
            zero would say it scored zero, which is a different claim.
        """
        return cls(
            status=outcome.status,
            score=outcome.score if outcome.ran() else None,
            issues=outcome.issues,
            error=outcome.error,
        )

    def completed(self) -> bool:
        """Whether this tool produced a verdict.

        Returns:
            True only for a completed run.
        """
        return self.status is ToolStatus.COMPLETED

    def counts_toward_the_average(self) -> bool:
        """Whether this tool's score belongs in the summary average.

        A tool that never ran must not pull the average toward zero —
        grading a package on tools nobody installed says nothing about
        the package.

        Returns:
            True when the run completed and reported a score.
        """
        return self.completed() and self.score is not None

    def detail(self) -> str:
        """One line about what this tool found.

        The CSV and the Rich table both asked for this by probing the
        published document for `violation_count`, then `error_count`,
        then `total_issues` — three string keys, tried in order, against
        a document whose subclasses each declare exactly one of them.
        Each subclass answers for itself now.

        Returns:
            The detail text, or the failure reason when the tool did not
            run, or an empty string when it has nothing to add.
        """
        if self.status is ToolStatus.ERROR:
            return self.error or UNKNOWN_ERROR
        return ""


class SubprocessToolReport(ToolReport):
    """A report from a tool run as a subprocess.

    Attributes:
        exit_code: The process's exit status. Kept because a tool can
            exit non-zero and still have produced usable findings, and
            the two are not the same thing.
    """

    exit_code: int = Field(default=0)


class PylintReport(SubprocessToolReport):
    """What pylint found.

    Attributes:
        messages: pylint's own JSON records, unmodified. External tool
            output is a genuine boundary — the schema belongs to pylint,
            not to us.
        message_count: How many it emitted.
    """

    messages: list[JsonValue] = Field(default_factory=list)
    message_count: int = Field(default=0, ge=0)

    def detail(self) -> str:
        """How many messages pylint raised.

        Returns:
            The count, or the base answer when the run failed.
        """
        return super().detail() or f"{self.message_count} messages"


class MypyReport(SubprocessToolReport):
    """What mypy found.

    Attributes:
        error_count: How many errors it reported.
        output: Its raw stdout, kept for the detail view.
    """

    error_count: int = Field(default=0, ge=0)
    output: str = Field(default="")

    @classmethod
    def from_process(cls, process: subprocess.CompletedProcess[str]) -> MypyReport:
        """What a finished mypy run printed, counted and scored.

        Args:
            process: The run.

        Returns:
            The entry. Fewer errors score higher.
        """
        lines = process.stdout.split("\n") if process.stdout else []
        error_count = sum(1 for line in lines if MYPY_ERROR_MARK in line)
        return cls(
            status=ToolStatus.COMPLETED,
            score=max(
                NO_SCORE,
                PERFECT_SCORE - error_count / MYPY_ERRORS_AT_NO_SCORE * PERFECT_SCORE,
            ),
            error_count=error_count,
            output=process.stdout,
            exit_code=process.returncode,
        )

    def detail(self) -> str:
        """How many errors mypy reported.

        Returns:
            The count, or the base answer when the run failed.
        """
        return super().detail() or f"{self.error_count} errors"


class RuffReport(SubprocessToolReport):
    """What ruff found.

    Attributes:
        violation_count: How many violations it reported.
        violations: ruff's own JSON records, unmodified.
    """

    violation_count: int = Field(default=0, ge=0)
    violations: list[JsonValue] = Field(default_factory=list)

    def detail(self) -> str:
        """How many violations ruff reported.

        Returns:
            The count, or the base answer when the run failed.
        """
        return super().detail() or f"{self.violation_count} violations"


class BanditReport(SubprocessToolReport):
    """What bandit found.

    Attributes:
        total_issues: How many issues in all.
        high_severity: How many at high severity.
        medium_severity: How many at medium severity.
        results: bandit's own JSON records, unmodified.
    """

    total_issues: int = Field(default=0, ge=0)
    high_severity: int = Field(default=0, ge=0)
    medium_severity: int = Field(default=0, ge=0)
    results: list[JsonValue] = Field(default_factory=list)

    def detail(self) -> str:
        """How many findings bandit reported.

        Returns:
            The count, or the base answer when the run failed.
        """
        return super().detail() or f"{self.total_issues} issues"


class RadonReport(SubprocessToolReport):
    """What radon measured.

    Attributes:
        average_complexity: Mean cyclomatic complexity across functions.
        function_count: How many functions it measured.
        complexity_data: radon's own JSON records, unmodified.
    """

    average_complexity: float = Field(default=0.0, ge=0.0)
    function_count: int = Field(default=0, ge=0)
    complexity_data: JsonValue = Field(default=None)

    def detail(self) -> str:
        """The average complexity radon measured.

        Returns:
            The figure, or the base answer when the run failed.
        """
        return super().detail() or f"{self.average_complexity:.1f} avg complexity"


class MiriReport(ToolReport):
    """What this package's own linter found.

    Attributes:
        is_valid: Whether the package passed.
        errors: Blocking problems.
        warnings: Non-blocking problems.
        suggestions: Advice.
    """

    is_valid: bool = Field(default=False)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)

    @classmethod
    def from_lint(cls, result: LinterReport) -> MiriReport:
        """The old layered linter's result as a report entry.

        Args:
            result: What `MIRILinter.lint_package` returned.

        Returns:
            The entry.
        """
        return cls(
            status=ToolStatus.COMPLETED,
            score=result.overall_score,
            is_valid=result.is_valid,
            errors=result.errors,
            warnings=result.warnings,
            suggestions=result.suggestions,
        )


class AnalysisSummary(BaseModel):
    """What the tools said, taken together.

    Attributes:
        tools_run: How many tools were attempted.
        tools_completed: How many produced a verdict.
        tools_failed: How many did not.
        average_score: Mean of the scores that count. A VENDOR
            metric, not a MIRI Standard score. It blends external tool
            verdicts with miri's own six-layer blend, and a MUST-level
            conformance failure can disappear into it, which is the
            whole reason the standard defines two scores with stated
            meanings instead of one.

            `miri score` is where the standard's numbers live. Nothing
            here reaches `lint-report-v1`, and nothing should gate on
            it.
        min_score: Lowest such score.
        max_score: Highest such score.
        overall_grade: The letter grade for the average.

    The four score fields are absent when no tool produced a score. They
    were `0.0` and `F`, so a run where every tool was missing printed
    "Average Score: 0.0/100 (F)" and "Score Range: 0.0 - 0.0": a failing
    grade for something nobody measured, beside a per-tool table already
    marking each row as not run.
    """

    model_config = ConfigDict(frozen=True)

    tools_run: int = Field(default=0, ge=0)
    tools_completed: int = Field(default=0, ge=0)
    tools_failed: int = Field(default=0, ge=0)
    average_score: float | None = Field(default=None)
    min_score: float | None = Field(default=None)
    max_score: float | None = Field(default=None)
    overall_grade: str | None = Field(default=None)

    @classmethod
    def of(cls, tool_results: dict[str, ToolReport]) -> AnalysisSummary:
        """Summarise one run.

        Args:
            tool_results: Each tool's entry, by tool name.

        Returns:
            The summary, with no score or grade when no tool produced a
            score.
        """
        completed = [r for r in tool_results.values() if r.completed()]
        scores = [
            report.score
            for report in tool_results.values()
            if report.counts_toward_the_average() and report.score is not None
        ]
        average = sum(scores) / len(scores) if scores else None
        return cls(
            tools_run=len(tool_results),
            tools_completed=len(completed),
            tools_failed=len(tool_results) - len(completed),
            average_score=average,
            min_score=min(scores, default=None),
            max_score=max(scores, default=None),
            overall_grade=None if average is None else grade_for(average),
        )


class AnalysisReport(BaseModel):
    """Everything one `analyze-code` run produced.

    Attributes:
        package_path: The artifact analysed.
        tools_run: The tools attempted, in the order requested.
        tool_results: Each tool's entry, by name. `SerializeAsAny`
            because the entries are subclasses — `RuffReport`,
            `BanditReport` and the rest — and pydantic serialises by the
            declared type unless told otherwise. Declared as plain
            `ToolReport` it silently dropped every subclass field, so a
            ruff entry published its status and score and lost its
            violations, its count and its exit code.
        summary: The tools taken together.
        timestamp: When the run finished; TIMESTAMP_NOT_SET until it has.
    """

    model_config = ConfigDict(extra="allow")

    package_path: str = Field(default="")
    tools_run: list[str] = Field(default_factory=list)
    tool_results: dict[str, SerializeAsAny[ToolReport]] = Field(default_factory=dict)
    summary: AnalysisSummary = Field(default_factory=AnalysisSummary)
    timestamp: str = Field(default=TIMESTAMP_NOT_SET)

    def record(self, tool: str, result: ToolReport) -> None:
        """File one tool's result under its name.

        Args:
            tool: The tool's name.
            result: What it reported. Every runner returns a model, so
                there is no raw-dict path to accept.
        """
        self.tool_results[tool] = result

    def summarise(self) -> None:
        """Compute the summary from the results recorded so far."""
        self.summary = AnalysisSummary.of(self.tool_results)

    def to_wire(self) -> JsonObject:
        """This report as the command publishes it.

        Returns:
            The JSON-ready document, with each tool's extra keys intact.
        """
        return self.model_dump(mode="json", exclude_none=True)
