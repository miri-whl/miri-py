"""Vendored MIRI Standard check definitions and their runtime registry.

Vocabulary (per the standard): a requirement in a spec is verified by a
*check* (one YAML per check, `MIRI-PY-NNN`); each failure instance is a
*violation*. Severity and violation units are standard-assigned — this
package only loads them, never defines them.
"""

from miri_framework.config import configure_from_package as _configure

from .findings import CheckOutcome, OutcomeStatus, SkipReason, Violation
from .models import (
    CheckDefinition,
    CheckProvenance,
    CheckStatus,
    Level,
    Severity,
    SeveritySpec,
)
from .registry import CheckRegistry, CheckRegistryError, get_registry
from .scoring import (
    ConformanceScore,
    GradeBand,
    HealthScore,
    TwoScoreResult,
    conformance_score,
    health_score,
    score,
)
from .sections import SectionScore, section_scores

__all__ = [
    "CheckDefinition",
    "CheckOutcome",
    "CheckProvenance",
    "CheckRegistry",
    "CheckRegistryError",
    "CheckStatus",
    "ConformanceScore",
    "GradeBand",
    "HealthScore",
    "Level",
    "OutcomeStatus",
    "SectionScore",
    "Severity",
    "SeveritySpec",
    "SkipReason",
    "TwoScoreResult",
    "Violation",
    "conformance_score",
    "get_registry",
    "health_score",
    "score",
    "section_scores",
]

# Stage B2: the engine is miri_framework, and it refuses to guess where
# family data lives. Importing this package wires it from miri.yaml —
# idempotently — so every existing entry point keeps working.
_configure("miri_py")
