"""Per-category conformance scores: the "how did each section do?" view.

Split from `scoring.py` when that file crossed the project's 700-line
cap. Sections count by exactly the same rules as the conformance score —
that is the only reason section `earned` values sum to it — so the two
are separate files about one calculation, not two calculations.

Re-exported from `scoring` so the dotted paths callers already use keep
resolving.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from .engine.findings import CheckOutcome, OutcomeStatus, ScoreDisposition
from .engine.registry import CheckRegistry


class SectionScore(BaseModel):
    """One checklist category's contribution to the conformance score.

    Report data for the "how did each section do?" view: earned versus
    possible conformance points per category, under exactly the same
    counting rules as the conformance score (so section earned values always
    sum to the raw conformance score, and possible values sum to 100).

    Attributes:
        category: The checklist category name (canonical).
        earned: Conformance points earned by this category's checks.
        possible: Sum of the category's active check weights.
        passed: Number of checks counted at full weight.
        failed: Number of failed checks.
        skipped: Number of checks a missing capability left unassessed.
        excluded: Number whose condition did not apply. Since 0.5.0 these
            leave both sides of the section ratio, exactly as they leave
            both sides of the conformance score.
    """

    model_config = ConfigDict(frozen=True)

    category: str
    earned: int
    possible: int
    passed: int
    failed: int
    skipped: int
    excluded: int = 0


@dataclass
class _CategoryTally:
    """One category's running totals while `section_scores` walks.

    Was a five-key `dict[str, int]` built from a literal, incremented by
    string key at four sites, and finally splatted into `SectionScore`
    with `**` — so the dict's keys had to match the model's field names
    exactly, with nothing checking that they did.

    Attributes:
        earned: Conformance points earned.
        possible: Points that were available.
        passed: Checks counted at full weight.
        failed: Checks that failed.
        skipped: Checks that forfeited their weight.
    """

    earned: int = 0
    possible: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    excluded: int = 0

    def record(self, weight: int, outcome: CheckOutcome) -> None:
        """Add one check's outcome to the tally.

        Counted by the same rule as the conformance score, which is the
        only reason section earned values sum to it. This still used the
        0.4.0 rule after the score moved on: a not-applicable check
        added its weight to BOTH sides here, so a section reported
        "16/25" where most of those 25 points were never in play — the
        section view asserting a denominator the score had already
        stopped using.

        Args:
            weight: The check's conformance weight.
            outcome: What it reported.
        """
        disposition = outcome.disposition()
        if disposition is ScoreDisposition.EXCLUDED:
            self.excluded += 1
            return
        if disposition is ScoreDisposition.FORFEITED:
            self.skipped += 1
            return

        self.possible += weight
        if outcome.status is OutcomeStatus.PASSED:
            self.earned += weight
            self.passed += 1
        elif outcome.status is OutcomeStatus.FAILED:
            self.failed += 1

    def scored(self, category: str) -> SectionScore:
        """This tally as the report publishes it.

        Args:
            category: The category the tally is for.

        Returns:
            Its section score.
        """
        return SectionScore(
            category=category,
            earned=self.earned,
            possible=self.possible,
            passed=self.passed,
            failed=self.failed,
            skipped=self.skipped,
            excluded=self.excluded,
        )


def section_scores(
    outcomes: list[CheckOutcome], registry: CheckRegistry
) -> list[SectionScore]:
    """Aggregate conformance points per checklist category.

    Categories appear in checklist order (the order of the active
    definitions). A conditional check whose trigger is absent counts as
    passed at full weight here, mirroring :func:`conformance_score`.

    Args:
        outcomes: One outcome per active check.
        registry: The vendored definitions supplying categories and weights.

    Returns:
        One entry per category, in checklist order.
    """
    by_id = {outcome.check_id: outcome for outcome in outcomes}
    order: list[str] = []
    tallies: dict[str, _CategoryTally] = {}

    for definition in registry.active():
        outcome = by_id.get(definition.id)
        if outcome is None:
            continue
        if definition.category not in tallies:
            order.append(definition.category)
            tallies[definition.category] = _CategoryTally()
        tallies[definition.category].record(definition.weight, outcome)

    return [tallies[category].scored(category) for category in order]
