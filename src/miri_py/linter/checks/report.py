"""Standard-conformant lint report builder (lint-report-v1).

Emits the cross-language report format drafted for the standard: per-check
outcomes with graded violations, both scores with the health score's scoring
declaration (no naked scores), and the provenance that makes the numbers
reproducible (checklist version + pinned checks commit).

Population rules per the count-normalization response: ``population`` appears
only when the outcome carries one (committee-defined ``population_unit``
denominators; never invented), and ``violation_density`` is derived, never an
input to any score.
"""

from __future__ import annotations

from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from typing import Any, Final, Optional

from .constants import (
    CHECK_DOCS_BASE_URL,
    CHECK_DOCS_PAGE_SUFFIX,
    DEFAULT_HEALTH_PROFILE,
)
from .findings import CheckOutcome
from .registry import CheckRegistry
from .scoring import score, section_scores

REPORT_VERSION: Final[str] = "1.0"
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

    Args:
        check_id: A stable check ID (e.g. ``MIRI-PY-015``).

    Returns:
        The check's page URL under the MIRI docs site.
    """
    return f"{CHECK_DOCS_BASE_URL}{check_id.lower()}{CHECK_DOCS_PAGE_SUFFIX}"


def _serialize_outcome(outcome: CheckOutcome) -> dict[str, Any]:
    """Serialize one outcome per lint-report-v1.

    Args:
        outcome: The check outcome to serialize.

    Returns:
        The report entry; optional fields are omitted, never null.
    """
    entry: dict[str, Any] = {
        "check_id": outcome.check_id,
        "status": outcome.status.value,
    }
    if outcome.skip_reason is not None:
        entry["skip_reason"] = outcome.skip_reason.value
    if outcome.violations:
        entry["violations"] = [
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
        # schema_version is the standard's spelling (MIRI-CLI-010);
        # report_version is kept for lint-report-v1 consumers. Same value.
        "schema_version": REPORT_VERSION,
        "report_version": REPORT_VERSION,
        "target": TARGET_PYTHON_WHEEL,
        "artifact": artifact,
        "checklist": {
            "version": result.checklist_version,
            "checks_commit_sha": result.checks_commit_sha,
            "content_sha256": registry.provenance.content_sha256,
            "docs_base_url": CHECK_DOCS_BASE_URL,
        },
        "linter": {
            "name": LINTER_NAME,
            "version": _linter_version(),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scores": {
            "conformance": {
                "score": result.conformance.score,
                "raw_score": result.conformance.raw_score,
                "is_conforming": result.conformance.is_conforming,
                "band": result.conformance.band.value,
                "must_failures": result.conformance.must_failures,
                "forfeited": result.conformance.forfeited,
            },
            "health": {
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
