"""Typed models for the committee-owned MIRI Standard check definitions.

These model the check-v1.json schema. The definitions themselves are vendored
verbatim under data/ by scripts/sync_checks.py and MUST NOT be edited locally:
severity and violation units are assigned by the standard, never by this
implementation. Disagreements are filed as issues against the upstream check
file, not patched here.
"""

from __future__ import annotations

from enum import Enum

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
        """Numeric value of this severity.

        Returns:
            The standard's numeric value, 1 (LOW) through 5 (CRITICAL).
        """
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


class Requirement(str, Enum):
    """Operating capability a check needs beyond the target's baseline mode.

    Committee-assigned in the definitions. A linter lacking a listed
    capability MUST skip the check (forfeited, reported) with the fixed
    reason; a linter satisfying them MUST NOT skip. Absent/empty means the
    check is computable from the artifact alone.
    """

    NETWORK = "network"
    PREVIOUS_RELEASE = "previous-release"
    EXECUTION = "execution"


class SeveritySpec(BaseModel):
    """Severity block of a check definition.

    Attributes:
        default: Committee-assigned severity of each violation of the check.
        violation_unit: What counts as ONE violation (the countable unit).
        population_unit: Committee-defined countable population for
            per-instance checks; None for per-artifact singletons.
    """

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
    """Concrete violation / compliant examples from the definition.

    Attributes:
        violation: A concrete example of the check failing.
        compliant: What the conforming state looks like.
    """

    model_config = ConfigDict(frozen=True)

    violation: str
    compliant: str


class CheckReference(BaseModel):
    """One entry of the definition's standards trail.

    Attributes:
        title: Human-readable reference title.
        url: Location of the referenced document.
        type: "spec" (Miri document) or "external" (PEP, RFC, etc.).
    """

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    type: str


class CheckUrls(BaseModel):
    """Canonical locations of a check definition.

    Embedded in the definition so linter reports can link both the
    committee-owned YAML and the published HTML page without deriving them.

    Attributes:
        definition: The committee-owned YAML definition on GitHub.
        html: The published HTML page for the check.
    """

    model_config = ConfigDict(frozen=True)

    definition: str = Field(default="")
    html: str = Field(default="")


class CheckDefinition(BaseModel):
    """One committee-owned check definition (check-v1.json).

    Attributes:
        id: Stable check ID (MIRI-PY-NNN); never renumbered.
        name: Short human-readable name.
        target: Artifact type the check applies to (python-wheel).
        status: active, or withdrawn (weight redistributed).
        added_in: Checklist version that introduced the check.
        withdrawn_in: Checklist version that withdrew it, when withdrawn.
        level: MUST (failure ⇒ non-conforming) or SHOULD.
        category: Checklist category the check belongs to.
        weight: Conformance points (all active weights sum to 100).
        conditional: Whether an absent trigger scores full weight.
        requirements: Capabilities needed beyond static analysis.
        severity: Committee severity, violation unit, population unit.
        short_description: One-line statement of what is verified.
        long_description: Rationale and full definition.
        rationale: Why the committee considers the check load-bearing.
        fires_when: Concrete trigger conditions a conforming linter raises
            this check for — the normative firing clauses.
        remediation: Ordered steps to resolve violations.
        examples: Violation and compliant examples.
        suggested_fix: How to resolve a violation.
        references: Standards trail the check derives from.
        urls: Canonical locations of the definition (YAML + HTML page).
    """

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
    requirements: list[Requirement] = Field(default_factory=list)
    severity: SeveritySpec
    short_description: str
    long_description: str
    rationale: str = Field(default="")
    fires_when: list[str] = Field(default_factory=list)
    remediation: list[str] = Field(default_factory=list)
    examples: CheckExamples
    suggested_fix: str
    references: list[CheckReference]
    urls: CheckUrls = Field(default_factory=CheckUrls)

    @property
    def is_active(self) -> bool:
        """Whether this check currently contributes to conformance.

        Returns:
            True when status is active.
        """
        return self.status is CheckStatus.ACTIVE

    @property
    def is_must(self) -> bool:
        """Whether a failure makes the artifact non-conforming.

        Returns:
            True when the check level is MUST.
        """
        return self.level is Level.MUST


class CheckProvenance(BaseModel):
    """Provenance record written by scripts/sync_checks.py.

    Attributes:
        upstream_repo: The standard repository the mirror came from.
        upstream_path: Path of the checks directory in that repository.
        commit_sha: Pinned upstream commit the mirror was synced at.
        checklist_version: Checklist version of the synced definitions.
        synced_at: UTC timestamp of the sync.
        content_sha256: Hash over the schema plus all definition files.
        check_count: Number of definition files in the mirror.
    """

    model_config = ConfigDict(frozen=True)

    upstream_repo: str
    upstream_path: str
    commit_sha: str
    checklist_version: str
    synced_at: str
    content_sha256: str
    check_count: int
