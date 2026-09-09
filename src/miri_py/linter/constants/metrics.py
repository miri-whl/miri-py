"""The metric names analyzers publish and validators read.

This is a wire vocabulary, not a set of incidental strings. An analyzer
writes `{"pep8_compliance": …}` in one module; `QualityAssessmentValidator`
reads `metrics.get("pep8_compliance", 0.0) or 0.0` in another, and feeds
the result into a score weighted at 0.15. Nothing linked the two
spellings — so a rename or a typo on either side would not fail, it would
quietly yield 0.0 and grade the package as though the check had run and
found the worst possible result.

`StrEnum`, so the member value IS the key: no `.value` at the call site,
and members drop straight into dict literals and `metrics.get(...)`.
"""

from __future__ import annotations

from enum import StrEnum


class AnalyzerMetric(StrEnum):
    """A metric key in an analyzer's result payload.

    Grouped by the analyzer that publishes it. Members are added when a
    key is written, not when it is first read — a key nobody publishes is
    a reader waiting to receive its fallback forever.
    """

    # Read across module boundaries by QualityAssessmentValidator. These
    # are the ones where a spelling mismatch reaches a score.
    PEP8_COMPLIANCE = "pep8_compliance"
    LINE_COVERAGE = "line_coverage"
    ANNOTATION_COVERAGE = "annotation_coverage"
    DOCSTRING_COVERAGE = "docstring_coverage"
    COMPLEXITY_SCORE = "complexity_score"
    SECURITY_SCORE = "security_score"
    BANDIT_ISSUES = "bandit_issues"
    VULNERABILITY_COUNT = "vulnerability_count"

    # Style analyzer.
    FLAKE8_SCORE = "flake8_score"
    BLACK_COMPLIANCE = "black_compliance"
    ISORT_COMPLIANCE = "isort_compliance"
    FLAKE8_DETAILS = "flake8_details"
    BLACK_DETAILS = "black_details"
    ISORT_DETAILS = "isort_details"

    # Counts shared by several analyzers.
    TOTAL_FILES = "total_files"
    FILES_WITH_ISSUES = "files_with_issues"
    TOTAL_ISSUES = "total_issues"
    FILES_ANALYZED = "files_analyzed"

    @property
    def is_detail_payload(self) -> bool:
        """Whether this key carries a whole sub-result rather than a number.

        Detail payloads are the raw tool output kept for reporting. They
        are not scores and must never be averaged into one.

        Returns:
            True for the `*_details` keys.
        """
        return self.value.endswith("_details")

    @classmethod
    def scored_metrics(cls) -> frozenset[AnalyzerMetric]:
        """The metrics that reach a weighted score.

        Returns:
            The members `QualityAssessmentValidator` reads. A change here
            without a matching change there is what the guardrail test in
            `tests/unit/linter/analyzers/` exists to catch.
        """
        return frozenset(
            {
                cls.PEP8_COMPLIANCE,
                cls.LINE_COVERAGE,
                cls.ANNOTATION_COVERAGE,
                cls.DOCSTRING_COVERAGE,
                cls.COMPLEXITY_SCORE,
                cls.SECURITY_SCORE,
            }
        )
