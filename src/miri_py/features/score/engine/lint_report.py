"""Re-export shim: `lint_report` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.reporting.lint_report directly.
"""

from miri_framework.reporting.lint_report import FULL_PERCENT as FULL_PERCENT
from miri_framework.reporting.lint_report import (
    ConformanceDetail as ConformanceDetail,
)
from miri_framework.reporting.lint_report import HealthDetail as HealthDetail
from miri_framework.reporting.lint_report import LintReport as LintReport
from miri_framework.reporting.lint_report import (
    ReportArtifact as ReportArtifact,
)
from miri_framework.reporting.lint_report import (
    ReportChecklist as ReportChecklist,
)
from miri_framework.reporting.lint_report import (
    ReportComparison as ReportComparison,
)
from miri_framework.reporting.lint_report import ReportLinter as ReportLinter
from miri_framework.reporting.lint_report import ReportModel as ReportModel
from miri_framework.reporting.lint_report import (
    ReportOutcome as ReportOutcome,
)
from miri_framework.reporting.lint_report import ReportScores as ReportScores
from miri_framework.reporting.lint_report import (
    ReportSection as ReportSection,
)
from miri_framework.reporting.lint_report import (
    ReportViolation as ReportViolation,
)
from miri_framework.reporting.lint_report import RunRecord as RunRecord
from miri_framework.reporting.lint_report import (
    SubstanceMetrics as SubstanceMetrics,
)
from miri_framework.reporting.lint_report import WireStatus as WireStatus
