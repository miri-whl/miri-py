"""Typed models for the committee-owned MIRI Standard check definitions.

These model the check-v1.json schema. The definitions themselves are vendored
verbatim under data/ by scripts/sync_checks.py and MUST NOT be edited locally:
severity and violation units are assigned by the standard, never by this
implementation. Disagreements are filed as issues against the upstream check
file, not patched here.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class Severity(str, Enum):
    """Committee-assigned severity of one violation of a check."""

    LOW = "LOW"
    MINOR = "MINOR"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    @property
    def numeric(self) -> int:
        """Numeric value 1-5, as defined by the standard."""
        return _SEVERITY_NUMERIC[self]


_SEVERITY_NUMERIC = {
    Severity.LOW: 1,
    Severity.MINOR: 2,
    Severity.MEDIUM: 3,
    Severity.HIGH: 4,
    Severity.CRITICAL: 5,
}


class Level(str, Enum):
    """Conformance level: MUST failures make the artifact non-conforming."""

    MUST = "MUST"
    SHOULD = "SHOULD"


class CheckStatus(str, Enum):
    """Withdrawn checks keep their file and ID; weight is redistributed."""

    ACTIVE = "active"
    WITHDRAWN = "withdrawn"


class SeveritySpec(BaseModel):
    """Severity block of a check definition."""

    model_config = ConfigDict(frozen=True)

    default: Severity
    violation_unit: str
    # Committee-defined countable population for per-instance checks (e.g.
    # "all example files listed in AGENT_EXAMPLES.json" for MIRI-PY-015).
    # When present, a conforming report MUST carry `population` for the
    # check's outcome; when absent, it MUST be omitted — denominators are
    # never invented by the implementation.
    population_unit: str | None = None


class CheckExamples(BaseModel):
    """Concrete violation / compliant examples from the definition."""

    model_config = ConfigDict(frozen=True)

    violation: str
    compliant: str


class CheckReference(BaseModel):
    """One entry of the definition's standards trail."""

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    type: str


class CheckDefinition(BaseModel):
    """One committee-owned check definition (check-v1.json)."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(pattern=r"^MIRI-(PY|CLI|PYX|CLIX)-\d{3}$")
    name: str
    target: str
    status: CheckStatus
    added_in: str
    withdrawn_in: str | None = None
    level: Level
    category: str
    weight: int = Field(ge=0, le=10)
    conditional: bool
    severity: SeveritySpec
    short_description: str
    long_description: str
    examples: CheckExamples
    suggested_fix: str
    references: list[CheckReference]

    @property
    def is_active(self) -> bool:
        """Whether this check currently contributes to conformance."""
        return self.status is CheckStatus.ACTIVE

    @property
    def is_must(self) -> bool:
        """Whether a failure makes the artifact non-conforming."""
        return self.level is Level.MUST


class CheckProvenance(BaseModel):
    """Provenance record written by scripts/sync_checks.py."""

    model_config = ConfigDict(frozen=True)

    upstream_repo: str
    upstream_path: str
    commit_sha: str
    checklist_version: str
    synced_at: str
    content_sha256: str
    check_count: int
