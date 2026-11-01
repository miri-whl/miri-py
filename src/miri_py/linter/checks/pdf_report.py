"""Re-export shim: `pdf_report` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.reporting.pdf_report directly.
"""

from miri_framework.reporting.pdf_report import ASSETS_DIR as ASSETS_DIR
from miri_framework.reporting.pdf_report import BAR_PRECISION as BAR_PRECISION
from miri_framework.reporting.pdf_report import (
    GENERATE_COMMAND as GENERATE_COMMAND,
)
from miri_framework.reporting.pdf_report import (
    PDF_UNAVAILABLE_HINT as PDF_UNAVAILABLE_HINT,
)
from miri_framework.reporting.pdf_report import TEMPLATE_DIR as TEMPLATE_DIR
from miri_framework.reporting.pdf_report import TEMPLATE_NAME as TEMPLATE_NAME
from miri_framework.reporting.pdf_report import (
    TEMPLATE_PACKAGE as TEMPLATE_PACKAGE,
)
from miri_framework.reporting.pdf_report import (
    PdfRenderError as PdfRenderError,
)
from miri_framework.reporting.pdf_report import render_html as render_html
from miri_framework.reporting.pdf_report import render_pdf as render_pdf
