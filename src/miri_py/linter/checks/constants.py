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
