"""The tier ladder: how a check-v3 tiered check earns its weight.

Weight is a ceiling earned cumulatively (T0 exists, T1 true, T2 covers,
T3 current — scoring-v1). The shares are the committee's provisional
numbers; while T2 is inactive its share is PARKED IN T1 and the T2 rung
is skipped, exactly as scoring-v1 states. Pass/fail derives from
``tier_earned >= conformance_tier``; a rung at or below the conformance
tier that cannot be assessed forfeits the whole check (the Q5 rule: an
unassessed obligation withdraws the verdict), while an unassessable
rung above it merely caps the weight that was ever available.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from miri_framework.engine.findings import CheckOutcome, SkipReason, Violation
from miri_framework.engine.models import CheckDefinition, Tier

#: scoring-v1 shares — committee numbers, provisional, declared once.
TIER_SHARES: Final[dict[Tier, float]] = {
    Tier.T0: 0.2,
    Tier.T1: 0.3,
    Tier.T2: 0.3,
    Tier.T3: 0.2,
}
#: T2 activates at 25 wheels / 10 publishers (scoring-v1); until then
#: its share rides with T1 and the rung is skipped.
T2_ACTIVE: Final[bool] = False


@dataclass(frozen=True)
class Rung:
    """One evaluated tier rung.

    Attributes:
        problems: What failed the rung; empty means it held.
        unassessable: Why it could not be judged, empty when it could.
    """

    problems: tuple[str, ...] = ()
    unassessable: str = ""

    @classmethod
    def held(cls) -> Rung:
        """A rung the artifact clears.

        Returns:
            The passing rung.
        """
        return cls()


def _effective_share(tier: Tier) -> float:
    """One tier's share under the current activation state.

    DELIBERATE DEVIATION from scoring-v2, recorded because it is not
    obvious and must not be "fixed" without reading this.

    scoring-v2 (standard 0.7.0) withdrew v1's PARKED-IN-T1 rule for
    renormalization over the tiers a check declares. Implementing that
    alone is a two-line change and it is arithmetically correct: a check
    declaring T0+T1 and earning T0 should score 0.2/(0.2+0.3) = 0.40,
    where folding a parked T2's share into T1 gives 0.2/(0.2+0.6) = 0.25.

    It cannot be shipped, because it contradicts another document of the
    same standard. scoring-v2 sums contributions at full precision and
    rounds only the final percentage, which makes the denominator a
    real number — our own wheel scores a denominator of 56.57 under
    execution — while `lint-report-v1.json` pins
    `scores.effective_denominator` as `"type": "integer"`. A report
    carrying the correct arithmetic fails the standard's own wire
    schema; measured, not assumed.

    Keeping the v1 fold makes every declared ladder sum to 1.0, so the
    denominator stays whole and reports validate. The two rules agree
    wherever a check earns its top tier, which is every tiered check on
    our own wheel, so this has never moved a dogfood pin. It misprices a
    wheel partway up the ladder, and that is the cost being paid.

    Filed upstream; remove this and renormalize the moment the wire
    schema admits a non-integer denominator.

    Args:
        tier: The rung.

    Returns:
        Its share, with a parked T2's folded into T1.
    """
    share = TIER_SHARES[tier]
    if not T2_ACTIVE:
        if tier is Tier.T1:
            return share + TIER_SHARES[Tier.T2]
        if tier is Tier.T2:
            return 0.0
    return share


def climb(
    context_label: str,
    definition: CheckDefinition,
    rungs: Sequence[tuple[Tier, Callable[[], Rung]]],
) -> CheckOutcome:
    """Evaluate a tiered check bottom-up and price the result.

    Args:
        context_label: Where violations point (the artifact label).
        definition: The check, carrying tiers and conformance_tier.
        rungs: (tier, evaluator) pairs in ladder order; T2 entries are
            skipped while inactive.

    Returns:
        The outcome: tier_earned, the earned and assessable weight
        shares, and pass/fail derived against the conformance tier.
    """
    conformance = definition.conformance_tier
    earned_share = 0.0
    # Shares renormalize over the DECLARED ladder: a check declaring
    # only T0/T1 carries its whole weight on those rungs. This is what
    # keeps lint-report-v1's `effective_denominator: integer` true —
    # the wire schema pinned the semantics.
    declared_total = sum(_effective_share(tier) for tier, _ in rungs)
    scale = 1.0 / declared_total if declared_total else 1.0
    assessable_share = declared_total * scale
    tier_earned: Tier | None = None
    failing: list[Violation] = []

    for tier, evaluate in rungs:
        if tier is Tier.T2 and not T2_ACTIVE:
            continue
        rung = evaluate()
        if rung.unassessable:
            if tier.rank <= conformance.rank:
                # The obligation itself went unassessed: forfeit.
                return CheckOutcome.skipped(
                    definition, SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
                )
            # Above the obligation: that weight was never on offer.
            assessable_share -= _effective_share(tier) * scale
            continue
        if rung.problems:
            failing = [
                Violation.for_check(definition, problem, location=context_label)
                for problem in rung.problems
            ]
            break
        earned_share += _effective_share(tier) * scale
        tier_earned = tier

    passed = tier_earned is not None and tier_earned.rank >= conformance.rank
    if passed:
        return CheckOutcome(
            check_id=definition.id,
            status=CheckOutcome.passed(definition).status,
            tier_earned=tier_earned,
            earned_share=round(earned_share, 4),
            assessable_share=round(assessable_share, 4),
        )
    outcome = CheckOutcome.failed(
        definition,
        failing
        or [
            Violation.for_check(
                definition,
                "tier ladder ended below the conformance tier",
                location=context_label,
            )
        ],
    )
    return outcome.model_copy(
        update={
            "tier_earned": tier_earned,
            "earned_share": round(earned_share, 4),
            "assessable_share": round(assessable_share, 4),
        }
    )
