"""Re-export shim: `report` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.reporting.report directly.
"""

from miri_framework.reporting.report import (
    DENSITY_PRECISION as DENSITY_PRECISION,
)
from miri_framework.reporting.report import LINTER_NAME as LINTER_NAME
from miri_framework.reporting.report import REPORT_VERSION as REPORT_VERSION
from miri_framework.reporting.report import (
    TARGET_PYTHON_WHEEL as TARGET_PYTHON_WHEEL,
)
from miri_framework.reporting.report import (
    build_lint_report as build_lint_report,
)
from miri_framework.reporting.report import build_report as build_report
from miri_framework.reporting.report import docs_url_for as docs_url_for
from miri_framework.reporting.report import docs_url_of as docs_url_of
