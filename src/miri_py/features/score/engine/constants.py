"""Constants for the vendored MIRI Standard check definitions."""

from enum import StrEnum
from typing import Final

# Engine constants moved to miri_framework (Stage B2); re-exported
# so existing dotted paths keep working.
from miri_framework.constants import BRONZE_THRESHOLD as BRONZE_THRESHOLD
from miri_framework.constants import CHECK_DOCS_BASE_URL as CHECK_DOCS_BASE_URL
from miri_framework.constants import CHECK_DOCS_PAGE_SUFFIX as CHECK_DOCS_PAGE_SUFFIX
from miri_framework.constants import CHECK_ID_PREFIX as CHECK_ID_PREFIX
from miri_framework.constants import CHECKS_SOURCE_TREE as CHECKS_SOURCE_TREE
from miri_framework.constants import (
    CONFORMANCE_PROFILE_CORE as CONFORMANCE_PROFILE_CORE,
)
from miri_framework.constants import (
    CONFORMANCE_PROFILE_FULL as CONFORMANCE_PROFILE_FULL,
)
from miri_framework.constants import DATA_DIR_NAME as DATA_DIR_NAME
from miri_framework.constants import DEFAULT_HEALTH_PROFILE as DEFAULT_HEALTH_PROFILE
from miri_framework.constants import EXTENSION_ID_PREFIX as EXTENSION_ID_PREFIX
from miri_framework.constants import GOLD_THRESHOLD as GOLD_THRESHOLD
from miri_framework.constants import (
    HEALTH_METHOD_EXPONENTIAL_DECAY as HEALTH_METHOD_EXPONENTIAL_DECAY,
)
from miri_framework.constants import (
    HEALTH_METHOD_RISK_WEIGHTED as HEALTH_METHOD_RISK_WEIGHTED,
)
from miri_framework.constants import (
    HEALTH_METHOD_TIERED_PENALTY as HEALTH_METHOD_TIERED_PENALTY,
)
from miri_framework.constants import (
    HEALTH_METHOD_WEIGHTED_LINEAR as HEALTH_METHOD_WEIGHTED_LINEAR,
)
from miri_framework.constants import HEALTH_METHODS as HEALTH_METHODS
from miri_framework.constants import HEALTH_PROFILES as HEALTH_PROFILES
from miri_framework.constants import MAX_CONFORMANCE as MAX_CONFORMANCE
from miri_framework.constants import MUST_FAILURE_SCORE_CAP as MUST_FAILURE_SCORE_CAP
from miri_framework.constants import NO_CONFORMANCE as NO_CONFORMANCE
from miri_framework.constants import PERFECT_THRESHOLD as PERFECT_THRESHOLD
from miri_framework.constants import PROVENANCE_FILENAME as PROVENANCE_FILENAME
from miri_framework.constants import SCHEMA_FILENAME as SCHEMA_FILENAME
from miri_framework.constants import SILVER_THRESHOLD as SILVER_THRESHOLD

from ....constants.files import DistInfoFile
from ....core.lifecycle import SupportStatus

# Invariants defined by the upstream checklist (linter-checklist.md).
EXPECTED_ACTIVE_CHECKS: Final[int] = 40
EXPECTED_TOTAL_WEIGHT: Final[int] = 100

# Stable ID namespaces (check-v2.json id pattern).

# Vendored data layout (relative to the miri_py.features.score.engine package).
# The interpretation contract the vendored corpus is written
# against. v2 since 0.5.0: `conditional` reversed meaning without
# one byte of validating content changing, so the schema was
# versioned to make the semantics change loud. A v1 corpus fails
# against v2 and a v2 corpus fails against v1, in both directions.

# Conformance-score semantics from the checklist.
# A section earns the perfect tier only by taking every point it
# could. This sat as a bare `100.0` above the three named thresholds
# it belongs with.

# Health-score baseline method identifier ("no naked scores": every reported
# health score declares its method and profile).

# Versioned severity-weight profiles for the baseline health method. Changing
# a profile's weights is a NEW profile version — existing versions are frozen.
# Weights per severity name LOW/MINOR/MEDIUM/HIGH/CRITICAL, seeded from the
# linter's pre-existing scoring presets.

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
REQUIRED_DIST_INFO_FILES: Final[tuple[str, ...]] = (
    FILE_METADATA,
    FILE_WHEEL,
    FILE_RECORD,
)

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

