"""Constants for the vendored MIRI Standard check definitions."""

from enum import StrEnum
from typing import Final

from ...constants.files import DistInfoFile
from ...core.generation.lifecycle import SupportStatus

# Invariants defined by the upstream checklist (linter-checklist.md).
EXPECTED_ACTIVE_CHECKS: Final[int] = 40
EXPECTED_TOTAL_WEIGHT: Final[int] = 100

# Stable ID namespaces (check-v2.json id pattern).
CHECK_ID_PREFIX: Final[str] = "MIRI-PY-"
EXTENSION_ID_PREFIX: Final[str] = "MIRI-PYX-"

# Vendored data layout (relative to the miri_py.linter.checks package).
DATA_DIR_NAME: Final[str] = "data"
# The interpretation contract the vendored corpus is written
# against. v2 since 0.5.0: `conditional` reversed meaning without
# one byte of validating content changing, so the schema was
# versioned to make the semantics change loud. A v1 corpus fails
# against v2 and a v2 corpus fails against v1, in both directions.
SCHEMA_FILENAME: Final[str] = "check-v2.json"
PROVENANCE_FILENAME: Final[str] = "PROVENANCE.json"

# Conformance-score semantics from the checklist.
MUST_FAILURE_SCORE_CAP: Final[int] = 74
# A section earns the perfect tier only by taking every point it
# could. This sat as a bare `100.0` above the three named thresholds
# it belongs with.
PERFECT_THRESHOLD: Final[int] = 100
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

# METADATA (Core Metadata) header field names.
HEADER_METADATA_VERSION: Final[str] = "Metadata-Version"
HEADER_NAME: Final[str] = "Name"
HEADER_VERSION: Final[str] = "Version"

# What the wheel says it is, for a reader of the report who has not met
# the package before. Core metadata 2.x; `License-Expression` is the
# 2.4 spelling and `License` the older one, so both are read.
HEADER_SUMMARY: Final[str] = "Summary"
HEADER_AUTHOR: Final[str] = "Author"
HEADER_LICENSE: Final[str] = "License"
HEADER_LICENSE_EXPRESSION: Final[str] = "License-Expression"
HEADER_REQUIRES_PYTHON: Final[str] = "Requires-Python"
HEADER_HOME_PAGE: Final[str] = "Home-page"
HEADER_PROJECT_URL: Final[str] = "Project-URL"

# `Project-URL` entries are "Label, https://…"; these labels name the
# project's own home, in the order a reader would prefer them.
# Core metadata writes this where a field was not declared; it is not a
# value and must not be shown to a reader as one.
METADATA_UNDECLARED: Final[str] = "UNKNOWN"

PROJECT_URL_HOME_LABELS: Final[tuple[str, ...]] = (
    "homepage",
    "home",
    "source",
    "repository",
    "documentation",
)
CORE_METADATA_MAJOR_PREFIX: Final[str] = "2."

# Required .dist-info member basenames (PEP 427).
# PEP 427 fixes these three names; `DistInfoFile` is where they are
# stated. Kept as aliases because the checks refer to them by these
# spellings throughout, and a rename is not what this change is about.
FILE_METADATA: Final[str] = DistInfoFile.METADATA.value
FILE_WHEEL: Final[str] = DistInfoFile.WHEEL.value
FILE_RECORD: Final[str] = DistInfoFile.RECORD.value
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

# The documents the specification defines for agent-metadata/.
# MIRI-PY-006 fires when the directory holds none of them, which is a
# clause that needs the list. `lifecycle.json` is declared further down
# with its own schema; it is named here as a literal to keep this tuple
# beside the other four rather than splitting the list in two.
SPECIFIED_METADATA_FILES: Final[tuple[str, ...]] = (
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    FILE_MIGRATION_GUIDE,
    FILE_API_GRAPH,
    "lifecycle.json",
)

# Metadata document field names.
FIELD_SDK_VERSION: Final[str] = "sdk_version"

# Check IDs referenced by name in runner logic.
CHECK_ID_PUBLISH_ATTESTATIONS: Final[str] = "MIRI-PY-005"
CHECK_ID_MIGRATION_GUIDE: Final[str] = "MIRI-PY-009"

