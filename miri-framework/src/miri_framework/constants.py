"""Engine constants: scoring thresholds, method names, format files.

Nothing here is family-specific. Family data (expected check counts,
document names, schema filenames) lives in the product configuration
and the product constants — the split follows the package line.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final, TypeAlias

#: Severity name -> violation count, as reports tally it.
SeverityTally: TypeAlias = dict[str, int]

#: Name -> human description, as factories advertise their options.
Descriptions: TypeAlias = dict[str, str]

CHECK_ID_PREFIX: Final[str] = "MIRI-PY-"

EXTENSION_ID_PREFIX: Final[str] = "MIRI-PYX-"

PROVENANCE_FILENAME: Final[str] = "PROVENANCE.json"

MUST_FAILURE_SCORE_CAP: Final[int] = 74

PERFECT_THRESHOLD: Final[int] = 100

GOLD_THRESHOLD: Final[int] = 90

SILVER_THRESHOLD: Final[int] = 75

BRONZE_THRESHOLD: Final[int] = 50

# The substance lenses run on a second ladder, and it is deliberately
# not the one above. A section bar shows a share of what was available,
# so 100 means everything was earned. A lens bar shows progress toward
# that lens's own target and saturates there, so a lens that merely met
# its 30% coverage target arrives at 100 — on the section ladder that
# would paint it `perfect`, the top tier, and nearly every bar in the
# report would read as flawless.
#
# These lived as bare 0.9 / 0.5 / 0.25 literals inside a nested
# function, which is the fourth place this vocabulary's thresholds have
# been written down. `SectionTier` exists because of the first three.
PROGRESS_GOLD_THRESHOLD: Final[int] = 90

PROGRESS_SILVER_THRESHOLD: Final[int] = 50

PROGRESS_BRONZE_THRESHOLD: Final[int] = 25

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

HEALTH_METHODS: Final[tuple[str, ...]] = (
    HEALTH_METHOD_WEIGHTED_LINEAR,
    HEALTH_METHOD_EXPONENTIAL_DECAY,
    HEALTH_METHOD_TIERED_PENALTY,
    HEALTH_METHOD_RISK_WEIGHTED,
)

CONFORMANCE_PROFILE_CORE: Final[str] = "core"

CONFORMANCE_PROFILE_FULL: Final[str] = "full"


#: The two values `identity.distribution` admits.
DISTRIBUTION_OPEN_SOURCE: Final[str] = "open-source"

DISTRIBUTION_PRIVATE: Final[str] = "private"

#: The public advisory database: its `advisory_sources` type and host.
ADVISORY_TYPE_PUBLIC_OSV: Final[str] = "osv"

PUBLIC_OSV_HOST: Final[str] = "api.osv.dev"

#: The `surface_coverage` that says the index describes a chosen subset.
SURFACE_COVERAGE_DECLARED: Final[str] = "declared"


class SupportStatus(StrEnum):
    """How actively a package is supported.

    The vocabulary is `lifecycle-v1.json`'s, and the builder validates
    every document against that schema before returning it — so a member
    the schema does not list is a member no document can carry. This
    declared `UNSUPPORTED = "unsupported"` where the schema says `eol`,
    which made the terminal status unbuildable: `to_wire()` produced
    `{"status": "unsupported"}` and `LifecycleBuilder.build` raised
    `LifecycleBuildError` on it. Nothing set a status yet, so the whole
    generator ran on the default and never reached it.
    """

    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    DEPRECATED = "deprecated"
    EOL = "eol"

    def needs_replacement(self) -> bool:
        """Whether a document at this status must name a successor.

        Returns:
            True for the two statuses that end a package's life —
            the standard fails a document that reaches one without
            `support.replacement`.
        """
        return self in (SupportStatus.DEPRECATED, SupportStatus.EOL)


SUPPORT_STATUSES_NEEDING_REPLACEMENT: Final[frozenset[str]] = frozenset(
    status for status in SupportStatus if status.needs_replacement()
)
