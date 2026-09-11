"""What the security and complexity scans reported."""

from __future__ import annotations

from collections import Counter

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    computed_field,
)

from ...models.layers import BanditSeverity
from .common import (
    NOTE_NO_PYTHON_FILES,
    PERFECT_PERCENTAGE,
    REPORTED_PRECISION,
    UNMEASURED,
)
from .documents import (
    BanditDetails,
    BanditIssue,
    ComplexityDetails,
    ComplexityMetrics,
    SecurityMetrics,
)

# What one finding of each severity costs the security score. These were
# bare `25`, `10` and `5` inside one expression at the call site.
HIGH_SEVERITY_PENALTY: float = 25.0

MEDIUM_SEVERITY_PENALTY: float = 10.0

LOW_SEVERITY_PENALTY: float = 5.0

# What a wheel scores for security. Nothing is measured — the source is
# not there to measure — so this is an assumption, written as a bare
# `95.0` with the reason in a trailing comment.
WHEEL_ASSUMED_SECURITY_SCORE: float = 95.0

NOTE_BANDIT_UNAVAILABLE: str = "bandit not available"

NOTE_SECURITY_LIMITED: str = "Limited security analysis for wheel files"

# What complexity is assumed when radon measured nothing. Written four
# times each: in the no-output case, the no-functions case, the error
# case, and again as the caller's `.get()` defaults.
ASSUMED_AVERAGE_COMPLEXITY: float = 2.0

ASSUMED_MAX_COMPLEXITY: float = 5.0

# What a package scores when radon is not installed. Nothing is
# measured, so this is an assumption — it was a bare `85.0` with the
# reason in a trailing comment.
TOOL_UNAVAILABLE_SCORE: float = 85.0

# Average complexity up to each bound earns the score beside it.
COMPLEXITY_BANDS: tuple[tuple[float, float], ...] = (
    (2.0, 100.0),
    (5.0, 85.0),
    (10.0, 70.0),
)

# Past the last band the score falls off linearly from this base.
STEEP_BAND_START: float = 10.0

STEEP_BAND_BASE: float = 50.0

STEEP_BAND_COST_PER_POINT: float = 5.0

NOTE_RADON_UNAVAILABLE: str = "radon not available"

NOTE_COMPLEXITY_NEEDS_SOURCE: str = "Complexity analysis requires source code"


class BanditOutput(BaseModel):
    """bandit's JSON report, as this project reads it.

    `report.get("results", [])` was the one string key standing between
    the report and a typed walk over it.

    Named `BanditReport` until it collided with the CLI's report of the
    same name — the two were unrelated models one import line apart, and
    their sibling classes had already crashed `miri lint` for exactly
    that reason. This one is the tool's document; the other is ours.

    Two consumers parsed this stdout and counted severities two ways:
    the security analyzer through `BanditIssue`, whose severity is the
    closed lowercase vocabulary, and the `analyze-code` command with a
    raw `== "HIGH"` against bandit's own casing. Both now count here.

    Attributes:
        results: One record per finding, parsed.
        raw_results: The same records untouched. `analyze-code`
            republishes bandit's entries verbatim, extra keys and all,
            so the raw form is carried beside the parsed one rather than
            re-read from the document with a string key.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    results: list[BanditIssue] = Field(default_factory=list)
    raw_results: list[JsonValue] = Field(
        default_factory=list, validation_alias="results"
    )

    def severity_counts(self) -> Counter[BanditSeverity]:
        """How many findings landed at each severity.

        Returns:
            A count per severity. An unrecognised severity is counted
            under UNDEFINED rather than dropped, which is the whole
            reason the severity is an enum and not a string.
        """
        return Counter(issue.issue_severity for issue in self.results)

    def count(self, severity: BanditSeverity) -> int:
        """How many findings at one severity.

        Args:
            severity: The severity to count.

        Returns:
            The number of findings bandit reported at it.
        """
        return sum(1 for issue in self.results if issue.issue_severity is severity)


class BanditFindings(BaseModel):
    """What bandit reported, and what it costs.

    Attributes:
        high_severity: How many findings at high severity.
        medium_severity: How many at medium.
        low_severity: How many at low.
        issues: The findings themselves, already capped for the report.
        note: Why bandit produced nothing, when it produced nothing.
        error: What went wrong, when something did.
    """

    model_config = ConfigDict(frozen=True)

    high_severity: int = Field(default=0, ge=0)
    medium_severity: int = Field(default=0, ge=0)
    low_severity: int = Field(default=0, ge=0)
    issues: list[BanditIssue] = Field(default_factory=list)
    note: str = Field(default="")
    error: str = Field(default="")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def issues_count(self) -> int:
        """How many findings there are.

        Returns:
            The count, which was tracked as its own field beside the
            list it counts.
        """
        return len(self.issues)

    def security_score(self) -> float:
        """The score these findings earn.

        The three per-severity costs, the floor and the perfect score
        were bare numbers in one expression at the call site.

        Returns:
            The score, floored at zero. No findings is a perfect score.
        """
        if not self.issues:
            return PERFECT_PERCENTAGE
        penalty = (
            self.high_severity * HIGH_SEVERITY_PENALTY
            + self.medium_severity * MEDIUM_SEVERITY_PENALTY
            + self.low_severity * LOW_SEVERITY_PENALTY
        )
        return max(PERFECT_PERCENTAGE - penalty, 0.0)

    def as_details(self) -> dict[str, JsonValue]:
        """The findings, as the report nests them under `bandit_details`.

        Returns:
            The details document, carrying `note` or `error` only when
            one applies.
        """
        details: dict[str, JsonValue] = BanditDetails(
            issues_count=self.issues_count,
            high_severity=self.high_severity,
            medium_severity=self.medium_severity,
            low_severity=self.low_severity,
            issues=[issue.model_dump(mode="json") for issue in self.issues],
        ).as_document()
        if self.note:
            details["note"] = self.note
        if self.error:
            details["error"] = self.error
        return details

    def as_metrics(self) -> dict[str, JsonValue]:
        """This result as the report publishes it.

        `vulnerability_count` and `total_vulnerabilities` are the same
        number under two names; both are published because consumers
        read both.

        Returns:
            The metrics document.
        """
        return SecurityMetrics(
            security_score=round(self.security_score(), REPORTED_PRECISION),
            vulnerability_count=self.issues_count,
            total_vulnerabilities=self.issues_count,
            bandit_issues=[issue.model_dump(mode="json") for issue in self.issues],
            bandit_details=self.as_details(),
        ).as_document()

    @staticmethod
    def no_files() -> dict[str, JsonValue]:
        """Metrics for a package with no Python files.

        Returns:
            The metrics document, clean by vacuity.
        """
        return SecurityMetrics(
            security_score=PERFECT_PERCENTAGE,
            vulnerability_count=0,
            total_vulnerabilities=0,
            bandit_issues=[],
            note=NOTE_NO_PYTHON_FILES,
        ).as_document()

    @staticmethod
    def not_measurable() -> dict[str, JsonValue]:
        """Metrics for a wheel, whose source cannot be scanned.

        Returns:
            The metrics document, carrying the assumed score.
        """
        return SecurityMetrics(
            security_score=WHEEL_ASSUMED_SECURITY_SCORE,
            vulnerability_count=0,
            total_vulnerabilities=0,
            bandit_issues=[],
            wheel_analysis=True,
            note=NOTE_SECURITY_LIMITED,
        ).as_document()


class RadonFunction(BaseModel):
    """The slice of one radon record this analyzer reads.

    `function.get("complexity", 1)` was a string key and a bare default
    for a field radon always supplies.

    Attributes:
        complexity: Its cyclomatic complexity.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    complexity: int = Field(default=1, ge=0)


