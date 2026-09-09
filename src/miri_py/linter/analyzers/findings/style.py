"""What the style tools reported."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .common import (
    NOTE_NO_PYTHON_FILES,
    PERCENTAGE_MULTIPLIER,
    PERFECT_PERCENTAGE,
    REPORTED_PRECISION,
    UNMEASURED,
)
from .documents import (
    Flake8Details,
    FormatterDetails,
    StyleDocument,
)

# What each issue per file costs the flake8 score, and the style score's
# own two penalties. All three were bare numbers inside the expressions
# that applied them, with the intent in a trailing comment.
FLAKE8_PENALTY_PER_ISSUE_RATIO: float = 10.0

STYLE_ISSUE_PENALTY_RATIO: float = 10.0

MAX_STYLE_ISSUE_PENALTY: float = 50.0

# How many flake8 findings the report carries.
MAX_REPORTED_FLAKE8_ISSUES: int = 50

NOTE_STYLE_NEEDS_SOURCE: str = "Style analysis requires source code"


class FormatterTool(StrEnum):
    """A formatter run in check mode, and how to read its verdict.

    `_run_black_analysis` and `_run_isort_analysis` were the same twenty
    lines twice over — the same availability guard, the same
    return-code branch, the same compliance division — differing only in
    which stream carries the count, what to count in it, and what the
    non-compliant total is called in the published report.

    Attributes:
        count_key: What the report calls the non-compliant count.
        marker: The text counted once per non-compliant file.
        reads_stderr: Whether the count and diff come from stderr.
        note: What to report when the tool is not installed.
    """

    count_key: str
    marker: str
    reads_stderr: bool
    note: str

    def __new__(
        cls, value: str, count_key: str, marker: str, reads_stderr: bool
    ) -> FormatterTool:
        """Build a member carrying how its output is read.

        Args:
            value: The tool's command name.
            count_key: What the report calls its non-compliant count.
            marker: The text counted per non-compliant file.
            reads_stderr: Whether to read stderr rather than stdout.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.count_key = count_key
        member.marker = marker
        member.reads_stderr = reads_stderr
        member.note = f"{value} not available"
        return member

    BLACK = ("black", "files_needing_format", "would reformat", False)
    ISORT = ("isort", "files_needing_sort", "ERROR:", True)


class FormatterCheck(BaseModel):
    """What one formatter reported about a package.

    Attributes:
        tool: Which formatter produced this.
        files_needing_change: How many files it would rewrite.
        total_files: How many it looked at.
        diff: What it would change, truncated for the report.
        available: Whether the tool was installed at all.
    """

    model_config = ConfigDict(frozen=True)

    tool: FormatterTool = Field(default=FormatterTool.BLACK)
    files_needing_change: int = Field(default=0, ge=0)
    total_files: int = Field(default=0, ge=0)
    diff: str = Field(default="")
    available: bool = Field(default=True)

    @classmethod
    def unavailable(cls, tool: FormatterTool) -> FormatterCheck:
        """The result when the tool is not installed.

        Args:
            tool: Which formatter.

        Returns:
            A result reporting no measurement.
        """
        return cls(tool=tool, available=False)

    def compliance(self) -> float | None:
        """How much of the package the formatter accepts.

        Returns:
            The percentage, or None when the tool did not run — None
            rather than a number, so an unmeasured tool cannot read as
            a perfect one.
        """
        if not self.available:
            return None
        if self.total_files <= 0:
            return PERFECT_PERCENTAGE
        compliant = self.total_files - self.files_needing_change
        return round(
            (compliant / self.total_files) * PERCENTAGE_MULTIPLIER, REPORTED_PRECISION
        )

    def as_details(self) -> dict[str, JsonValue]:
        """This result as the report nests it.

        Returns:
            The details document, under the key name this tool's family
            has always published.
        """
        if not self.available:
            return FormatterDetails(
                compliance=None,
                note=self.tool.note,
            ).as_document()

        details: dict[str, JsonValue] = {
            "compliance": self.compliance(),
            self.tool.count_key: self.files_needing_change,
            "total_files": self.total_files,
        }
        if self.diff:
            details["diff_output"] = self.diff
        return details


class Flake8TextIssue(BaseModel):
    """One finding parsed out of flake8's plain-text output.

    The JSON path passes flake8's own records through untouched — that
    is genuinely flake8's schema, not ours. This is the record *we*
    build when flake8 answers in text, so it has a type; it dumps to
    the same four keys the dict literal produced, keeping the published
    list one shape.

    Attributes:
        filename: The file the finding is in.
        line: Its line, as flake8 wrote it.
        column: Its column, as flake8 wrote it.
        message: The code and text, stripped.
    """

    model_config = ConfigDict(frozen=True)

    filename: str = Field(default="")
    line: str = Field(default="")
    column: str = Field(default="")
    message: str = Field(default="")


