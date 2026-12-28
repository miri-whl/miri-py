"""The tier ladder: how a check-v3 tiered check earns its weight.

Weight is a ceiling earned cumulatively (T0 exists, T1 true, T2 covers,
T3 current — scoring-v1). The shares are the committee's provisional
numbers. Pass/fail derives from ``tier_earned >= conformance_tier``.

Liveness is per run (0.7.3). A tier leaves the ladder when it is parked
awaiting corpus calibration, or when this run cannot judge it at all and
it sits above the conformance tier; the shares then renormalize over
what is left. A rung at or below the conformance tier that cannot be
assessed is different in kind and forfeits the whole check — the Q5
rule, that an unassessed obligation withdraws the verdict.

The consequence worth stating plainly: earning the top tier that was
LIVE takes full weight, so our own missing capability never becomes the
publisher's discount, while stopping short of a tier this run could have
measured takes part of the weight, which is what a schedule is for.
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
#: it leaves the ladder and the rung is skipped.
T2_ACTIVE: Final[bool] = False

#: A tiered check that applied contributes its whole integer weight to
#: the score denominator; tiers move only the numerator (0.7.3).
_FULL_WEIGHT: Final[float] = 1.0

#: No share is ever exactly zero, so an empty live ladder is the only
#: way to divide by nothing.
_NOTHING_LIVE: Final[float] = 0.0


@dataclass(frozen=True)
class Problem:
    """One rung failure that knows where it happened.

    A rung reported plain strings, so every violation a tiered check
    produced was stamped with the artifact's own name. MIRI-PY-015
    knows exactly which example failed and said so on each violation it
    built; the ladder then replaced all of them with the wheel
    filename. A producer with 72 examples got 72 findings that each
    said "the wheel", and had to re-run every one by hand to find out
    which (miri-py #46).

    Attributes:
        message: What failed.
        location: Where, as a reader can act on it. Empty falls back to
            the artifact label, which is right for a defect that is
            genuinely about the whole artifact.
    """

    message: str = ""
    location: str = ""


@dataclass(frozen=True)
class Rung:
    """One evaluated tier rung.

    Attributes:
        problems: What failed the rung; empty means it held. A plain
            string is a problem about the artifact; a `Problem` carries
            its own location.
        unassessable: Why it could not be judged, empty when it could.
    """

    problems: tuple[str | Problem, ...] = ()
    unassessable: str = ""
    #: WHY it could not be judged, on the wire. The ladder reported
    #: `previous_release_unavailable` for every unassessable obligation
    #: tier, which was true only because nothing else could make one
    #: unassessable yet. The first other cause — a declared dependency
    #: this linter never installed (miri-py #42) — would have rendered
    #: as "re-run with --previous-release" on a run that had no use for
    #: a previous release.
    reason: SkipReason = SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
    #: Required on a NOT_IMPLEMENTED forfeit, which describes a gap in
    #: this linter rather than in the artifact.
    blocker: str = ""
    #: What clearing this rung established, where "it held" does not say
    #: enough to act on. MIRI-PY-015's T1 held identically whether 3 of
    #: 74 examples ran or all 74 did (miri-py #50). Carried onto the
    #: outcome, reported, never scored.
    evidence: str = ""

    @classmethod
    def held(cls, evidence: str = "") -> Rung:
        """A rung the artifact clears.

        Args:
            evidence: What clearing it established, when the bare
                verdict does not say enough to judge it by.

        Returns:
            The passing rung.
        """
        return cls(evidence=evidence)

    @classmethod
    def unimplemented(cls, blocker: str) -> Rung:
        """A rung this linter could not judge, for a gap of its own.

        Args:
            blocker: What the linter would need to judge it.

        Returns:
            The unassessable rung, which forfeits with that blocker when
            it is the obligation.
        """
        return cls(
            unassessable=blocker,
            reason=SkipReason.NOT_IMPLEMENTED,
            blocker=blocker,
        )

    def forfeit(self, definition: CheckDefinition) -> CheckOutcome:
        """The check withdrawn, because this rung was its obligation.

        Args:
            definition: The check.

        Returns:
            A skip with the reason this rung gave rather than a fixed one.
        """
        if self.reason is SkipReason.NOT_IMPLEMENTED:
            return CheckOutcome.unimplemented(
                definition, blocker=self.blocker or self.unassessable
            )
        return CheckOutcome.skipped(definition, self.reason)


def _parked(tier: Tier) -> bool:
    """Whether a tier is inactive for every run, not just this one.

    A parked tier is not live: it leaves the ladder entirely, and
    `climb`'s renormalization over what remains does the rest. This once
    folded a parked T2's share into T1 — scoring-v1's PARKED-IN-T1 rule,
    withdrawn by scoring-v2 at standard 0.7.0.

    Args:
        tier: The rung.

    Returns:
        True while the tier awaits corpus calibration.
    """
    return tier is Tier.T2 and not T2_ACTIVE


def _require_full_ladder(
    definition: CheckDefinition,
    rungs: Sequence[tuple[Tier, Callable[[], Rung]]],
) -> None:
    """Fail loudly when an implementation omits a live declared tier.

    Every tiered implementation here supplies T0, T1 and T3 and none
    supplies T2, which is correct only for as long as T2 is parked:
    `climb` renormalizes over the rungs it is HANDED, so the day T2
    activates, a check declaring it without a rung for it would be
    graded as though coverage were not part of its ladder — silently,
    and in its favour. That is the failure mode the tier schedule exists
    to prevent, so it should be a crash and not a discount.

    Args:
        definition: The check, carrying its declared tiers.
        rungs: What the implementation supplied.

    Raises:
        ValueError: A declared, live tier has no rung, or a rung names a
            tier the definition does not declare.
    """
    if not definition.tiers:
        return
    declared = tuple(tier for tier in definition.tiers if not _parked(tier))
    supplied = tuple(tier for tier, _ in rungs if not _parked(tier))
    if declared == supplied:
        return
    raise ValueError(
        f"{definition.id} declares live tiers "
        f"{[tier.value for tier in declared]} but its implementation supplies "
        f"{[tier.value for tier in supplied]} — a live tier without a rung "
        f"would leave its share out of the ladder and inflate the score"
    )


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

    Raises:
        ValueError: The rungs do not cover the tiers the definition
            declares. This is a defect in the check implementation, not
            a fact about the artifact, so it raises rather than grading.
    """
    _require_full_ladder(definition, rungs)
    conformance = definition.conformance_tier
    # The ladder starts as every tier the check declares that is not
    # parked, and shrinks as this run finds tiers it cannot judge. What
    # remains is the per-check SHARE denominator — the only denominator
    # tier arithmetic touches. The SCORE denominator is the sum of
    # integer weights, computed elsewhere, and a check that applied
    # contributes its whole weight to it whatever tier it earns.
    live_total = sum(TIER_SHARES[tier] for tier, _ in rungs if not _parked(tier))
    earned_raw = 0.0
    unassessable: list[Tier] = []
    tier_earned: Tier | None = None
    failing: list[Violation] = []
    evidence: list[str] = []

    for tier, evaluate in rungs:
        if _parked(tier):
            continue
        rung = evaluate()
        if rung.unassessable:
            if tier.rank <= conformance.rank:
                # The obligation itself went unassessed.
                return rung.forfeit(definition)
            # Above the obligation, an unmeasurable tier drops out of
            # this run's ladder exactly as a parked one does, and the
            # rest renormalizes over what is left. So a check reaching
            # the top tier that WAS live takes its full weight, while
            # one that stops short of a tier this run could have
            # measured takes part of it — which is the whole point of a
            # schedule. The alternative we proposed, crediting full
            # weight whenever the check applied, cannot tell those two
            # apart, and docking the publisher for OUR missing
            # capability would turn a forfeit into a discount.
            live_total -= TIER_SHARES[tier]
            unassessable.append(tier)
            continue
        if rung.problems:
            failing = [
                Violation.for_check(
                    definition,
                    problem.message if isinstance(problem, Problem) else problem,
                    location=(
                        problem.location or context_label
                        if isinstance(problem, Problem)
                        else context_label
                    ),
                )
                for problem in rung.problems
            ]
            break
        earned_raw += TIER_SHARES[tier]
        tier_earned = tier
        if rung.evidence:
            # Kept per rung rather than overwritten: two tiers can each
            # have something to report, and the ladder rebuilds the
            # outcome from scratch, so anything a rung learned is lost
            # unless it is carried here (miri-py #50).
            evidence.append(rung.evidence)

    # Rungs above a failure are never evaluated, so they stay live: we
    # cannot report a tier unassessable without having tried it, and
    # claiming one would hand back weight the run never measured.
    # Carried at FULL precision. scoring-v2 is explicit that contributions
    # are summed unrounded and the final percentage is rounded half-up
    # once, "because rounding per check and then summing is a different
    # number" — and the scorer sums exactly what this hands it. We rounded
    # to four decimals, then to six; six is wrong for the same reason four
    # was. Rounding belongs at the wire, where it is display.
    # `min` guards the Pydantic bound, not the arithmetic: 0.2 + 0.3 + 0.2
    # is 0.7000000000000001 in binary, so a full ladder can divide out a
    # hair above 1.0 and trip `le=1.0` on a check that earned everything.
    earned = (
        min(_FULL_WEIGHT, earned_raw / live_total)
        if live_total > _NOTHING_LIVE
        else _NOTHING_LIVE
    )
    dropped = tuple(unassessable)

    if tier_earned is not None and tier_earned.rank >= conformance.rank:
        return CheckOutcome(
            check_id=definition.id,
            status=CheckOutcome.passed(definition).status,
            tier_earned=tier_earned,
            earned_share=earned,
            assessable_share=_FULL_WEIGHT,
            tiers_unassessable=dropped,
            evidence="; ".join(evidence),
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
            "earned_share": earned,
            "assessable_share": _FULL_WEIGHT,
            "tiers_unassessable": dropped,
            "evidence": "; ".join(evidence),
        }
    )