# The other dual-flagged checks whose implementations evaluate their own
# condition before deciding that a missing capability is a forfeit.
CHECK_ID_NO_SILENT_REMOVALS: Final[str] = "MIRI-PY-030"
CHECK_ID_GRACE_PERIOD: Final[str] = "MIRI-PY-034"
CHECK_ID_RUNTIME_WARNINGS: Final[str] = "MIRI-PY-035"

# bindings.yaml document key.
KEY_BINDINGS: Final[str] = "bindings"

# Lifecycle metadata (category D checks).
FILE_LIFECYCLE: Final[str] = "lifecycle.json"
SCHEMA_LIFECYCLE: Final[str] = "lifecycle-v1.json"
PURL_PYPI_PATTERN: Final[str] = r"^pkg:pypi/([^@\s]+)@([^\s]+)$"


class AdvisorySourceType(StrEnum):
    """Where a lifecycle document says its advisories come from.

    The three values were literals inside a frozenset, with only `osv`
    also given a name. `MIRI-PY-020` then compared a source type to the
    bare literal `"osv-local"` to decide whether a location has to be a
    well-formed URL — a comparison that is silently false if either
    spelling ever drifts, which would make the check demand a URL of a
    local path.

    Attributes:
        location_is_a_url: Whether a source of this type must carry a
            resolvable URL rather than a local path.
    """

    # Annotated without a value: an Enum treats a bare annotation as a
    # declaration rather than a member, which is what lets the type
    # checker see the attribute `__new__` attaches.
    location_is_a_url: bool

    OSV = ("osv", True)
    OSV_INTERNAL = ("osv-internal", True)
    OSV_LOCAL = ("osv-local", False)

    def __new__(cls, value: str, location_is_a_url: bool) -> "AdvisorySourceType":
        """Attach each type's location rule to the member.

        Args:
            value: The wire value.
            location_is_a_url: Whether its location must be a URL.

        Returns:
            The member.
        """
        member = str.__new__(cls, value)
        member._value_ = value
        member.location_is_a_url = location_is_a_url
        return member

    @classmethod
    def of(cls, value: str) -> "AdvisorySourceType | None":
        """The source type a document names, if it names a declared one.

        Args:
            value: The `type` field from an advisory source entry.

        Returns:
            The member, or None when the value is not a declared type.
        """
        return next((member for member in cls if member.value == value), None)

    @classmethod
    def values(cls) -> frozenset[str]:
        """Every declared source type, as wire values.

        Returns:
            The closed set a document may name.
        """
        return frozenset(member.value for member in cls)


ADVISORY_SOURCE_TYPES: Final[frozenset[str]] = AdvisorySourceType.values()
ADVISORY_TYPE_PUBLIC_OSV: Final[str] = AdvisorySourceType.OSV.value
PUBLIC_OSV_HOST: Final[str] = "api.osv.dev"
UPDATE_CHECK_TYPES: Final[frozenset[str]] = frozenset({"pypi-json", "pep700-index"})
DISTRIBUTION_PRIVATE: Final[str] = "private"

# SBOM detection (PEP 770; category D conditional checks).
SBOMS_DIR_NAME: Final[str] = "sboms"
BINARY_COMPONENT_SUFFIXES: Final[tuple] = (".so", ".pyd", ".dylib", ".dll")
FIELD_PURL: Final[str] = "purl"

# Examples, docs, and templates (categories C and F).
EXAMPLES_DIR_NAME: Final[str] = "examples"
FILE_QUICKSTART: Final[str] = "quickstart.py"
FILE_AGENT_EXAMPLES: Final[str] = "AGENT_EXAMPLES.json"
FILE_TEMPLATES_INDEX: Final[str] = "TEMPLATES.json"
FILE_PROMPT_TEMPLATES: Final[str] = "prompt-templates.md"
DOCS_DIR_NAME: Final[str] = "docs"

# A markdown heading line, for telling a documentation file with
# body content from one that is only section titles.
MARKDOWN_HEADING_PREFIX: Final[str] = "#"
DOC_API_REFERENCE_PREFIX: Final[str] = "api_reference"
DOC_TROUBLESHOOTING_PREFIX: Final[str] = "troubleshooting"
FILE_EXT_PY: Final[str] = ".py"