class ComplexityMeasurement(BaseModel):
    """What radon measured about a package's cyclomatic complexity.

    Attributes:
        average_complexity: Mean across the functions measured.
        max_complexity: The worst single function.
        functions_count: How many were measured.
        error: What went wrong, when something did.
    """

    model_config = ConfigDict(frozen=True)

    average_complexity: float = Field(default=ASSUMED_AVERAGE_COMPLEXITY, ge=0.0)
    max_complexity: float = Field(default=ASSUMED_MAX_COMPLEXITY, ge=0.0)
    functions_count: int = Field(default=0, ge=0)
    error: str = Field(default="")

    def score(self) -> float:
        """The score this complexity earns.

        The three bands and the linear fall-off past them were bare
        numbers in an if/elif chain.

        Returns:
            The score, floored at zero.
        """
        for bound, score in COMPLEXITY_BANDS:
            if self.average_complexity <= bound:
                return score
        over = self.average_complexity - STEEP_BAND_START
        return max(STEEP_BAND_BASE - over * STEEP_BAND_COST_PER_POINT, 0.0)

    def as_details(self) -> dict[str, JsonValue]:
        """The raw measurement, as `_run_cyclomatic_complexity` returned it.

        Returns:
            The measurement document.
        """
        details: dict[str, JsonValue] = ComplexityDetails(
            average_complexity=self.average_complexity,
            max_complexity=self.max_complexity,
            functions_count=self.functions_count,
        ).as_document()
        if self.error:
            details["error"] = self.error
        return details

    def as_metrics(self) -> dict[str, JsonValue]:
        """This measurement as the report publishes it.

        `maintainability_index` repeats `complexity_score`; the comment
        beside it said "Use same score for now", and it is derived from
        the same value here rather than rounded a second time.

        Returns:
            The metrics document.
        """
        rounded = round(self.score(), REPORTED_PRECISION)
        return ComplexityMetrics(
            complexity_score=rounded,
            maintainability_index=rounded,
            average_complexity=round(self.average_complexity, REPORTED_PRECISION),
            max_complexity=self.max_complexity,
            functions_analyzed=self.functions_count,
        ).as_document()

    @staticmethod
    def tool_unavailable() -> dict[str, JsonValue]:
        """Metrics for a package radon could not be run against.

        Returns:
            The metrics document, carrying the assumed score.
        """
        return ComplexityMetrics(
            complexity_score=TOOL_UNAVAILABLE_SCORE,
            maintainability_index=TOOL_UNAVAILABLE_SCORE,
            average_complexity=UNMEASURED,
            max_complexity=UNMEASURED,
            functions_analyzed=0,
            note=NOTE_RADON_UNAVAILABLE,
        ).as_document()

    @staticmethod
    def not_measurable() -> dict[str, JsonValue]:
        """Metrics for an artifact whose source is not available.

        Returns:
            The metrics document, every measurement absent.
        """
        return ComplexityMetrics(
            complexity_score=UNMEASURED,
            maintainability_index=UNMEASURED,
            average_complexity=UNMEASURED,
            max_complexity=UNMEASURED,
            functions_analyzed=UNMEASURED,
            wheel_analysis=True,
            note=NOTE_COMPLEXITY_NEEDS_SOURCE,
        ).as_document()
