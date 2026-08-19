"""Constants for the vendored MIRI Standard check definitions."""

from typing import Final

# Invariants defined by the upstream checklist (linter-checklist.md).
EXPECTED_ACTIVE_CHECKS: Final[int] = 40
EXPECTED_TOTAL_WEIGHT: Final[int] = 100

# Stable ID namespaces (check-v1.json id pattern).
CHECK_ID_PREFIX: Final[str] = "MIRI-PY-"
EXTENSION_ID_PREFIX: Final[str] = "MIRI-PYX-"

# Vendored data layout (relative to the miri_py.linter.checks package).
DATA_DIR_NAME: Final[str] = "data"
SCHEMA_FILENAME: Final[str] = "check-v1.json"
PROVENANCE_FILENAME: Final[str] = "PROVENANCE.json"

# Conformance-score semantics from the checklist.
MUST_FAILURE_SCORE_CAP: Final[int] = 74
GOLD_THRESHOLD: Final[int] = 90
SILVER_THRESHOLD: Final[int] = 75
BRONZE_THRESHOLD: Final[int] = 50

# Health-score baseline method identifier ("no naked scores": every reported
# health score declares its method and profile).
HEALTH_METHOD_WEIGHTED_LINEAR: Final[str] = "weighted_linear"

# Versioned severity-weight profiles for the baseline health method. Changing
# a profile's weights is a NEW profile version — existing versions are frozen.
# Weights per severity name LOW/MINOR/MEDIUM/HIGH/CRITICAL, seeded from the
# linter's pre-existing scoring presets.
HEALTH_PROFILES: Final[dict] = {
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
