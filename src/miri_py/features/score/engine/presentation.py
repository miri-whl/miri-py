"""Re-export shim: `presentation` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.reporting.presentation directly.
"""

from miri_framework.reporting.presentation import NO_THRESHOLD as NO_THRESHOLD
from miri_framework.reporting.presentation import (
    CategoryTable as CategoryTable,
)
from miri_framework.reporting.presentation import CheckRow as CheckRow
from miri_framework.reporting.presentation import (
    EnvironmentalSkip as EnvironmentalSkip,
)
from miri_framework.reporting.presentation import FailureCard as FailureCard
from miri_framework.reporting.presentation import FirstMove as FirstMove
from miri_framework.reporting.presentation import (
    FirstMoveGroup as FirstMoveGroup,
)
from miri_framework.reporting.presentation import (
    PresentationModel as PresentationModel,
)
from miri_framework.reporting.presentation import SectionBar as SectionBar
from miri_framework.reporting.presentation import SectionTier as SectionTier
from miri_framework.reporting.presentation import SkipSummary as SkipSummary
from miri_framework.reporting.presentation import (
    SubstanceBar as SubstanceBar,
)
