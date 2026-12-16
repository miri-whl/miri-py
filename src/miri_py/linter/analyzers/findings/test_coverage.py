"""What a coverage run measured."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ....core.json_types import JsonObject
from .common import UNMEASURED
from .documents import (
    CoverageDocument,
)

NOTE_COVERAGE_NEEDS_SOURCE: str = "Coverage analysis requires source code with tests"


class CoverageTotals(BaseModel):
    """The slice of coverage.py's JSON report this analyzer reads.

    Read as `coverage_data.get("totals", {}).get(<key>, <default>)`
    five times over, so the `totals` lookup and its empty fallback were
    repeated once per field.

    Attributes:
        percent_covered: Line coverage as a percentage.
        percent_covered_display: What the report publishes as branch
            coverage. It is coverage.py's display string for the same
            line figure, not a branch measurement — preserved because
            consumers read the key, and flagged because the name is
            wrong.
        num_statements: Statements measured.
        covered_lines: Statements executed.
        missing_lines: Statements not executed.
    """

    model_config = ConfigDict(extra="ignore")

    percent_covered: float = Field(default=0.0)
    percent_covered_display: float = Field(default=0.0)
    num_statements: int = Field(default=0, ge=0)
    covered_lines: int = Field(default=0, ge=0)
    missing_lines: int = Field(default=0, ge=0)


class CoverageReport(BaseModel):
    """The slice of coverage.py's JSON report this analyzer reads.

    `coverage_data.get("totals", {})` and `.get("files", {})` were the
    two string keys left after the totals themselves were modelled.

    Attributes:
        totals: The report's summary section.
        files: Per-file entries; only the count is read.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    totals: CoverageTotals = Field(default_factory=CoverageTotals)
    files: JsonObject = Field(default_factory=dict)

    def file_count(self) -> int:
        """How many files the report covered.

        The only thing any caller wants from `files`, derived at the
        reader as `len(report.files)`.

        Returns:
            The number of files in the report.
        """
        return len(self.files)


class CoverageMetrics(BaseModel):
    """What a coverage run measured.

    Attributes:
        line_coverage: Percentage of statements executed.
        branch_coverage: See `CoverageTotals.percent_covered_display`.
        total_lines: Statements measured.
        covered_lines: Statements executed.
        missing_lines: Statements not executed.
        has_tests: Whether any tests were found to run.
        test_files_found: How many test paths were found.
        files_analyzed: How many files the report covered.
    """

    model_config = ConfigDict(frozen=True)

    line_coverage: float = Field(default=0.0)
    branch_coverage: float = Field(default=0.0)
    total_lines: int = Field(default=0, ge=0)
    covered_lines: int = Field(default=0, ge=0)
    missing_lines: int = Field(default=0, ge=0)
    has_tests: bool = Field(default=False)
    test_files_found: int = Field(default=0, ge=0)
    files_analyzed: int = Field(default=0, ge=0)

    @classmethod
    def measured(
        cls, totals: CoverageTotals, test_files: int, files_analyzed: int
    ) -> CoverageMetrics:
        """A completed coverage run.

        Args:
            totals: The report's totals section.
            test_files: How many test paths were found.
            files_analyzed: How many files the report covered.

        Returns:
            The metrics.
        """
        return cls(
            line_coverage=totals.percent_covered,
            branch_coverage=totals.percent_covered_display,
            total_lines=totals.num_statements,
            covered_lines=totals.covered_lines,
            missing_lines=totals.missing_lines,
            has_tests=True,
            test_files_found=test_files,
            files_analyzed=files_analyzed,
        )

    def as_metrics(self) -> CoverageDocument:
        """This run as the report publishes it.

        Returns:
            The metrics document.
        """
        return CoverageDocument(
            line_coverage=self.line_coverage,
            branch_coverage=self.branch_coverage,
            total_lines=self.total_lines,
            covered_lines=self.covered_lines,
            missing_lines=self.missing_lines,
            has_tests=self.has_tests,
            test_files_found=self.test_files_found,
            files_analyzed=self.files_analyzed,
        )

    @staticmethod
    def no_tests() -> CoverageDocument:
        """Metrics for a package with no tests to run.

        Returns:
            The metrics document. Zero coverage, and `has_tests` false
            so a reader can tell "none ran" from "ran and covered
            nothing".
        """
        return CoverageDocument(
            line_coverage=0.0,
            branch_coverage=0.0,
            total_lines=0,
            covered_lines=0,
            missing_lines=0,
            has_tests=False,
            test_files_found=0,
        )

    @staticmethod
    def _incomplete(test_files: int) -> CoverageDocument:
        """The shared shape of the two runs that produced no numbers.

        This was a dict literal whose seven keys were hand-typed to
        match `CoverageDocument`'s field names, with a `**extra` bag for
        the eighth — so the two sides agreed only by inspection, and its
        callers' docstrings said "the metrics document" about something
        that was not one.

        Neither outcome key is set here. `exclude_unset` publishes on
        whether a field was *set*, and passing `None` sets it, so a run
        that errored would otherwise publish `analysis_failed: null`
        beside its error. The callers say which outcome this was.

        The five measurements are null. They were zero beside
        `has_tests: true`, which reads as "the tests ran and covered
        nothing": the one sentence this run cannot support, published
        next to the error saying so. `no_tests` keeps its zeros because
        there `has_tests` is false and nothing was left to measure.

        Args:
            test_files: How many test paths were found.

        Returns:
            The metrics document, with neither outcome key set.
        """
        return CoverageDocument(
            line_coverage=UNMEASURED,
            branch_coverage=UNMEASURED,
            total_lines=UNMEASURED,
            covered_lines=UNMEASURED,
            missing_lines=UNMEASURED,
            has_tests=True,
            test_files_found=test_files,
        )

    @staticmethod
    def run_failed(test_files: int, reason: str) -> CoverageDocument:
        """Metrics for a run that raised.

        Args:
            test_files: How many test paths were found.
            reason: What went wrong.

        Returns:
            The metrics document.
        """
        return CoverageMetrics._incomplete(test_files).that_errored(reason)

    @staticmethod
    def produced_no_report(test_files: int) -> CoverageDocument:
        """Metrics for a run that finished without a usable report.

        Args:
            test_files: How many test paths were found.

        Returns:
            The metrics document.
        """
        return CoverageMetrics._incomplete(test_files).that_produced_no_report()

    @staticmethod
    def not_measurable() -> CoverageDocument:
        """Metrics for an artifact whose source is not available.

        Returns:
            The metrics document, every measurement absent.
        """
        return CoverageDocument(
            line_coverage=UNMEASURED,
            branch_coverage=UNMEASURED,
            total_lines=UNMEASURED,
            covered_lines=UNMEASURED,
            missing_lines=UNMEASURED,
            has_tests=False,
            test_files_found=0,
            wheel_analysis=True,
            note=NOTE_COVERAGE_NEEDS_SOURCE,
        )