# Build-time generation (MIRI-PY-011): the standard-defined 24-hour
# build-window tolerance (MIRI-PY-011.yaml fires_when) — the vendored
# check definition is the authority, never a local choice.
FIELD_GENERATED_AT: Final[str] = "generated_at"
BUILD_WINDOW_TOLERANCE_SECONDS: Final[int] = 24 * 3600

# Deprecation coherence (category E static checks).
FIELD_DEPRECATIONS: Final[str] = "deprecations"
FIELD_DEPRECATED: Final[str] = "deprecated"
FIELD_REPLACEMENT: Final[str] = "replacement"
FIELD_REMOVAL_VERSION: Final[str] = "removal_version"
FIELD_API_INDEX: Final[str] = "api_index"
FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"
FIELD_NAME: Final[str] = "name"
# Stated three times — here, in `SupportStatus`, and in the schema the
# builder validates against — and one of the three said "unsupported"
# where the other two said "eol". Derived from the enum now, which is
# itself checked against the schema by a test, so there is one statement
# of the vocabulary and one place a new status is added.
# A conformance score is a percentage, and 0.5.0 bounds it: an
# earlier unbounded field let 480 over a denominator of 20 validate.
MAX_CONFORMANCE: Final[int] = 100

# What a run scores when nothing was applicable at all. Reported
# rather than left undefined: the denominator says why.
NO_CONFORMANCE: Final[int] = 0

SUPPORT_STATUSES: Final[frozenset[str]] = frozenset(SupportStatus)
SUPPORT_STATUSES_NEEDING_REPLACEMENT: Final[frozenset[str]] = frozenset(
    status for status in SupportStatus if status.needs_replacement()
)

# Docs-site URL convention for per-check deep explanations. The page names
# derive from the stable check IDs (lowercased), so links never go stale as
# long as the convention holds; a standard-declared canonical field in the
# checklist metadata is the intended long-term source (upstream ask pending).
CHECK_DOCS_BASE_URL: Final[str] = "https://miri-whl.github.io/checks/python/"

# The committee-owned check definitions themselves, in the upstream
# repository. The report pins a `checks_commit_sha`; pointing at the
# tree *at that sha* is what makes the pin checkable — a reader can see
# the exact definitions the score was computed against, not whatever
# main says today.
CHECKS_SOURCE_TREE: Final[str] = (
    "https://github.com/miri-whl/miri-standard/tree/{sha}/standards/python/checks"
)
CHECK_DOCS_PAGE_SUFFIX: Final[str] = ".html"

# Annex health-score methods (scoring-v1 draft): available only as declared
# alternatives to the weighted_linear baseline — no naked scores.
HEALTH_METHOD_EXPONENTIAL_DECAY: Final[str] = "exponential_decay"
HEALTH_METHOD_TIERED_PENALTY: Final[str] = "tiered_penalty"
HEALTH_METHOD_RISK_WEIGHTED: Final[str] = "risk_weighted"
HEALTH_METHODS: Final[tuple] = (
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_RISK_WEIGHTED,
)

# Implementation-default annex parameters, echoed into the report's scoring
# declaration; these are miri-py defaults pending standardization, never
# silent (scoring-v1: annex scores must declare their parameters).
# The values themselves live on the parameter models in `scoring`
# (`ExponentialDecayParameters`, `TieredPenaltyParameters`,
# `RiskWeightedParameters`) as field defaults, so each number sits with
# the field it configures and its bounds. They cannot live here: the
# models need `Severity`, and `models` imports this module.


# ── Conformance profiles (linter-checklist "Conformance Profiles") ──
# Core is a named subset of the one check corpus, not a separate standard:
# the identity/security/lifecycle layer adoptable without a metadata
# generation pipeline. Core-conforming = every MUST in this set passes.
CONFORMANCE_PROFILE_CORE: Final[str] = "core"
CONFORMANCE_PROFILE_FULL: Final[str] = "full"
CORE_PROFILE_CHECK_IDS: Final[frozenset[str]] = frozenset(
    {
        "MIRI-PY-001",
        "MIRI-PY-002",
        "MIRI-PY-003",
        "MIRI-PY-004",
        "MIRI-PY-005",
        "MIRI-PY-013",
        "MIRI-PY-018",
        "MIRI-PY-019",
        "MIRI-PY-020",
        "MIRI-PY-021",
        "MIRI-PY-022",
        "MIRI-PY-023",
        "MIRI-PY-033",
        "MIRI-PY-040",
    }
)
