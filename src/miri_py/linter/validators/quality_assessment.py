"""SDK quality assessment validation layer.

This validator assesses the overall quality of Python packages including
code quality, documentation, testing, and maintainability metrics.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from ...core.models import AppConfig
from ..analyzers import (
    ComplexityAnalyzer,
    CoverageAnalyzer,
    DocumentationAnalyzer,
    StyleAnalyzer,
    TypeAnalyzer,
)
from ..analyzers.base import AnalysisResult, MetricsT
from ..models.layers import CodeQualityMetrics, QualityAssessmentResult
from ..models.results import PackageInfo
from .base import BaseValidator

logger = logging.getLogger(__name__)


class QualityAssessmentValidator(BaseValidator[QualityAssessmentResult]):
    """Layer 3: SDK quality assessment validation.

    Assesses package quality across multiple dimensions:
    - Code quality (docstrings, type annotations, complexity, PEP 8)
    - Documentation quality (README, API docs, examples)
    - Test coverage and quality
    - Overall maintainability
    """

    def __init__(self, config: AppConfig) -> None:
        """Initialize the quality assessment validator.

        Args:
            config: Validation configuration
        """
        super().__init__(config)

        # Initialize real analyzers
        self.coverage_analyzer = CoverageAnalyzer(config)
        self.style_analyzer = StyleAnalyzer(config)
        self.type_analyzer = TypeAnalyzer(config)
        self.documentation_analyzer = DocumentationAnalyzer(config)
        self.complexity_analyzer = ComplexityAnalyzer(config)

        self.logger.info("Quality assessment validator initialized with real analyzers")

    def validate(
        self, package_path: Path, package_info: PackageInfo
    ) -> QualityAssessmentResult:
        """Validate SDK quality metrics.

        Args:
            package_path: Path to package file or directory
            package_info: Package information

        Returns:
            Quality assessment validation results
        """
        self.logger.info(f"Assessing quality for {package_info.name}")

        # Run real analysis tools
        self.logger.info("Running coverage analysis...")
        coverage_result = self.coverage_analyzer.analyze(package_path)

        self.logger.info("Running style analysis...")
        style_result = self.style_analyzer.analyze(package_path)

        self.logger.info("Running type analysis...")
        type_result = self.type_analyzer.analyze(package_path)

        self.logger.info("Running documentation analysis...")
        docs_result = self.documentation_analyzer.analyze(package_path)

        self.logger.info("Running complexity analysis...")
        complexity_result = self.complexity_analyzer.analyze(package_path)

        # Metric names come from `AnalyzerMetric`, not from a string
        # retyped here. The producer writes these keys in
        # `linter/analyzers/`; a rename or typo on either side used to
        # yield the fallback silently, and the fallback is 0.0 — so a
        # spelling mismatch graded the package as though the check had
        # run and found the worst possible result. Five reads, five
        # chances, none of them loud.
        test_coverage = _measured(coverage_result, lambda m: m.line_coverage)
        pep8_compliance = _measured(style_result, lambda m: m.pep8_compliance)
        type_annotation_coverage = _measured(
            type_result, lambda m: m.annotation_coverage
        )
        docstring_coverage = _measured(docs_result, lambda m: m.docstring_coverage)
        complexity_score = _measured(complexity_result, lambda m: m.complexity_score)

        # Create code quality metrics with REAL values
        code_quality = CodeQualityMetrics(
            docstring_coverage=docstring_coverage,  # ✅ REAL
            type_annotation_coverage=type_annotation_coverage,  # ✅ REAL
            complexity_score=complexity_score,  # ✅ REAL
            pep8_compliance=pep8_compliance,  # ✅ REAL
            test_coverage=test_coverage,  # ✅ REAL
        )

        # Calculate documentation quality (basic implementation for now)
        documentation_quality = docstring_coverage  # Use docstring coverage as proxy

        result = QualityAssessmentResult(
            is_valid=True,
            score=0.0,
            code_quality=code_quality,
            documentation_quality=documentation_quality,
            # `readme_quality=80.0` and `example_code_quality=70.0`
            # were literals under TODOs and were published as though
            # measured. Left unset, so absent says "not measured".
        )

        # Calculate overall score
        result.score = result.overall_quality_score

        self.logger.info(f"Quality assessment complete. Score: {result.score:.1f}/100")
        self.logger.info(f"  - Test Coverage: {test_coverage:.1f}%")
        self.logger.info(f"  - PEP 8 Compliance: {pep8_compliance:.1f}%")
        self.logger.info(f"  - Type Annotations: {type_annotation_coverage:.1f}%")
        self.logger.info(f"  - Docstring Coverage: {docstring_coverage:.1f}%")

        return result


def _measured(
    result: AnalysisResult[MetricsT] | None,
    read: Callable[[MetricsT], float | None],
) -> float:
    """One analyzer measurement, or zero when the analyzer produced none.

    The read used to be `result.metrics.get(metric, 0.0)` against a
    `dict[str, Any]`, with `AnalyzerMetric` naming the key. That is a
    lookup which cannot fail loudly: a key the analyzer stopped
    publishing, or a renamed field, yields the fallback — and the
    fallback is 0.0, which grades the package as though the check had
    run and found the worst possible result. Five reads, five chances,
    none of them loud.

    `result.metrics` is now the analyzer's own document, so the caller
    passes a function that reaches a declared field. A field that is
    renamed or removed is a type error, not a zero.

    The `or 0.0` coercion is preserved rather than corrected: it turns a
    `None` from an unavailable tool into a zero, and `pep8_compliance`
    carries 0.15 of the quality score — so distinguishing "not measured"
    from "measured zero" moves every score and is a decision, not a
    cleanup.

    Args:
        result: The analyzer's result object.
        read: Reaches the measurement on that analyzer's document.

    Returns:
        The value, or 0.0 when the analyzer failed or omitted it.
    """
    if result is None or result.metrics is None:
        return 0.0
    if not result.produced_metrics():
        return 0.0
    return float(read(result.metrics) or 0.0)
