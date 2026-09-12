"""The metrics documents the analyzers publish.

`AnalysisResult.metrics` is a dict, so every family built one as a
literal — three or four times each, once per variant, retyping the key
names every time. Thirty-nine of those. A key misspelled in one variant
and not another silently changes what a consumer reads.

The field names are the keys now, declared once per document. These
tests pin the published key set of every variant, because that set is a
consumed contract and the models are free to grow fields that no
variant should publish.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.findings import (
    AnnotationCoverage,
    BanditFindings,
    ComplexityMeasurement,
    CoverageMetrics,
    DocstringCoverage,
    Flake8Findings,
    FormatterCheck,
    FormatterTool,
    MypyFindings,
    StyleMetrics,
)
from miri_py.linter.analyzers.findings.documents import MetricsDocument


class TestVariantsKeepTheirOwnKeySets:
    """Each variant publishes what it always published.

    `exclude_unset` is what makes this work: a field set to None is
    published as null — the "not measured" signal — and a field never
    touched is omitted entirely.
    """

    def test_docstring_variants(self) -> None:
        """Measured, no-files and wheel each keep their shape."""
        measured = (
            DocstringCoverage(
                total_functions=8, documented_functions=6, files_analyzed=4
            )
            .as_metrics()
            .as_document()
        )

        assert set(measured) == {
            "docstring_coverage",
            "total_functions",
            "documented_functions",
            "total_classes",
            "documented_classes",
            "files_analyzed",
        }
        assert "note" not in measured
        assert set(DocstringCoverage.no_files().as_document()) == {
            "docstring_coverage",
            "total_functions",
            "documented_functions",
            "total_classes",
            "documented_classes",
            "note",
        }
        assert "wheel_analysis" in DocstringCoverage.not_measurable().as_document()

    def test_annotation_variants(self) -> None:
        """The measured document nests both details payloads."""
        measured = (
            AnnotationCoverage(total_functions=1)
            .as_metrics(MypyFindings(), file_count=1)
            .as_document()
        )

        assert "ast_details" in measured
        assert "mypy_details" in measured
        assert "note" not in measured
        assert "note" in AnnotationCoverage.no_files().as_document()

    def test_security_variants(self) -> None:
        """The two count keys are the same number."""
        measured = BanditFindings(issues=[]).as_metrics().as_document()

        assert measured["vulnerability_count"] == measured["total_vulnerabilities"]
        assert "bandit_details" in measured
        assert "note" in BanditFindings.no_files().as_document()
        assert BanditFindings.not_measurable().as_document()["wheel_analysis"] is True

    def test_complexity_variants(self) -> None:
        """maintainability_index repeats complexity_score."""
        measured = (
            ComplexityMeasurement(average_complexity=3.0).as_metrics().as_document()
        )

        assert measured["complexity_score"] == measured["maintainability_index"]
        assert "note" in ComplexityMeasurement.tool_unavailable().as_document()
        assert (
            ComplexityMeasurement.not_measurable().as_document()["complexity_score"]
            is None
        )

    def test_coverage_variants(self) -> None:
        """Four shapes, each with its own distinguishing key."""
        assert "files_analyzed" not in CoverageMetrics.no_tests().as_document()
        assert "analysis_error" in CoverageMetrics.run_failed(2, "boom").as_document()
        assert "analysis_failed" in CoverageMetrics.produced_no_report(2).as_document()
        assert CoverageMetrics.not_measurable().as_document()["has_tests"] is False

    def test_style_variants(self) -> None:
        """The no-files and wheel documents."""
        assert "note" in StyleMetrics.no_files().as_document()
        assert StyleMetrics.not_measurable().as_document()["pep8_compliance"] is None

    def test_mypy_variants(self) -> None:
        """Three shapes, sharing four counts."""
        counts = {"score", "errors", "warnings", "notes"}

        assert set(MypyFindings.unavailable().as_metrics().as_document()) == counts | {
            "note"
        }
        assert set(MypyFindings.failed("x").as_metrics().as_document()) == counts | {
            "error"
        }
        assert set(MypyFindings().as_metrics().as_document()) == counts | {
            "total_issues",
            "issues",
            "files_checked",
        }

    @pytest.mark.parametrize("tool", list(FormatterTool))
    def test_formatter_variants(self, tool: FormatterTool) -> None:
        """The unavailable case carries its reason.

        Converting these to models dropped this `note` once, because the
        document did not declare the field and pydantic discarded the
        argument in silence.
        """
        unavailable = FormatterCheck.unavailable(tool).as_details().as_document()

        assert unavailable == {
            "compliance": None,
            "note": f"{tool.value} not available",
        }

    def test_flake8_details(self) -> None:
        """The error key appears only on a failed run."""
        assert "error" not in Flake8Findings(file_count=1).as_details().as_document()
        assert "error" in Flake8Findings(error="boom").as_details().as_document()


class TestUnmeasuredIsNull:
    """`None` means not measured, and must survive to the JSON."""

    def test_a_set_none_is_published(self) -> None:
        """It is the signal, so it cannot be dropped."""
        wheel = DocstringCoverage.not_measurable().as_document()

        assert "docstring_coverage" in wheel
        assert wheel["docstring_coverage"] is None

    def test_an_untouched_field_is_omitted(self) -> None:
        """Which is how one model serves four different key sets."""
        assert "files_analyzed" not in DocstringCoverage.no_files().as_document()


class TestDocumentBase:
    """What every document shares."""

    def test_the_base_declares_no_fields(self) -> None:
        """Base fields serialise first, and these publish last.

        Declaring `note` on the base put it at the front of every
        document and changed the published key order.
        """
        assert MetricsDocument.model_fields == {}

    def test_trailing_keys_come_last(self) -> None:
        """`note` and `wheel_analysis` close the document."""
        keys = list(DocstringCoverage.not_measurable().as_document())

        assert keys[-2:] == ["wheel_analysis", "note"]
