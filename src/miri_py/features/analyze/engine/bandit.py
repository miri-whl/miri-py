"""What bandit reports, as `analyze-code` and the old linter read it.

The two consumers parsed bandit's JSON two ways, and these records are
where they agree. They lived with the old layered linter, which 0.14.0
deletes, so they moved with `analyze-code`, which keeps using them.
"""

from __future__ import annotations

from collections import Counter
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator


class BanditSeverity(StrEnum):
    """Bandit's closed severity vocabulary (lowercased)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNDEFINED = "undefined"


class BanditIssue(BaseModel):
    """One bandit finding, parsed from the tool's JSON output.

    There were two classes of this name — this one and a second in
    `analyzers/findings/documents.py` — and both were live on one call
    path: the security analyzer produced the other, `SecurityAssessment`
    declared this one, and pydantic compares by class identity. An empty
    findings list validated, which is why it never showed locally; the
    first real bandit finding raised "Input should be a valid dictionary
    or instance of BanditIssue" about an instance of BanditIssue. That
    made `miri lint` crash on any machine where bandit is installed and
    reports something.

    This is the survivor because its severity is the closed vocabulary
    rather than a bare lowercased string: an unrecognised severity lands
    in UNDEFINED and is counted, where the other silently matched no
    bucket at all.

    Attributes:
        filename: File the issue was found in.
        line_number: 1-indexed line of the finding.
        test_name: Bandit test that fired (e.g. ``try_except_pass``).
        issue_severity: Bandit severity, normalized to the closed set.
        issue_text: Bandit's human-readable description.
    """

    # `extra="ignore"` comes from the model this absorbed: bandit reports
    # more per finding than is read here, and the field names are
    # bandit's own, so a raw report entry parses itself.
    model_config = ConfigDict(frozen=True, extra="ignore")

    filename: str = Field(default="")
    line_number: int = Field(default=0, ge=0)
    test_name: str = Field(default="")
    issue_severity: BanditSeverity = Field(default=BanditSeverity.UNDEFINED)
    issue_text: str = Field(default="")

    @field_validator("issue_severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: JsonValue) -> JsonValue:
        """Map unknown or empty tool severities to UNDEFINED.

        Args:
            value: The raw severity from bandit's JSON output.

        Returns:
            A member value of BanditSeverity.
        """
        if isinstance(value, str) and value.lower() in set(BanditSeverity):
            return value.lower()
        return BanditSeverity.UNDEFINED


class BanditOutput(BaseModel):
    """bandit's JSON report, as this project reads it.

    `report.get("results", [])` was the one string key standing between
    the report and a typed walk over it.

    Named `BanditReport` until it collided with the CLI's report of the
    same name — the two were unrelated models one import line apart, and
    their sibling classes had already crashed `miri lint` for exactly
    that reason. This one is the tool's document; the other is ours.

    Two consumers parsed this stdout and counted severities two ways:
    the security analyzer through `BanditIssue`, whose severity is the
    closed lowercase vocabulary, and the `analyze-code` command with a
    raw `== "HIGH"` against bandit's own casing. Both now count here.

    Attributes:
        results: One record per finding, parsed.
        raw_results: The same records untouched. `analyze-code`
            republishes bandit's entries verbatim, extra keys and all,
            so the raw form is carried beside the parsed one rather than
            re-read from the document with a string key.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    results: list[BanditIssue] = Field(default_factory=list)
    raw_results: list[JsonValue] = Field(
        default_factory=list, validation_alias="results"
    )

    def severity_counts(self) -> Counter[BanditSeverity]:
        """How many findings landed at each severity.

        Returns:
            A count per severity. An unrecognised severity is counted
            under UNDEFINED rather than dropped, which is the whole
            reason the severity is an enum and not a string.
        """
        return Counter(issue.issue_severity for issue in self.results)

    def count(self, severity: BanditSeverity) -> int:
        """How many findings at one severity.

        Args:
            severity: The severity to count.

        Returns:
            The number of findings bandit reported at it.
        """
        return sum(1 for issue in self.results if issue.issue_severity is severity)
