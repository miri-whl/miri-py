"""How much of a package's surface carries type annotations."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from .common import (
    NOTE_NO_PYTHON_FILES,
    PERFECT_PERCENTAGE,
    REPORTED_PRECISION,
    UNMEASURED,
    percentage,
)
from .documents import (
    AnnotationDetails,
    AnnotationMetrics,
    MypyDetails,
)

# Annotation coverage weights functions above parameters.
FUNCTION_COVERAGE_WEIGHT: float = 0.6

PARAMETER_COVERAGE_WEIGHT: float = 0.4

NOTE_MYPY_UNAVAILABLE: str = "mypy not available"

NOTE_TYPES_NEED_SOURCE: str = "Type analysis requires source code"


class MypyRecord(BaseModel):
    """The slice of one mypy JSON record this analyzer reads.

    `record.get("severity", MypySeverity.ERROR)` was a string key and a
    default for the one field the counter needs.

    Attributes:
        severity: What mypy called it, lowercased. Defaults to `error`,
            which is what the chain defaulted to.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    severity: str = Field(default="error")

    @field_validator("severity", mode="before")
    @classmethod
    def _lowercased(cls, value: JsonValue) -> str:
        """Normalise the severity as the lookup did.

        Args:
            value: The severity as mypy wrote it.

        Returns:
            It, lowercased, or `error` when absent.
        """
        text = str(value or "").lower()
        return text or "error"


class MypyFindings(BaseModel):
    """What mypy reported.

    Every measurement is absent until a run sets it. They defaulted to
    zero, so `unavailable` and `failed` published `score: 0.0` beside
    `errors: 0`: the worst score and a clean count at once, for a mypy
    nobody ran. Zero is a reading here, and only a completed run takes
    one.

    Attributes:
        score: The score these findings earn.
        errors: How many errors.
        warnings: How many warnings.
        notes: How many notes; informational, never penalised.
        total_issues: Errors and warnings together.
        issues: The JSON records mypy emitted, already capped.
        files_checked: How many files were passed to it.
        note: Why mypy produced nothing, when it produced nothing.
        error: What went wrong, when something did.
    """

    model_config = ConfigDict(frozen=True)

    score: float | None = Field(default=UNMEASURED)
    errors: int | None = Field(default=UNMEASURED, ge=0)
    warnings: int | None = Field(default=UNMEASURED, ge=0)
    notes: int | None = Field(default=UNMEASURED, ge=0)
    total_issues: int | None = Field(default=UNMEASURED, ge=0)
    issues: list[JsonValue] = Field(default_factory=list)
    files_checked: int | None = Field(default=UNMEASURED, ge=0)
    note: str = Field(default="")
    error: str = Field(default="")

    @classmethod
    def unavailable(cls) -> MypyFindings:
        """The result when mypy is not installed.

        Returns:
            An empty result carrying the reason.
        """
        return cls(note=NOTE_MYPY_UNAVAILABLE)

    @classmethod
    def failed(cls, reason: str) -> MypyFindings:
        """The result when the run itself failed.

        Args:
            reason: What went wrong.

        Returns:
            An empty result carrying the reason.
        """
        return cls(error=reason)

    def as_metrics(self) -> MypyDetails:
        """This result as the report nests it under `mypy_details`.

        Returns:
            The details document. The unavailable and failed cases
            publish the same four keys as before, null, beside their
            reason; a completed run publishes the full set.
        """
        base = MypyDetails(
            score=self.score,
            errors=self.errors,
            warnings=self.warnings,
            notes=self.notes,
        )
        # `with_note` and `with_error` are already on `MetricsDocument`;
        # this spread the flattened dict instead, so the two ways of
        # saying the same thing sat in one file.
        if self.note:
            return base.with_note(self.note)
        if self.error:
            return base.with_error(self.error)
        return base.model_copy(
            update={
                "total_issues": self.total_issues,
                "issues": list(self.issues),
                "files_checked": self.files_checked,
            }
        )


