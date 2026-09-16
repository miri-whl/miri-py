"""Re-export shim: `chrome_pdf` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.reporting.chrome_pdf directly.
"""

from miri_framework.reporting.chrome_pdf import (
    CHROME_ENV_OVERRIDE as CHROME_ENV_OVERRIDE,
)
from miri_framework.reporting.chrome_pdf import (
    ChromeNotFoundError as ChromeNotFoundError,
)
from miri_framework.reporting.chrome_pdf import find_chrome as find_chrome
from miri_framework.reporting.chrome_pdf import (
    render_html_to_pdf as render_html_to_pdf,
)
