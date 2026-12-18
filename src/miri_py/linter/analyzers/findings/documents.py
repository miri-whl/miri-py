"""The metrics documents the analyzers publish.

`AnalysisResult.metrics` is a `dict`, so every family ended up building
one as a literal — three or four times each, once per variant, with the
key names retyped every time. Thirty-nine of those literals across five
analyzers. A key misspelled in one variant and not another is a silent
change to what a consumer reads, and nothing catches it.

Each document is a model here. The field names *are* the keys, declared
once, so a typo is a `TypeError` at the call rather than a quietly
different document.

The variants publish different key sets — the measured case carries
`files_analyzed` and no `note`, the no-files case the reverse, the wheel
case every key with a null — so `as_document` dumps with
`exclude_unset=True`: a field explicitly set to None is published as
null, and a field never touched is omitted. That reproduces each
variant's shape exactly.

`| None` is deliberate here and means one thing: *not measured*.
Distinguishing that from a measured zero is the whole point — a wheel
has no source to read, and reporting `0` there would say the package
scored zero rather than that nothing was looked at.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, JsonValue

# One `BanditIssue`, not two. See the note on the model itself.
from ....core.json_types import JsonObject
from ....features.analyze.engine.bandit import BanditIssue

# What a package scores when its security was never measured. Was a
# bare 95.0 written twice at the one consumer.
ASSUMED_SECURE_SCORE: float = 95.0


class MetricsDocument(BaseModel):
    """One analyzer's published metrics.

    Carries behaviour only: pydantic serialises base fields first, and
    `wheel_analysis` / `note` / `error` are published *last* in every
    variant. Each document declares its own, in the order it publishes
    them.
    """

    model_config = ConfigDict(frozen=True)

    def as_document(self) -> JsonObject:
        """This document as the report publishes it.

        Returns:
            The metrics, carrying only the keys this variant sets.
        """
        return self.model_dump(mode="json", exclude_unset=True)

    def with_note(self, note: str) -> Self:
        """A copy carrying the reason it measured nothing.

        Three callers dumped the document first and then poked
        `details["note"]` and `details["error"]` back into the result —
        against a model that declares both fields. `exclude_unset` is
        what keeps an unset key absent, and it cannot be replaced with
        `exclude_none`: `FormatterDetails` publishes `compliance: null`
        on purpose, to say "present but unmeasurable" rather than let a
        zero read as a measurement.

        Args:
            note: Why nothing was measured, or "" when something was.

        Returns:
            This document with the note set, or itself unchanged when
            there is no note — so the key stays absent.
        """
        return self if not note else self.model_copy(update={"note": note})

    def with_error(self, error: str) -> Self:
        """A copy carrying what went wrong.

        Args:
            error: What went wrong, or "" when nothing did.

        Returns:
            This document with the error set, or itself unchanged.
        """
        return self if not error else self.model_copy(update={"error": error})


class DocstringMetrics(MetricsDocument):
    """What the documentation analyzer publishes.

    Attributes:
        docstring_coverage: Documented share of the public surface.
        total_functions: Public functions found.
        documented_functions: How many carry a docstring.
        total_classes: Classes found.
        documented_classes: How many carry a docstring.
        files_analyzed: How many files were read.
    """

    docstring_coverage: float | None = None
    total_functions: int | None = None
    documented_functions: int | None = None
    total_classes: int | None = None
    documented_classes: int | None = None
    files_analyzed: int | None = None

    wheel_analysis: bool | None = None
    note: str | None = None


class AnnotationMetrics(MetricsDocument):
    """What the type analyzer publishes.

    Attributes:
        annotation_coverage: The weighted overall figure.
        function_coverage: Annotated share of functions.
        parameter_coverage: Annotated share of parameters.
        total_functions: Functions found.
        annotated_functions: How many are annotated.
        total_parameters: Parameters found.
        annotated_parameters: How many are annotated.
        mypy_score: What mypy's findings earned.
        mypy_errors: How many errors mypy reported.
        files_analyzed: How many files were read.
        ast_details: The raw counts.
        mypy_details: What mypy reported.
    """

    annotation_coverage: float | None = None
    function_coverage: float | None = None
    parameter_coverage: float | None = None
    total_functions: int | None = None
    annotated_functions: int | None = None
    total_parameters: int | None = None
    annotated_parameters: int | None = None
    mypy_score: float | None = None
    mypy_errors: int | None = None
    files_analyzed: int | None = None
    ast_details: AnnotationDetails | None = None
    mypy_details: MypyDetails | None = None

    wheel_analysis: bool | None = None
    note: str | None = None


class AnnotationDetails(MetricsDocument):
    """What the report nests under `ast_details`.

    Attributes:
        total_functions: Functions found.
        annotated_functions: How many are annotated.
        total_parameters: Parameters found.
        annotated_parameters: How many are annotated.
        files_with_errors: Files that could not be parsed.
        files_analyzed: Files that could.
    """

    total_functions: int | None = None
    annotated_functions: int | None = None
    total_parameters: int | None = None
    annotated_parameters: int | None = None
    files_with_errors: int | None = None
    files_analyzed: int | None = None


class MypyDetails(MetricsDocument):
    """What the report nests under `mypy_details`.

    Attributes:
        score: What the findings earned.
        errors: How many errors.
        warnings: How many warnings.
        notes: How many notes.
        total_issues: Errors and warnings together.
        issues: mypy's own records.
        files_checked: How many files were passed to it.
    """

    score: float | None = None
    errors: int | None = None
    warnings: int | None = None
    notes: int | None = None
    total_issues: int | None = None
    issues: list[JsonValue] | None = None
    files_checked: int | None = None

    note: str | None = None
    error: str | None = None


class SecurityMetrics(MetricsDocument):
    """What the security analyzer publishes.

    Attributes:
        security_score: What the findings earned.
        vulnerability_count: How many findings.
        total_vulnerabilities: The same number, under the other name
            consumers read.
        bandit_issues: The findings themselves.
        bandit_details: What bandit reported.
    """

    security_score: float | None = None
    vulnerability_count: int | None = None
    total_vulnerabilities: int | None = None
    bandit_issues: list[JsonValue] | None = None
    bandit_details: BanditDetails | None = None

    wheel_analysis: bool | None = None
    note: str | None = None

    def score(self) -> float:
        """What the findings earned, or the unmeasured default.

        `| None` here means *not measured* — a wheel has no source to
        scan — which is not the same as scoring zero. The three
        defaults below were spelled out at the one consumer that reads
        this document.

        Returns:
            The score, or `ASSUMED_SECURE_SCORE` when nothing was
            measured.
        """
        return (
            self.security_score
            if self.security_score is not None
            else ASSUMED_SECURE_SCORE
        )

    def vulnerabilities(self) -> int | None:
        """How many findings there were, when anyone looked.

        `or 0` stood here, so "nobody scanned this" and "scanned, found
        nothing" were the same answer, and the docstring said so without
        anyone reading what it meant. `score()` directly above is
        careful about the same distinction on the same document.

        Absent rather than zero, because no default is honest for a
        count: zero is itself a measurement.

        Returns:
            The count, or None when nothing was measured.
        """
        return self.vulnerability_count

    def issues(self) -> list[BanditIssue]:
        """The findings themselves, as models.

        The published document carries them as raw JSON — that is what
        the report writes — so this is the parse point for a consumer
        that wants them typed.

        Returns:
            The findings, skipping any entry that is not an object.
        """
        return [
            BanditIssue.model_validate(entry)
            for entry in self.bandit_issues or []
            if isinstance(entry, dict)
        ]


class BanditDetails(MetricsDocument):
    """What the report nests under `bandit_details`.

    Attributes:
        issues_count: How many findings.
        high_severity: How many at high severity.
        medium_severity: How many at medium.
        low_severity: How many at low.
        issues: The findings themselves.
    """

    issues_count: int | None = None
    high_severity: int | None = None
    medium_severity: int | None = None
    low_severity: int | None = None
    issues: list[JsonValue] | None = None

    note: str | None = None
    error: str | None = None


class ComplexityMetrics(MetricsDocument):
    """What the complexity analyzer publishes.

    Attributes:
        complexity_score: What the measurement earned.
        maintainability_index: The same figure; the comment beside it
            said "Use same score for now".
        average_complexity: Mean across the functions measured.
        max_complexity: The worst single function.
        functions_analyzed: How many were measured.
    """

    complexity_score: float | None = None
    maintainability_index: float | None = None
    average_complexity: float | None = None
    max_complexity: float | None = None
    functions_analyzed: int | None = None

    wheel_analysis: bool | None = None
    note: str | None = None


class CoverageDocument(MetricsDocument):
    """What the coverage analyzer publishes.

    Attributes:
        line_coverage: Percentage of statements executed.
        branch_coverage: coverage.py's display figure for the same.
        total_lines: Statements measured.
        covered_lines: Statements executed.
        missing_lines: Statements not executed.
        has_tests: Whether any tests were found to run.
        test_files_found: How many test paths were found.
        files_analyzed: How many files the report covered.
        analysis_failed: Set when a run finished without a report.
        analysis_error: Set when a run raised.
    """

    line_coverage: float | None = None
    branch_coverage: float | None = None
    total_lines: int | None = None
    covered_lines: int | None = None
    missing_lines: int | None = None
    has_tests: bool | None = None
    test_files_found: int | None = None
    files_analyzed: int | None = None
    analysis_failed: bool | None = None
    analysis_error: str | None = None
    wheel_analysis: bool | None = None
    note: str | None = None

    def that_errored(self, reason: str) -> CoverageDocument:
        """This run, marked as having raised.

        `model_copy(update=...)` marks the field as set, which is what
        `exclude_unset` publishes on. Passing `analysis_error=None` to
        the constructor instead would mark it set as well, and publish
        `analysis_error: null` on runs that did not error — so the two
        outcomes have to be stated separately rather than by one
        constructor taking both as optionals.

        Args:
            reason: What went wrong.

        Returns:
            A copy carrying `analysis_error` and nothing else new.
        """
        return self.model_copy(update={"analysis_error": reason})

    def that_produced_no_report(self) -> CoverageDocument:
        """This run, marked as having finished without a usable report.

        Returns:
            A copy carrying `analysis_failed` and nothing else new.
        """
        return self.model_copy(update={"analysis_failed": True})


class StyleDocument(MetricsDocument):
    """What the style analyzer publishes.

    Attributes:
        pep8_compliance: The overall figure.
        total_files: How many files were checked.
        files_with_issues: How many carry a flake8 finding.
        total_issues: How many findings in all.
        flake8_score: What flake8's findings earned.
        black_compliance: Black's verdict.
        isort_compliance: isort's verdict.
        flake8_details: What flake8 reported.
        black_details: What black reported.
        isort_details: What isort reported.
    """

    pep8_compliance: float | None = None
    total_files: int | None = None
    files_with_issues: int | None = None
    total_issues: int | None = None
    flake8_score: float | None = None
    black_compliance: float | None = None
    isort_compliance: float | None = None
    flake8_details: Flake8Details | None = None
    black_details: FormatterDetails | None = None
    isort_details: FormatterDetails | None = None

    wheel_analysis: bool | None = None
    note: str | None = None


class Flake8Details(MetricsDocument):
    """What the report nests under `flake8_details`.

    Attributes:
        score: What the findings earned.
        total_issues: How many findings.
        files_with_issues: How many files carry one.
        issues: The findings themselves.
    """

    score: float | None = None
    total_issues: int | None = None
    files_with_issues: int | None = None
    issues: list[JsonValue] | None = None

    note: str | None = None
    error: str | None = None


class FormatterDetails(MetricsDocument):
    """What the report nests under `black_details` / `isort_details`.

    The two formatters name their non-compliant count differently, so
    both keys are declared and each tool sets only its own.

    Attributes:
        compliance: The formatter's verdict.
        files_needing_format: Black's non-compliant count.
        files_needing_sort: isort's non-compliant count.
        total_files: How many files were checked.
        diff_output: What the formatter would change.
        note: Why it did not run, when it did not.
    """

    compliance: float | None = None
    files_needing_format: int | None = None
    files_needing_sort: int | None = None
    total_files: int | None = None
    diff_output: str | None = None
    note: str | None = None

    @classmethod
    def counting(
        cls,
        count_key: str,
        count: int,
        *,
        compliance: float | None,
        total_files: int,
        diff: str | None = None,
    ) -> FormatterDetails:
        """One formatter's result, under the count key that tool uses.

        `black` reports `files_needing_format` and `isort` reports
        `files_needing_sort`, so the caller built a dict literal keyed
        by `FormatterTool.count_key` — the one formatter result that
        could not be a model, because the field name varies with the
        tool. The name is still data, but it lands on a declared field
        here, and a test asserts every tool's `count_key` is one.

        `diff` is passed only when there is one: `exclude_unset` decides
        whether `diff_output` is published, so setting it to None would
        publish a null rather than omit the key.

        Args:
            count_key: The field this tool reports its count under.
            count: How many files the tool would change.
            compliance: The tool's compliance percentage, or None when
                it could not run.
            total_files: How many files were considered.
            diff: The diff the tool produced, when it produced one.

        Returns:
            The details document, carrying only this tool's count.
        """
        counted: dict[str, int] = {count_key: count}
        if diff is None:
            return cls(compliance=compliance, total_files=total_files, **counted)
        return cls(
            compliance=compliance,
            total_files=total_files,
            diff_output=diff,
            **counted,
        )