class AnnotationCoverage(BaseModel):
    """How much of a package's surface carries type annotations.

    Attributes:
        total_functions: Functions found.
        annotated_functions: How many are annotated.
        total_parameters: Parameters found.
        annotated_parameters: How many are annotated.
        files_with_errors: Files that could not be parsed.
        files_analyzed: Files that could.
    """

    model_config = ConfigDict(frozen=True)

    total_functions: int = Field(default=0, ge=0)
    annotated_functions: int = Field(default=0, ge=0)
    total_parameters: int = Field(default=0, ge=0)
    annotated_parameters: int = Field(default=0, ge=0)
    files_with_errors: int = Field(default=0, ge=0)
    files_analyzed: int = Field(default=0, ge=0)

    def function_coverage(self) -> float:
        """How many functions are annotated.

        Returns:
            The percentage.
        """
        return percentage(self.annotated_functions, self.total_functions)

    def parameter_coverage(self) -> float:
        """How many parameters are annotated.

        Returns:
            The percentage.
        """
        return percentage(self.annotated_parameters, self.total_parameters)

    def overall_coverage(self) -> float:
        """The weighted coverage the report publishes.

        Functions weigh more than parameters; the two weights were bare
        `0.6` and `0.4` in the expression that combined them.

        Returns:
            The weighted percentage.
        """
        return (
            self.function_coverage() * FUNCTION_COVERAGE_WEIGHT
            + self.parameter_coverage() * PARAMETER_COVERAGE_WEIGHT
        )

    def as_details(self) -> AnnotationDetails:
        """The raw counts, as the report nests them under `ast_details`.

        Returns:
            The counts document.
        """
        return AnnotationDetails(
            total_functions=self.total_functions,
            annotated_functions=self.annotated_functions,
            total_parameters=self.total_parameters,
            annotated_parameters=self.annotated_parameters,
            files_with_errors=self.files_with_errors,
            files_analyzed=self.files_analyzed,
        )

    def as_metrics(self, mypy: MypyFindings, file_count: int) -> AnnotationMetrics:
        """This coverage as the report publishes it.

        Args:
            mypy: What mypy reported for the same files.
            file_count: How many files were analyzed.

        Returns:
            The metrics document.
        """
        return AnnotationMetrics(
            annotation_coverage=round(self.overall_coverage(), REPORTED_PRECISION),
            function_coverage=round(self.function_coverage(), REPORTED_PRECISION),
            parameter_coverage=round(self.parameter_coverage(), REPORTED_PRECISION),
            total_functions=self.total_functions,
            annotated_functions=self.annotated_functions,
            total_parameters=self.total_parameters,
            annotated_parameters=self.annotated_parameters,
            mypy_score=mypy.score,
            mypy_errors=mypy.errors,
            files_analyzed=file_count,
            ast_details=self.as_details(),
            mypy_details=mypy.as_metrics(),
        )

    @staticmethod
    def no_files() -> AnnotationMetrics:
        """Metrics for a package with no Python files.

        Returns:
            The metrics document, complete by vacuity.
        """
        return AnnotationMetrics(
            annotation_coverage=PERFECT_PERCENTAGE,
            total_functions=0,
            annotated_functions=0,
            total_parameters=0,
            annotated_parameters=0,
            mypy_score=PERFECT_PERCENTAGE,
            note=NOTE_NO_PYTHON_FILES,
        )

    @staticmethod
    def not_measurable() -> AnnotationMetrics:
        """Metrics for an artifact whose source is not available.

        Returns:
            The metrics document, every measurement absent.
        """
        return AnnotationMetrics(
            annotation_coverage=UNMEASURED,
            function_coverage=UNMEASURED,
            parameter_coverage=UNMEASURED,
            total_functions=UNMEASURED,
            annotated_functions=UNMEASURED,
            total_parameters=UNMEASURED,
            annotated_parameters=UNMEASURED,
            mypy_score=UNMEASURED,
            wheel_analysis=True,
            note=NOTE_TYPES_NEED_SOURCE,
        )