#: The 0.8.0 surface declaration. `surface_coverage` is absent on every
#: manifest written before it, which the schema reads as `complete`, so
#: a reader must default rather than treat absence as unknown.
FIELD_SURFACE_COVERAGE: Final[str] = "surface_coverage"
FIELD_SURFACE_SCOPE: Final[str] = "surface_scope"
FIELD_EXCLUDE: Final[str] = "exclude"
FIELD_MEMBERS: Final[str] = "members"
FIELD_KEY_METHODS: Final[str] = "key_methods"

# Lifecycle metadata (category D checks).
FILE_LIFECYCLE: Final[str] = "lifecycle.json"
SCHEMA_LIFECYCLE: Final[str] = "lifecycle-v1.json"
#: The type a Python index serves.
PURL_TYPE_PYPI: Final[str] = "pypi"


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
#: How a consumer learns a newer version exists. The two the lifecycle
#: schema admits, named rather than spelled inline, because MIRI-PY-023
#: clause 2 asks a different question of each.
UPDATE_CHECK_TYPE_PYPI_JSON: Final[str] = "pypi-json"
UPDATE_CHECK_TYPE_PEP700_INDEX: Final[str] = "pep700-index"
#: 0.10.0: the repository's tags or releases, for a wheel no index serves.
UPDATE_CHECK_TYPE_VCS_TAGS: Final[str] = "vcs-tags"
UPDATE_CHECK_TYPES: Final[frozenset[str]] = frozenset(
    {
        UPDATE_CHECK_TYPE_PYPI_JSON,
        UPDATE_CHECK_TYPE_PEP700_INDEX,
        UPDATE_CHECK_TYPE_VCS_TAGS,
    }
)
#: What marks a forge URL as its API rather than a page a person reads:
#: a host such as `api.github.com`, or an `/api/` segment (GitLab, Gitea).
VCS_API_HOST_PREFIX: Final[str] = "api."
VCS_API_PATH_SEGMENT: Final[str] = "api"
#: The path segments a version listing ends at.
VCS_LISTING_SEGMENTS: Final[frozenset[str]] = frozenset({"tags", "releases", "latest"})

#: `https://<index>/pypi/<name>/json`, the shape clause 2 names for the
#: PyPI JSON API, matched against the path alone so any mirror serving
#: the same API satisfies it.
PYPI_JSON_PATH_PATTERN: Final[str] = r"^/pypi/[^/]+/json/?$"
PYPI_JSON_PREFIX: Final[str] = "pypi"
DISTRIBUTION_PRIVATE: Final[str] = "private"


class DocumentCondition(StrEnum):
    """What a conditional document's governing check decided about it.

    The substance rows and the layout card both read it. Declared here
    rather than beside either reader: two sections of one report gave
    opposite instructions for the same document when only one of them
    knew. It was two `Final[str]` constants, carried in a
    `dict[str, str]` where `""` stood for "no condition".

    A document whose check reached a verdict has no condition at all:
    it is plainly owed.
    """

    #: A governing check found the document plainly not owed.
    NOT_APPLICABLE = "not_applicable"
    #: This run could not tell whether it is owed.
    UNDETERMINED = "undetermined"


DISTRIBUTION_OPEN_SOURCE: Final[str] = "open-source"
#: The closed set MIRI-PY-020 clause 1 admits.
DISTRIBUTION_VALUES: Final[frozenset[str]] = frozenset(
    {DISTRIBUTION_OPEN_SOURCE, DISTRIBUTION_PRIVATE}
)

# MIRI-PY-020 clause 2: a registry that was never filled in. Compared
# case-insensitively against the whole value, so a real URL containing
# one of these words as a path segment is untouched.
REGISTRY_PLACEHOLDERS: Final[frozenset[str]] = frozenset(
    {"tbd", "todo", "none", "n/a", "changeme", "fixme", "example", "unknown"}
)

# MIRI-PY-020 clause 4: path segments that mark a page built for a person
# to read rather than an index pip could be pointed at. `/simple/` is the
# PEP 503 index shape and is the counter-example these are judged against.
PROJECT_PAGE_SEGMENTS: Final[tuple[str, ...]] = (
    "/project/",
    "/releases",
    "/tags",
    "/tree/",
    "/blob/",
    "/pull/",
    "/issues",
    "/wiki",
)

