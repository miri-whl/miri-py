"""Typed models for the canonical MIRI Standard check definitions.

These model the standard's check schema. The definitions themselves ship in the
standard's own `miri_standard_checks` package and MUST NOT be edited locally:
severity and violation units are assigned by the standard, never by this
implementation. Disagreements are filed as issues against the upstream check
file, not patched here.
"""

from __future__ import annotations

from enum import Enum, StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

#: How a check id is written, whatever its family. The families are the
#: standard's to name, and every id here comes from one of its definitions, so
#: this lists none: a list went out of date when the standard added a family.
CHECK_ID_PATTERN: Final[str] = r"^MIRI-[A-Z]+-\d{3}$"


class Severity(str, Enum):
    """Standard-assigned severity of one violation of a check."""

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


class Tier(str, Enum):
    """The 0.6.0 substance tiers (check-v3): weight is a ceiling
    earned cumulatively — exists, true, covers, current."""

    T0 = "T0"
    T1 = "T1"
    T2 = "T2"
    T3 = "T3"

    @property
    def rank(self) -> int:
        """This tier's position in the ladder.

        Returns:
            0 for T0 through 3 for T3.
        """
        return int(self.value[1])


class Level(str, Enum):
    """Conformance level: MUST failures make the artifact non-conforming."""

    MUST = "MUST"
    SHOULD = "SHOULD"

    @property
    def initial(self) -> str:
        """The single-letter form the narrow report columns use.

        Two renderers wrote `definition.level.value[0]` — a bare index
        into an enum value, which is a spelling of "M" that only works
        while no two levels share a first letter.

        Returns:
            "M" or "S".
        """
        return self.value[0]


class CheckStatus(str, Enum):
    """Withdrawn checks keep their file and ID; weight is redistributed."""

    ACTIVE = "active"
    WITHDRAWN = "withdrawn"


class Requirement(str, Enum):
    """Operating capability a check needs beyond the target's baseline mode.

    Standard-assigned in the definitions. A linter lacking a listed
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
        default: Standard-assigned severity of each violation of the check.
        violation_unit: What counts as ONE violation (the countable unit).
        population_unit: Standard-defined countable population for
            per-instance checks; None for per-artifact singletons.
    """

    model_config = ConfigDict(frozen=True)

    default: Severity
    violation_unit: str
    # Standard-defined countable population for per-instance checks (e.g.
    # "all example files listed in the examples manifest").
    # When present, a conforming report MUST carry `population` for the
    # check's outcome; when absent, it MUST be omitted — denominators are
    # never invented by the implementation.
    population_unit: str | None = None

    def population(self, count: int) -> int | None:
        """The population an outcome of this check reports.

        Args:
            count: How many of the unit the check looked at.

        Returns:
            The count, or None when the standard defines no population
            for the check, so the report leaves it out.
        """
        return count if self.population_unit is not None else None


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
    canonical YAML and the published HTML page without deriving them.

    Attributes:
        definition: The canonical YAML definition on GitHub.
        html: The published HTML page for the check.
    """

    model_config = ConfigDict(frozen=True)

    definition: str = Field(default="")
    html: str = Field(default="")


class CheckScoring(StrEnum):
    """How a check participates in the conformance score.

    `weight: 0` already meant "extension check", and one value cannot
    mean two things — which is why the standard added this field rather
    than overloading the weight. v2 couples the two: a `gate` check
    carries weight 0 and MUST level, enforced in the schema itself.
    """

    SCORED = "scored"
    GATE = "gate"


class CheckDefinition(BaseModel):
    """One canonical check definition (check-v2.json).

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
        conditional: Whether the check applies only when its trigger is
            present. Since 0.5.0 an absent trigger means the check is
            EXCLUDED from both sides of the score, not awarded its
            weight — the reversal that release calls breaking.
        scoring: Whether the check is measured or merely gates.
        requirements: Capabilities needed beyond static analysis.
        severity: Standard severity, violation unit, population unit.
        short_description: One-line statement of what is verified.
        long_description: Rationale and full definition.
        rationale: Why the standard considers the check load-bearing.
        fires_when: Concrete trigger conditions a conforming linter raises
            this check for — the normative firing clauses.
        remediation: Ordered steps to resolve violations.
        examples: Violation and compliant examples.
        suggested_fix: How to resolve a violation.
        references: Standards trail the check derives from.
        urls: Canonical locations of the definition (YAML + HTML page).
        schema_url: The interpretation contract the definition declares.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    id: str = Field(pattern=CHECK_ID_PATTERN)
    name: str
    target: str
    status: CheckStatus
    added_in: str
    withdrawn_in: str | None = None
    level: Level
    category: str
    weight: int = Field(ge=0, le=10)
    scoring: CheckScoring = Field(default=CheckScoring.SCORED)
    conditional: bool
    requirements: list[Requirement] = Field(default_factory=list)
    #: check-v3 tier tables: tier name -> its clauses (prose, for the
    #: report and the implementer; the clauses execute in native code).
    tiers: dict[Tier, tuple[str, ...]] | None = None
    #: The tier at which the obligation is satisfied; pass/fail derives
    #: as tier_earned >= conformance_tier. Only meaningful with tiers.
    conformance_tier: Tier = Tier.T1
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
    # v2 requires every definition to declare the interpretation
    # contract it is written against, and requires the value to be
    # exact. That is what makes a semantics change loud: a v2 definition
    # carries a key v1's closed `additionalProperties` rejects, and a v1
    # definition omits a key v2 requires, so a mismatched pairing fails
    # in both directions. Read but not interpreted — the sync script
    # validates the corpus against the vendored schema, which is where
    # the pairing is actually enforced.
    schema_url: str = Field(default="", alias="$schema")

    @property
    def gates(self) -> bool:
        """Whether this check gates conformance rather than scoring it.

        Returns:
            True for a `scoring: gate` check — weight 0 and MUST level,
            an invariant v2 enforces in the schema. It appears in
            `outcomes` and makes a failing artifact non-conforming
            without entering either side of the ratio.
        """
        return self.scoring is CheckScoring.GATE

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

    def needs(self, requirement: Requirement) -> bool:
        """Whether the check asks for a capability beyond static analysis.

        Args:
            requirement: The capability.

        Returns:
            True when the definition lists it.
        """
        return requirement in self.requirements


class CheckProvenance(BaseModel):
    """Provenance record written by scripts/sync_checks.py.

    Attributes:
        upstream_repo: The standard repository the mirror came from.
        upstream_path: Path of the checks directory in that repository.
        commit_sha: Pinned upstream commit the mirror was synced at.
        standard_version: The MIRI Standard release the pin belongs to
            (0.5.0 at `6f4493c`). Distinct from `checklist_version`,
            which is the checklist's own stamp inside that release
            (0.2-draft) — a report naming one number must say which.
        checklist_version: Checklist version of the synced definitions.
        synced_at: UTC timestamp of the sync.
        content_sha256: Hash over the schema plus all definition files.
        check_count: Number of definition files in the mirror.
    """

    model_config = ConfigDict(frozen=True)

    upstream_repo: str
    upstream_path: str
    commit_sha: str
    standard_version: str = ""
    checklist_version: str
    synced_at: str
    content_sha256: str
    check_count: int
