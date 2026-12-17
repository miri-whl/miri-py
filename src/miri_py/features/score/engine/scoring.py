"""Re-export shim: `scoring` moved to miri_framework (Stage B2).

Existing dotted paths keep working; new code imports from
miri_framework.scoring directly.
"""

from miri_framework.scoring import CUBE as CUBE
from miri_framework.scoring import DEFAULT_ANNEX as DEFAULT_ANNEX
from miri_framework.scoring import DEFAULT_CAPS as DEFAULT_CAPS
from miri_framework.scoring import MAX_HEALTH as MAX_HEALTH
from miri_framework.scoring import SQUARE as SQUARE
from miri_framework.scoring import AnnexParameters as AnnexParameters
from miri_framework.scoring import ConformanceScore as ConformanceScore
from miri_framework.scoring import (
    ExponentialDecayParameters as ExponentialDecayParameters,
)
from miri_framework.scoring import GradeBand as GradeBand
from miri_framework.scoring import HealthScore as HealthScore
from miri_framework.scoring import RiskWeightedParameters as RiskWeightedParameters
from miri_framework.scoring import TieredPenaltyParameters as TieredPenaltyParameters
from miri_framework.scoring import TwoScoreResult as TwoScoreResult
from miri_framework.scoring import Verdict as Verdict
from miri_framework.scoring import conformance_score as conformance_score
from miri_framework.scoring import health_score as health_score
from miri_framework.scoring import score as score