# MIRI-PY-020 clause 3: hosts that can only be an index for the public,
# and host shapes that can only be an index for an internal network. A
# declaration that pairs one with the opposite distribution contradicts
# itself, which is the clause.
PUBLIC_INDEX_HOSTS: Final[frozenset[str]] = frozenset(
    {"pypi.org", "www.pypi.org", "files.pythonhosted.org", "test.pypi.org"}
)
INTERNAL_HOST_MARKERS: Final[tuple[str, ...]] = (
    ".internal",
    ".local",
    ".corp",
    ".lan",
    "localhost",
)

# SBOM detection (PEP 770; category D conditional checks).
SBOMS_DIR_NAME: Final[str] = "sboms"
#: The CycloneDX array a document lists its bundled libraries in.
FIELD_COMPONENTS: Final[str] = "components"
BINARY_COMPONENT_SUFFIXES: Final[tuple[str, ...]] = (".so", ".pyd", ".dylib", ".dll")
FIELD_PURL: Final[str] = "purl"

# Examples, docs, and templates (categories C and F).
EXAMPLES_DIR_NAME: Final[str] = "examples"
FILE_QUICKSTART: Final[str] = "quickstart.py"
FILE_AGENT_EXAMPLES: Final[str] = "AGENT_EXAMPLES.json"
FILE_TEMPLATES_INDEX: Final[str] = "TEMPLATES.json"
FILE_PROMPT_TEMPLATES: Final[str] = "prompt-templates.md"
DOCS_DIR_NAME: Final[str] = "docs"

# The precomputed code index (MIRI-PY-045, standard 0.7.4). The standard
# names the FORMAT and not the producer, the way it names the wheel
# format and not the build backend, so the closed set below is the whole
# contract a consumer can rely on. `scip` is a set of one by design:
# adding to it is a schema change, deliberately, so that two wheels
# never describe the same thing differently.
MANIFEST_KEY_CODE_INDEX: Final[str] = "code_index"
CODE_INDEX_KEY_PATH: Final[str] = "path"
CODE_INDEX_KEY_FORMAT: Final[str] = "format"


class CodeIndexFormat(StrEnum):
    """The formats `sdk-manifest.json` `code_index.format` may name."""

    SCIP = "scip"


class GateLevel(StrEnum):
    """Which checklist level `--fail-on` lets fail a run.

    The levels are the standard's own, and the registry assigns them.
    `MUST` reproduces the exit code `miri score` has always had, so it
    is the default and an existing invocation keeps its behaviour.
    `SHOULD` additionally fails on a SHOULD, which a team ratcheting
    upward asks for: our own wheel ships no code index, fails
    MIRI-PY-045 and exits 0 today.

    Severity (CRITICAL to MINOR) is the other axis a gate could use.
    It is deliberately not offered yet: the exit code has always been a
    statement about levels, and two vocabularies for one flag would
    make `--fail-on high` and `--fail-on should` silently different
    questions.
    """

    MUST = "must"
    SHOULD = "should"


#: `--fail-on` choices, in order of increasing strictness.
GATE_LEVELS: Final[tuple[str, ...]] = (GateLevel.MUST.value, GateLevel.SHOULD.value)

#: The level that has always governed the exit code.
DEFAULT_GATE_LEVEL: Final[str] = GateLevel.MUST.value

#: What an index file under `.dist-info/` is recognised by when deciding
#: whether one shipped that no pointer declares. Kept to extensions
#: rather than names: the path is the producer's to choose, and a
#: filename allow-list is how a scheme quietly stops matching reality.
#:
#: An extension list has the same failure mode one level up, and did:
#: `.scip` and `.scip.gz` alone meant a wheel shipping `index.scip.zst`
#: or `index.lsif` beside a correctly declared index passed MIRI-PY-045
#: outright. The check's fourth clause says "an index file", not "a
#: `.scip` file", so recognising only the two suffixes we happened to
#: emit made the clause a statement about our own generator.
#:
#: LSIF is here although `code_index.format` is a closed set naming only
#: `scip`. A producer cannot legally *declare* an LSIF index — that
#: fires the third clause — but shipping one undeclared is precisely the
#: discoverability failure the fourth describes, and silence is the
#: wrong answer to it.
#:
#: This remains a list, so it remains incomplete; it is checked by
#: tests/unit/linter/checks/test_code_index.py, which asserts each
#: suffix is detected and that an ordinary `.txt` is not.
CODE_INDEX_SUFFIXES: Final[tuple[str, ...]] = (
    ".scip",
    ".scip.gz",
    ".scip.zst",
    ".lsif",
    ".lsif.gz",
    ".lsif.json",
)

