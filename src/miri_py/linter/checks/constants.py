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

# METADATA (Core Metadata) header field names.
HEADER_METADATA_VERSION: Final[str] = "Metadata-Version"
HEADER_NAME: Final[str] = "Name"
HEADER_VERSION: Final[str] = "Version"
CORE_METADATA_MAJOR_PREFIX: Final[str] = "2."

# Required .dist-info member basenames (PEP 427).
FILE_METADATA: Final[str] = "METADATA"
FILE_WHEEL: Final[str] = "WHEEL"
FILE_RECORD: Final[str] = "RECORD"
REQUIRED_DIST_INFO_FILES: Final[tuple] = (FILE_METADATA, FILE_WHEEL, FILE_RECORD)

# agent-metadata document basenames and their vendored schema files.
FILE_SDK_MANIFEST: Final[str] = "sdk-manifest.json"
FILE_USAGE_PATTERNS: Final[str] = "usage-patterns.json"
FILE_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
FILE_API_GRAPH: Final[str] = "api-graph.json"
FILE_EXT_JSON: Final[str] = ".json"
SCHEMA_SDK_MANIFEST: Final[str] = "sdk-manifest-v1.json"
SCHEMA_USAGE_PATTERNS: Final[str] = "usage-patterns-v1.json"
SCHEMA_MIGRATION_GUIDE: Final[str] = "migration-guide-v1.json"
SCHEMA_API_GRAPH: Final[str] = "api-graph-v1.json"

# Metadata document field names.
FIELD_SDK_VERSION: Final[str] = "sdk_version"

# Check IDs referenced by name in runner logic.
CHECK_ID_MIGRATION_GUIDE: Final[str] = "MIRI-PY-009"

# bindings.yaml document key.
KEY_BINDINGS: Final[str] = "bindings"
