"""Standard-conformant lint report builder (lint-report-v1).

Emits the cross-language report format drafted for the standard: per-check
outcomes with graded violations, both scores with the health score's scoring
declaration (no naked scores), and the provenance that makes the numbers
reproducible (checklist version + pinned checks commit).

Population rules per the count-normalization response: ``population`` appears
only when the outcome carries one (standard-defined ``population_unit``
denominators; never invented), and ``violation_density`` is derived, never an
input to any score.
"""

from __future__ import annotations

from datetime import UTC, datetime
from importlib import metadata as importlib_metadata
from typing import Any, Final

from .constants import (
    CHECK_DOCS_BASE_URL,
    CHECK_DOCS_PAGE_SUFFIX,
    CONFORMANCE_PROFILE_FULL,
    CORE_PROFILE_CHECK_IDS,
    DEFAULT_HEALTH_PROFILE,
)
from .findings import CheckOutcome
from .models import CheckDefinition
from .registry import CheckRegistry
from .scoring import score, section_scores


def _core_conforming(must_failures: list[str]) -> bool:
    """Whether the artifact meets the Miri Core profile.

    Core is the checklist's named 14-check subset (001-005, 013, 018-023,
    033, 040; the checklist prose says "15-check set" — the enumeration
    wins, discrepancy flagged upstream). Core-conforming applies the same
    resolved MUST semantics as full conformance: a failed MUST in the
    subset breaks the claim; a forfeited (skipped) one does not.

    Args:
        must_failures: IDs of all failing MUST checks (full corpus).

    Returns:
        True when no Core-subset MUST check failed.
    """
    return not any(check_id in CORE_PROFILE_CHECK_IDS for check_id in must_failures)


# An INTEGER string, matching the CLI and Discovery envelopes. The
# ecosystem pins `schema_version` as `^[0-9]+$`: a dotted spelling
# invites a consumer to range-compare a field whose only conformant
# read is exact equality.
REPORT_VERSION: Final[str] = "1"
LINTER_NAME: Final[str] = "miri-py"
TARGET_PYTHON_WHEEL: Final[str] = "python-wheel"


def _linter_version() -> str:
    """The installed miri-py version, best effort.

    Returns:
        The distribution version, or "unknown" outside an installation.
    """
    try:
        return importlib_metadata.version("miri-py")
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


def docs_url_for(check_id: str) -> str:
    """Deep-explanation page URL for a check, by the docs-site convention.

    Prefer :func:`docs_url_of` wherever a definition is in hand — every
    vendored definition ships its own canonical URL. This constructor is
    the last-resort fallback only.

    The site serves pages under the check's id verbatim
    (``…/checks/python/MIRI-PY-015.html``); the earlier lower-cased
    spelling 404s, which is why constructing links is a last resort at
    all.

    Args:
        check_id: A stable check ID (e.g. ``MIRI-PY-015``).

    Returns:
        The check's page URL under the MIRI docs site.
    """
    return f"{CHECK_DOCS_BASE_URL}{check_id}{CHECK_DOCS_PAGE_SUFFIX}"


def docs_url_of(definition: CheckDefinition) -> str:
    """The canonical page URL a check definition declares.

    Args:
        definition: The vendored check definition.

    Returns:
        The definition's own ``urls.html`` — the standard's canonical
        location — then its ``urls.definition`` (the YAML on GitHub), and
        only then the constructed convention, for a definition predating
        the urls block.
    """
    urls = definition.urls
    if urls:
        if urls.html:
            return urls.html
        if urls.definition:
            return urls.definition
    return docs_url_for(definition.id)


# lint-report-v1 wire values for outcome statuses.
_STATUS_WIRE: Final[dict] = {
    "passed": "pass",
    "failed": "fail",
    "skipped": "skipped",
}


