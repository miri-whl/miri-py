"""Re-export shim: `findings` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.engine.findings directly.
"""

from miri_framework.engine.findings import NOT_APPLICABLE_TEXT as NOT_APPLICABLE_TEXT
from miri_framework.engine.findings import NOT_ASSESSED_TEXT as NOT_ASSESSED_TEXT
from miri_framework.engine.findings import SKIP_NEEDS_REASON as SKIP_NEEDS_REASON
from miri_framework.engine.findings import CheckOutcome as CheckOutcome
from miri_framework.engine.findings import OutcomeStatus as OutcomeStatus
from miri_framework.engine.findings import ScoreDisposition as ScoreDisposition
from miri_framework.engine.findings import SkipReason as SkipReason
from miri_framework.engine.findings import Violation as Violation
from miri_framework.engine.findings import summarise as summarise
