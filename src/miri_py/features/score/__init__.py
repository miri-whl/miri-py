"""`miri score`: hold a wheel to the standard's checks and report two scores.

The engine is the checks themselves: the registry that loads the
standard's definitions, the rule bindings in `engine/policy/rules/`, the
native implementations, and the conformance receipt. `build --verify` and
`--attest` score through `score_wheel`, and `conformance` runs the check
families: edges `tests/unit/test_layout.py` lists.

The public API: what the front ends, other features and a library caller
may import.
"""

from .engine import get_registry
from .engine.constants import (
    DEFAULT_HEALTH_PROFILE,
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHODS,
    HEALTH_PROFILES,
)
from .engine.lint_report import LintReport
from .engine.receipt import RECEIPT_FILENAME, ConformanceReceipt, content_digest
from .engine.report import build_lint_report
from .engine.runner import LinterCapabilities, run_checks
from .service.execution import ExecutionConsent, ExecutionPlan, plan_execution
from .service.previous_release import discover_previous
from .service.score import score_wheel
from .service.wheel_metadata import ships_agent_metadata

__all__ = [
    "DEFAULT_HEALTH_PROFILE",
    "HEALTH_METHODS",
    "HEALTH_METHOD_WEIGHTED_LINEAR",
    "HEALTH_PROFILES",
    "RECEIPT_FILENAME",
    "ConformanceReceipt",
    "ExecutionConsent",
    "ExecutionPlan",
    "LintReport",
    "LinterCapabilities",
    "build_lint_report",
    "content_digest",
    "discover_previous",
    "get_registry",
    "plan_execution",
    "run_checks",
    "score_wheel",
    "ships_agent_metadata",
]
