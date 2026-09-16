"""Engine constants: scoring thresholds, method names, format files.

Nothing here is family-specific. Family data (expected check counts,
document names, schema filenames) lives in the product configuration
and the product constants — the split follows the package line.
"""

from __future__ import annotations

from typing import Final, TypeAlias

#: Severity name -> violation count, as reports tally it.
SeverityTally: TypeAlias = dict[str, int]

#: Name -> human description, as factories advertise their options.
Descriptions: TypeAlias = dict[str, str]

CHECK_ID_PREFIX: Final[str] = "MIRI-PY-"

EXTENSION_ID_PREFIX: Final[str] = "MIRI-PYX-"

DATA_DIR_NAME: Final[str] = "data"

SCHEMA_FILENAME: Final[str] = "check-v2.json"

PROVENANCE_FILENAME: Final[str] = "PROVENANCE.json"

MUST_FAILURE_SCORE_CAP: Final[int] = 74

PERFECT_THRESHOLD: Final[int] = 100

GOLD_THRESHOLD: Final[int] = 90

SILVER_THRESHOLD: Final[int] = 75

BRONZE_THRESHOLD: Final[int] = 50

HEALTH_METHOD_WEIGHTED_LINEAR: Final[str] = "weighted_linear"

HEALTH_PROFILES: Final[dict[str, dict[str, float]]] = {
    "strict@1": {
        "LOW": 0.5,
        "MINOR": 1.5,
        "MEDIUM": 4.0,
        "HIGH": 10.0,
        "CRITICAL": 25.0,
    },
    "balanced@1": {
        "LOW": 0.2,
        "MINOR": 0.8,
        "MEDIUM": 2.0,
        "HIGH": 5.0,
        "CRITICAL": 10.0,
    },
    "lenient@1": {
        "LOW": 0.1,
        "MINOR": 0.4,
        "MEDIUM": 1.0,
        "HIGH": 2.5,
        "CRITICAL": 5.0,
    },
}

DEFAULT_HEALTH_PROFILE: Final[str] = "balanced@1"

MAX_CONFORMANCE: Final[int] = 100

NO_CONFORMANCE: Final[int] = 0

CHECK_DOCS_BASE_URL: Final[str] = "https://miri-whl.github.io/checks/python/"

CHECKS_SOURCE_TREE: Final[str] = (
    "https://github.com/miri-whl/miri-standard/tree/{sha}/standards/python/checks"
)

CHECK_DOCS_PAGE_SUFFIX: Final[str] = ".html"

HEALTH_METHOD_EXPONENTIAL_DECAY: Final[str] = "exponential_decay"

HEALTH_METHOD_TIERED_PENALTY: Final[str] = "tiered_penalty"

HEALTH_METHOD_RISK_WEIGHTED: Final[str] = "risk_weighted"

HEALTH_METHODS: Final[tuple] = (
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_RISK_WEIGHTED,
)

CONFORMANCE_PROFILE_CORE: Final[str] = "core"

CONFORMANCE_PROFILE_FULL: Final[str] = "full"
