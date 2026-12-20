"""What each analyzer measures, before it is published as metrics.

Thirty-nine dict literals across five analyzers, in ten families of
three or four near-identical variants each — the measured case, the
no-files case, the wheel case and the error case — every one of them
spelling its keys and its placeholder numbers again.

And in every family the caller did the arithmetic the counts exist for:

    total_items = ast_results["total_functions"] + ast_results["total_classes"]
    documented_items = (
        ast_results["documented_functions"] + ast_results["documented_classes"]
    )
    if total_items > 0:
        docstring_coverage = (documented_items / total_items) * 100
    else:
        docstring_coverage = 100.0

Four counts, a sum, a division and a guard, all outside the thing that
owns them, and repeated in the same shape for annotation coverage, the
severity-weighted security score, the complexity bands and PEP 8
compliance.

Each model here carries an `as_metrics()` returning the typed document
its family publishes. It once returned a dict, on the reasoning that
`AnalysisResult.metrics` was the published boundary; it is not one — the
boundary is `MetricsDocument.as_document()`, a layer further out — so
the document now travels intact and a reader reaches a named field.

One module per analyzer; the names are re-exported here so the analyzers
import from one place.
"""

from ....features.analyze.engine.bandit import BanditIssue, BanditOutput
from .common import UNMEASURED, percentage
from .documentation import NOTE_DOCS_NEED_SOURCE, DocstringCoverage
from .security import (
    ASSUMED_AVERAGE_COMPLEXITY,
    ASSUMED_MAX_COMPLEXITY,
    HIGH_SEVERITY_PENALTY,
    LOW_SEVERITY_PENALTY,
    MEDIUM_SEVERITY_PENALTY,
    NOTE_BANDIT_UNAVAILABLE,
    NOTE_COMPLEXITY_NEEDS_SOURCE,
    NOTE_RADON_UNAVAILABLE,
    NOTE_SECURITY_LIMITED,
    TOOL_UNAVAILABLE_SCORE,
    WHEEL_ASSUMED_SECURITY_SCORE,
    BanditFindings,
    ComplexityMeasurement,
    RadonFunction,
)
from .style import (
    FLAKE8_PENALTY_PER_ISSUE_RATIO,
    MAX_REPORTED_FLAKE8_ISSUES,
    MAX_STYLE_ISSUE_PENALTY,
    NOTE_STYLE_NEEDS_SOURCE,
    STYLE_ISSUE_PENALTY_RATIO,
    Flake8Findings,
    Flake8Record,
    Flake8TextIssue,
    FormatterCheck,
    FormatterTool,
    StyleMetrics,
)
from .test_coverage import (
    NOTE_COVERAGE_NEEDS_SOURCE,
    CoverageMetrics,
    CoverageReport,
    CoverageTotals,
)
from .typing_coverage import (
    FUNCTION_COVERAGE_WEIGHT,
    NOTE_MYPY_UNAVAILABLE,
    NOTE_TYPES_NEED_SOURCE,
    PARAMETER_COVERAGE_WEIGHT,
    AnnotationCoverage,
    MypyFindings,
    MypyRecord,
)

__all__ = [
    "ASSUMED_AVERAGE_COMPLEXITY",
    "ASSUMED_MAX_COMPLEXITY",
    "FLAKE8_PENALTY_PER_ISSUE_RATIO",
    "FUNCTION_COVERAGE_WEIGHT",
    "HIGH_SEVERITY_PENALTY",
    "LOW_SEVERITY_PENALTY",
    "MAX_REPORTED_FLAKE8_ISSUES",
    "MAX_STYLE_ISSUE_PENALTY",
    "MEDIUM_SEVERITY_PENALTY",
    "NOTE_BANDIT_UNAVAILABLE",
    "NOTE_COMPLEXITY_NEEDS_SOURCE",
    "NOTE_COVERAGE_NEEDS_SOURCE",
    "NOTE_DOCS_NEED_SOURCE",
    "NOTE_MYPY_UNAVAILABLE",
    "NOTE_RADON_UNAVAILABLE",
    "NOTE_SECURITY_LIMITED",
    "NOTE_STYLE_NEEDS_SOURCE",
    "NOTE_TYPES_NEED_SOURCE",
    "PARAMETER_COVERAGE_WEIGHT",
    "STYLE_ISSUE_PENALTY_RATIO",
    "TOOL_UNAVAILABLE_SCORE",
    "UNMEASURED",
    "WHEEL_ASSUMED_SECURITY_SCORE",
    "AnnotationCoverage",
    "BanditOutput",
    "BanditFindings",
    "BanditIssue",
    "ComplexityMeasurement",
    "CoverageMetrics",
    "CoverageTotals",
    "DocstringCoverage",
    "Flake8Findings",
    "Flake8TextIssue",
    "FormatterCheck",
    "FormatterTool",
    "MypyFindings",
    "StyleMetrics",
    "RadonFunction",
    "Flake8Record",
    "CoverageReport",
    "MypyRecord",
    "percentage",
]