class Flake8Record(BaseModel):
    """The slice of one flake8 record this analyzer reads.

    `issue.get("filename", "")` was a string key used only to count the
    distinct files with findings.

    Attributes:
        filename: The file the finding is in.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    filename: str = Field(default="")


class Flake8Findings(BaseModel):
    """What flake8 reported.

    Attributes:
        total_issues: How many findings in all.
        files_with_issues: How many files carry at least one.
        issues: flake8's own records, already capped for the report.
        file_count: How many files were checked, for the density score.
        error: What went wrong, when something did.
    """

    model_config = ConfigDict(frozen=True)

    total_issues: int = Field(default=0, ge=0)
    files_with_issues: int = Field(default=0, ge=0)
    issues: list[JsonValue] = Field(default_factory=list)
    file_count: int = Field(default=0, ge=0)
    error: str = Field(default="")

    def score(self) -> float | None:
        """The score these findings earn.

        Returns:
            The score, or None when flake8 did not run. None rather
            than zero: a tool that measured nothing is not the same as
            a package that failed every check, and `black` and `isort`
            already answered None for the same condition.
        """
        if self.error:
            return None
        if self.file_count <= 0:
            return PERFECT_PERCENTAGE
        ratio = self.total_issues / self.file_count
        return round(
            max(PERFECT_PERCENTAGE - ratio * FLAKE8_PENALTY_PER_ISSUE_RATIO, 0.0),
            REPORTED_PRECISION,
        )

    def as_details(self) -> dict[str, JsonValue]:
        """This result as the report nests it under `flake8_details`.

        Returns:
            The details document.
        """
        details: dict[str, JsonValue] = Flake8Details(
            score=self.score(),
            total_issues=self.total_issues,
            files_with_issues=self.files_with_issues,
            issues=list(self.issues[:MAX_REPORTED_FLAKE8_ISSUES]),
        ).as_document()
        if self.error:
            details["error"] = self.error
        return details


class StyleMetrics(BaseModel):
    """How closely a package follows PEP 8.

    Attributes:
        flake8: What flake8 reported.
        black: What black reported.
        isort: What isort reported.
        total_files: How many files were checked.
    """

    model_config = ConfigDict(frozen=True)

    flake8: Flake8Findings = Field(default_factory=Flake8Findings)
    black: FormatterCheck = Field(default_factory=FormatterCheck)
    isort: FormatterCheck = Field(default_factory=FormatterCheck)
    total_files: int = Field(default=0, ge=0)

    def pep8_compliance(self) -> float:
        """The overall compliance figure the report publishes.

        Files without findings set the base; issue density then reduces
        it, capped. The base, the density factor and the cap were bare
        numbers in the expression that combined them.

        Returns:
            The percentage, floored at zero.
        """
        if self.total_files <= 0:
            return PERFECT_PERCENTAGE

        clean = self.total_files - self.flake8.files_with_issues
        file_compliance = (clean / self.total_files) * PERCENTAGE_MULTIPLIER

        if self.flake8.total_issues == 0:
            return file_compliance

        density = self.flake8.total_issues / self.total_files
        penalty = min(density * STYLE_ISSUE_PENALTY_RATIO, MAX_STYLE_ISSUE_PENALTY)
        return max(file_compliance - penalty, 0.0)

    @staticmethod
    def no_files() -> dict[str, JsonValue]:
        """Metrics for a package with no Python files.

        Returns:
            The metrics document, compliant by vacuity.
        """
        return StyleDocument(
            pep8_compliance=PERFECT_PERCENTAGE,
            total_files=0,
            files_with_issues=0,
            total_issues=0,
            flake8_score=PERFECT_PERCENTAGE,
            black_compliance=PERFECT_PERCENTAGE,
            isort_compliance=PERFECT_PERCENTAGE,
            note=NOTE_NO_PYTHON_FILES,
        ).as_document()

    @staticmethod
    def not_measurable() -> dict[str, JsonValue]:
        """Metrics for an artifact whose source is not available.

        Returns:
            The metrics document, every measurement absent.
        """
        return StyleDocument(
            pep8_compliance=UNMEASURED,
            total_files=UNMEASURED,
            files_with_issues=UNMEASURED,
            total_issues=UNMEASURED,
            flake8_score=UNMEASURED,
            black_compliance=UNMEASURED,
            isort_compliance=UNMEASURED,
            wheel_analysis=True,
            note=NOTE_STYLE_NEEDS_SOURCE,
        ).as_document()