# A markdown heading line, for telling a documentation file with
# body content from one that is only section titles.
MARKDOWN_HEADING_PREFIX: Final[str] = "#"
DOC_API_REFERENCE_PREFIX: Final[str] = "api_reference"
DOC_TROUBLESHOOTING_PREFIX: Final[str] = "troubleshooting"
FILE_EXT_PY: Final[str] = ".py"

#: A leading underscore marks a name as not public surface. The
#: generator uses the same rule, so the linter counting definitions
#: the index omits must count the same population.
PRIVATE_NAME_PREFIX: Final[str] = "_"

# Build-time generation (MIRI-PY-011): the standard-defined 24-hour
# build-window tolerance (MIRI-PY-011.yaml fires_when) — the vendored
# check definition is the authority, never a local choice.
FIELD_GENERATED_AT: Final[str] = "generated_at"
BUILD_WINDOW_TOLERANCE_SECONDS: Final[int] = 24 * 3600

# Deprecation coherence (category E static checks).
FIELD_DEPRECATIONS: Final[str] = "deprecations"
#: The other two blocks a migration guide reports through, used
#: by MIRI-PY-009's anti-vacuity clause.
FIELD_BREAKING_CHANGES: Final[str] = "breaking_changes"
FIELD_SUMMARY: Final[str] = "summary"
FIELD_DEPRECATED: Final[str] = "deprecated"
FIELD_REPLACEMENT: Final[str] = "replacement"
FIELD_REMOVAL_VERSION: Final[str] = "removal_version"
FIELD_API_INDEX: Final[str] = "api_index"
#: Methods hang under a class entry in `api_index`, keyed by name. Both
#: previous-release checks read only the top level, so a release could
#: delete `Client.from_env` and pass MIRI-PY-030 and 043 — the
#: standard's own example for 043 is exactly that removal.
FIELD_METHODS: Final[str] = "methods"
#: What joins a class to its method in a qualified surface name.
QUALIFIED_NAME_SEPARATOR: Final[str] = "."
FIELD_QUICK_REFERENCE: Final[str] = "quick_reference"
FIELD_NAME: Final[str] = "name"
# Stated three times — here, in `SupportStatus`, and in the schema the
# builder validates against — and one of the three said "unsupported"
# where the other two said "eol". Derived from the enum now, which is
# itself checked against the schema by a test, so there is one statement
# of the vocabulary and one place a new status is added.
# A conformance score is a percentage, and 0.5.0 bounds it: an
# earlier unbounded field let 480 over a denominator of 20 validate.

# What a run scores when nothing was applicable at all. Reported
# rather than left undefined: the denominator says why.

SUPPORT_STATUSES: Final[frozenset[str]] = frozenset(SupportStatus)
SUPPORT_STATUSES_NEEDING_REPLACEMENT: Final[frozenset[str]] = frozenset(
    status for status in SupportStatus if status.needs_replacement()
)

# Docs-site URL convention for per-check deep explanations. The page names
# derive from the stable check IDs (lowercased), so links never go stale as
# long as the convention holds; a standard-declared canonical field in the
# checklist metadata is the intended long-term source (upstream ask pending).

# The committee-owned check definitions themselves, in the upstream
# repository. The report pins a `checks_commit_sha`; pointing at the
# tree *at that sha* is what makes the pin checkable — a reader can see
# the exact definitions the score was computed against, not whatever
# main says today.

# Annex health-score methods (scoring-v1 draft): available only as declared
# alternatives to the weighted_linear baseline — no naked scores.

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
# The core profile's member ids live in checks/policy/profiles.yaml —
# phase 0.6 Stage A: policy about the standard is data, not Python.