def _serialize_outcome(outcome: CheckOutcome) -> dict[str, Any]:
    """Serialize one outcome per lint-report-v1.

    The schema's spellings are `id`, `status` in {pass, fail, skipped},
    and `violations` as an integer count; the rich violation objects ride
    along as `violation_detail` (the schema tolerates extras). `check_id`
    is kept as a compat extra for early consumers.

    Args:
        outcome: The check outcome to serialize.

    Returns:
        The report entry; optional fields are omitted, never null.
    """
    entry: dict[str, Any] = {
        "id": outcome.check_id,
        "check_id": outcome.check_id,
        "status": _STATUS_WIRE[outcome.status.value],
    }
    if outcome.skip_reason is not None:
        entry["skip_reason"] = outcome.skip_reason.value
    if outcome.violations:
        entry["violations"] = len(outcome.violations)
        entry["violation_detail"] = [
            {
                "severity": violation.severity.value,
                "message": violation.message,
                **(
                    {"location": violation.location}
                    if violation.location is not None
                    else {}
                ),
            }
            for violation in outcome.violations
        ]
    if outcome.population is not None:
        entry["population"] = outcome.population
        density = outcome.violation_density
        if density is not None:
            entry["violation_density"] = round(density, 4)
    return entry


def build_report(
    outcomes: list[CheckOutcome],
    registry: CheckRegistry,
    artifact_name: str,
    artifact_version: str,
    purl: str | None = None,
    profile: str = DEFAULT_HEALTH_PROFILE,
    method: str | None = None,
) -> dict[str, Any]:
    """Build a lint-report-v1 document from a full set of check outcomes.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions and provenance.
        artifact_name: Name of the linted artifact.
        artifact_version: Version of the linted artifact.
        purl: Package URL of the artifact, when known.
        profile: Health profile to score under.
        method: Declared health method; baseline when None.

    Returns:
        A dict conforming to the lint-report-v1.json draft schema.
    """
    from .constants import HEALTH_METHOD_WEIGHTED_LINEAR

    result = score(outcomes, registry, profile, method or HEALTH_METHOD_WEIGHTED_LINEAR)
    artifact: dict[str, Any] = {
        "name": artifact_name,
        "version": artifact_version,
    }
    if purl is not None:
        artifact["purl"] = purl
    return {
        # schema_version is the standard's spelling (MIRI-CLI-010); the
        # schema requires nothing else — no duplicate report_version.
        "schema_version": REPORT_VERSION,
        "target": TARGET_PYTHON_WHEEL,
        # Top-level mirror per lint-report-v1: non-empty means non-conforming.
        "must_failures": result.conformance.must_failures,
        "artifact": artifact,
        "checklist": {
            "checklist_version": result.checklist_version,
            "checks_commit_sha": result.checks_commit_sha,
            "content_sha256": registry.provenance.content_sha256,
            "docs_base_url": CHECK_DOCS_BASE_URL,
        },
        "linter": {
            "name": LINTER_NAME,
            "version": _linter_version(),
        },
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        # scores follows lint-report-v1's flattened shape (numbers + grade +
        # conformance profile); the rich breakdowns ride along as *_detail
        # extras the schema explicitly tolerates.
        "scores": {
            "conformance": result.conformance.score,
            "health": result.health.score,
            "grade": result.conformance.band.value,
            "profile": CONFORMANCE_PROFILE_FULL,
            "is_conforming": result.conformance.is_conforming,
            "core_conforming": _core_conforming(result.conformance.must_failures),
            "conformance_detail": {
                "score": result.conformance.score,
                "raw_score": result.conformance.raw_score,
                "is_conforming": result.conformance.is_conforming,
                "band": result.conformance.band.value,
                "must_failures": result.conformance.must_failures,
                "forfeited": result.conformance.forfeited,
            },
            "health_detail": {
                "score": result.health.score,
                "method": result.health.method,
                "profile": result.health.profile,
                "violation_count": result.health.violation_count,
                **(
                    {"parameters": result.health.parameters}
                    if result.health.parameters is not None
                    else {}
                ),
            },
        },
        "sections": [
            {
                "category": section.category,
                "earned": section.earned,
                "possible": section.possible,
                "passed": section.passed,
                "failed": section.failed,
                "skipped": section.skipped,
            }
            for section in section_scores(outcomes, registry)
        ],
        "outcomes": [_serialize_outcome(outcome) for outcome in outcomes],
    }
