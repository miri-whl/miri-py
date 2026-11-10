"""The reference consumer: MIRI metadata read the way the map specifies.

The producer half of MIRI is checkable by inspecting a wheel. The consumer
half is not — it is checkable only by driving a consumer and watching what
it says. This package is that consumer, kept deliberately small and honest
so the Consumer Conformance profile has something concrete to score.
"""

from .brief import TASK_STEPS, BriefBuilder, StepAction, StepSpec
from .models import (
    Antipattern,
    ConsumptionBrief,
    DocumentState,
    LifecycleFacts,
    QuotedAntipattern,
    ReachRoot,
    ReleaseChanges,
    StepOutcome,
    SymbolFinding,
    TestDouble,
    TestPattern,
)
from .urls import GuardedUrl, UrlDisposition, guard_all
from .vocabulary import (
    Attribution,
    RetrievalMode,
    SkipReason,
    StepStatus,
    SymbolStatus,
    TaskId,
    Vehicle,
)

__all__ = [
    "Antipattern",
    "Attribution",
    "BriefBuilder",
    "ConsumptionBrief",
    "DocumentState",
    "GuardedUrl",
    "LifecycleFacts",
    "QuotedAntipattern",
    "ReachRoot",
    "ReleaseChanges",
    "RetrievalMode",
    "SkipReason",
    "StepAction",
    "StepOutcome",
    "StepSpec",
    "StepStatus",
    "SymbolFinding",
    "SymbolStatus",
    "TASK_STEPS",
    "TaskId",
    "TestDouble",
    "TestPattern",
    "UrlDisposition",
    "Vehicle",
    "guard_all",
]
