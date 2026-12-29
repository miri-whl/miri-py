"""The two-score engine: Conformance and Health.

Two numbers answering two different questions, per the accepted scoring-model
proposal and the maintainers' response:

- **Conformance** ("does it conform, and how completely?"): the checklist's
  additive model, unchanged — sum of the weights of passing checks; any failing
  MUST check makes the wheel non-conforming with the reported score capped at
  74; conditional checks whose trigger is absent score full weight; checks
  skipped for other reasons forfeit their weight (reported).
- **Health** ("how bad is what's wrong?"): baseline weighted-linear deduction
  over graded violations, ``max(0, 100 − Σ(weight(severity) × count))``, with
  standard-assigned severities and a versioned named profile. No naked
  scores: a health score always carries its method and profile.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..constants import DEFAULT_HEALTH_PROFILE, HEALTH_METHOD_WEIGHTED_LINEAR
from ..engine.findings import CheckOutcome
from ..engine.models import CheckProvenance
from ..engine.registry import CheckRegistry

__all__ = [
    "ConformanceScore",
    "GradeBand",
    "Verdict",
    "HealthScore",
    "SectionScore",
    "TwoScoreResult",
    "conformance_score",
    "health_score",
    "score",
    "section_scores",
]

# Re-exported, not re-implemented. `section_scores` moved to `sections`
# when this file crossed the 700-line cap; every caller and test already
# imports it from here, and a split is not a reason to break a dotted
# path. `ruff` strips an unused import, so the names are listed in
# `__all__` below rather than left to look accidental.
from ..sections import SectionScore, section_scores

# The two scores live in their own modules since this file reached the
# 700-line cap: `conformance` and `health`. Every name stays importable
# from here, the path every caller and the `linter/scoring/` shim use.
from .conformance import ConformanceScore as ConformanceScore
from .conformance import GradeBand as GradeBand
from .conformance import Verdict as Verdict
from .conformance import conformance_score as conformance_score
from .health import CUBE as CUBE
from .health import DEFAULT_ANNEX as DEFAULT_ANNEX
from .health import DEFAULT_CAPS as DEFAULT_CAPS
from .health import MAX_HEALTH as MAX_HEALTH
from .health import SQUARE as SQUARE
from .health import AnnexParameters as AnnexParameters
from .health import ExponentialDecayParameters as ExponentialDecayParameters
from .health import HealthScore as HealthScore
from .health import RiskWeightedParameters as RiskWeightedParameters
from .health import TieredPenaltyParameters as TieredPenaltyParameters
from .health import health_score as health_score


class TwoScoreResult(BaseModel):
    """Both scores plus the provenance a conforming report must declare.

    Attributes:
        conformance: The checklist's additive result.
        health: The severity-graded result with its scoring declaration.
        checklist_version: Checklist version the wheel was scored against.
        checks_commit_sha: Pinned upstream commit of the consumed checks.
    """

    model_config = ConfigDict(frozen=True)

    conformance: ConformanceScore
    health: HealthScore
    checklist_version: str
    checks_commit_sha: str

    @classmethod
    def from_scores(
        cls,
        conformance: ConformanceScore,
        health: HealthScore,
        provenance: CheckProvenance,
    ) -> TwoScoreResult:
        """Both scores, with where the checks they judge came from.

        Args:
            conformance: The checklist's additive result.
            health: The severity-graded result.
            provenance: The registry's record of its definitions.

        Returns:
            The result.
        """
        return cls(
            conformance=conformance,
            health=health,
            checklist_version=provenance.checklist_version,
            checks_commit_sha=provenance.commit_sha,
        )


def score(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str = HEALTH_METHOD_WEIGHTED_LINEAR,
) -> TwoScoreResult:
    """Compute both scores with the provenance a conforming report declares.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and their provenance.
        profile: The health profile to score under.
        method: The declared health method (baseline by default).

    Returns:
        Both scores plus checklist version and pinned commit.
    """
    return TwoScoreResult.from_scores(
        conformance_score(outcomes, registry),
        health_score(outcomes, profile, method),
        registry.provenance,
    )
