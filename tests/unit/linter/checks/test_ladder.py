"""Unit tests for the tier ladder's per-run liveness arithmetic (0.7.3).

These encode the committee's own worked table rather than our reading of
it, because our reading was wrong twice. The first time we folded a
parked T2's share into T1 (scoring-v1's PARKED-IN-T1 rule) long after
scoring-v2 withdrew it. The second time we credited a tiered check its
full weight whenever it merely applied — which cannot distinguish a
check that reached the top tier available to it from one that stopped
short of a tier this run could have measured, and quietly over-credits
every instance of the latter.

The table below is the committee's, for a weight-5 check declaring
T0-T3 with T2 parked and the conformance tier at T1. `MIRI-PY-014` is
that check, so the test reads the definition off the registry instead of
constructing one: a fixture we build ourselves could agree with a wrong
implementation by construction, which is the failure mode this whole
file exists to catch.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pytest

from miri_framework.engine.findings import CheckOutcome
from miri_framework.engine.models import CheckDefinition, Tier
from miri_py.features.score.engine import OutcomeStatus, SkipReason, get_registry
from miri_py.features.score.engine.implementations._ladder import Rung, climb

#: A rung that cannot be judged at all, as against one that was judged
#: and failed. The distinction is the whole subject of this file.
UNASSESSABLE: Rung = Rung(unassessable="no previous release to compare")
FAILED: Rung = Rung(problems=("the claim does not hold",))

#: The committee's worked example is a SHAPE, not an id: weight 5,
#: declaring T0-T3, graded at T1. MIRI-PY-014 and 015 are both that
#: shape, and the arithmetic cannot tell them apart — so the tests select
#: on the shape and assert one exists, rather than spelling an id the
#: standard is free to renumber.
WORKED_EXAMPLE_TIERS: tuple[Tier, ...] = (Tier.T0, Tier.T1, Tier.T2, Tier.T3)
WORKED_EXAMPLE_WEIGHT: int = 5

#: The weight the standard gives its shorter-ladder tiered checks, used
#: only to select one — no arithmetic below depends on the number.
_LIGHT_WEIGHT: int = 2


def _check_shaped(tiers: tuple[Tier, ...], weight: int) -> CheckDefinition:
    """The active check with exactly this declared ladder and weight.

    Args:
        tiers: The tiers the check must declare, in order.
        weight: Its integer weight.

    Returns:
        The lowest-numbered match, so the selection is deterministic.
    """
    matches = sorted(
        (
            check
            for check in get_registry().active()
            if tuple(check.tiers or ()) == tiers and check.weight == weight
        ),
        key=lambda check: check.id,
    )
    assert matches, (
        f"no active check declares {[tier.value for tier in tiers]} at "
        f"weight {weight} — the tier arithmetic below has nothing to test"
    )
    return matches[0]


@pytest.fixture(name="definition")
def _definition() -> CheckDefinition:
    """The committee's worked-example check, as the standard defines it.

    Returns:
        A weight-5 check declaring T0-T3 and graded at T1.
    """
    definition = _check_shaped(WORKED_EXAMPLE_TIERS, WORKED_EXAMPLE_WEIGHT)
    assert definition.conformance_tier is Tier.T1
    return definition


def _ladder(
    t1: Rung = Rung(), t3: Rung = Rung()
) -> Sequence[tuple[Tier, Callable[[], Rung]]]:
    """A full T0-T3 ladder with two rungs under the test's control.

    Args:
        t1: What the T1 rung does.
        t3: What the T3 rung does.

    Returns:
        (tier, evaluator) pairs in ladder order.
    """
    return [
        (Tier.T0, Rung.held),
        (Tier.T1, lambda: t1),
        (Tier.T2, Rung.held),
        (Tier.T3, lambda: t3),
    ]


def _weight(definition: CheckDefinition, outcome: CheckOutcome) -> float:
    """What this outcome actually contributes to the score numerator.

    Shares are only meaningful once multiplied back by the integer
    weight, which is where a rounding choice shows up: four decimals on
    the share read 3.5715 for the committee's 3.5714.

    Args:
        definition: The check, carrying the integer weight.
        outcome: The climbed outcome.

    Returns:
        The earned weight.
    """
    return definition.weight * outcome.earned_share


class TestAGapInThisLinter:
    """A rung this linter could not judge for want of something of its own."""

    def test_the_obligation_forfeits_with_its_blocker(
        self, definition: CheckDefinition
    ) -> None:
        """At the conformance tier the check withdraws, and says why.

        Args:
            definition: The worked-example check, graded at T1.
        """
        outcome = climb("pkg", definition, _ladder(t1=Rung.unimplemented("no probe")))

        assert outcome.skip_reason is SkipReason.NOT_IMPLEMENTED
        assert outcome.blocker == "no probe"

    def test_above_the_obligation_the_tier_leaves_the_ladder(
        self, definition: CheckDefinition
    ) -> None:
        """Above the conformance tier it costs the publisher nothing.

        Args:
            definition: The worked-example check, graded at T1.
        """
        outcome = climb("pkg", definition, _ladder(t3=Rung.unimplemented("no probe")))

        assert outcome.is_passed()
        assert _weight(definition, outcome) == pytest.approx(5.0, abs=1e-4)


class TestTheCommitteesTable:
    """The three rows the committee published, to the digit."""

    def test_a_tier_this_run_cannot_judge_leaves_the_ladder(
        self, definition: CheckDefinition
    ) -> None:
        """T3 unassessable, T1 earned: full weight, and the drop is named.

        The capability that is missing here is OURS, not the publisher's.
        Docking them for it would turn a forfeit into a discount, so the
        tier leaves the live set and the shares renormalize over what
        remains — exactly as they do for a parked tier.
        """
        outcome = climb("pkg", definition, _ladder(t3=UNASSESSABLE))

        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.tier_earned is Tier.T1
        assert _weight(definition, outcome) == pytest.approx(5.0, abs=1e-4)
        assert outcome.tiers_unassessable == (Tier.T3,)

    def test_a_tier_that_could_have_been_measured_docks_the_weight(
        self, definition: CheckDefinition
    ) -> None:
        """T3 assessable but unreached: partial weight.

        This is the row our second reading got wrong, and the row that
        `example-lies-1.1.0` produces — so it would have surfaced on the
        committee's next fixture run rather than in review. A schedule
        that pays full weight for stopping at T1 is not a schedule.
        """
        outcome = climb("pkg", definition, _ladder(t3=FAILED))

        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.tier_earned is Tier.T1
        assert _weight(definition, outcome) == pytest.approx(3.5714, abs=1e-4)
        assert outcome.tiers_unassessable == ()

    def test_reaching_the_top_of_a_full_ladder_earns_all_of_it(
        self, definition: CheckDefinition
    ) -> None:
        """T3 assessable and earned: full weight, nothing dropped."""
        outcome = climb("pkg", definition, _ladder())

        assert outcome.status is OutcomeStatus.PASSED
        assert outcome.tier_earned is Tier.T3
        assert _weight(definition, outcome) == pytest.approx(5.0, abs=1e-4)
        assert outcome.tiers_unassessable == ()

    def test_the_two_full_weight_rows_are_distinguishable(
        self, definition: CheckDefinition
    ) -> None:
        """Rows 1 and 3 price identically, so the report must separate them.

        Both earn 5.0, and `earned_share` alone cannot say that one of
        them was never offered the top tier. `tiers_unassessable` is the
        only field that distinguishes them, which is why the committee
        required it rather than leaving it optional.
        """
        dropped = climb("pkg", definition, _ladder(t3=UNASSESSABLE))
        complete = climb("pkg", definition, _ladder())

        assert dropped.earned_share == complete.earned_share
        assert dropped.tiers_unassessable != complete.tiers_unassessable
        assert "T3 not assessable" in dropped.detail()
        assert "not assessable" not in complete.detail()


class TestTheObligationItself:
    """Q5: an unassessed obligation withdraws the verdict."""

    def test_an_unassessable_conformance_tier_forfeits_the_check(
        self, definition: CheckDefinition
    ) -> None:
        """A tier at the conformance boundary is not droppable.

        Above the boundary an unjudgeable tier is a ceiling we could not
        reach and costs nothing. AT the boundary it is the obligation
        being graded, and there is no honest grade to give.
        """
        outcome = climb("pkg", definition, _ladder(t1=UNASSESSABLE))

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        assert outcome.tiers_unassessable == ()

    def test_a_forfeit_is_never_reported_as_a_dropped_tier(
        self, definition: CheckDefinition
    ) -> None:
        """The two paths must not be confusable by a reader or a scorer.

        A forfeit removes the check's whole weight from the denominator;
        a dropped tier leaves it there in full. Reporting the first as
        the second would hand back weight nothing measured.
        """
        forfeited = climb("pkg", definition, _ladder(t1=UNASSESSABLE))

        assert forfeited.disposition().value == "forfeited"
        assert forfeited.tier_earned is None


class TestWhatTheRunNeverTried:
    """Rungs above a failure are unevaluated, and stay live."""

    def test_a_failure_below_leaves_higher_tiers_in_the_denominator(
        self, definition: CheckDefinition
    ) -> None:
        """T1 fails, so T3 is never tried and cannot be called unjudgeable.

        Claiming it would shrink the ladder on the strength of an
        evaluator we never ran, and hand back weight on a check that
        failed its obligation.
        """
        outcome = climb("pkg", definition, _ladder(t1=FAILED, t3=UNASSESSABLE))

        assert outcome.status is OutcomeStatus.FAILED
        assert outcome.tier_earned is Tier.T0
        assert outcome.tiers_unassessable == ()
        # T0 of a live T0/T1/T3 ladder: 0.2 / 0.7 of weight 5.
        assert _weight(definition, outcome) == pytest.approx(1.4286, abs=1e-4)

    def test_the_whole_weight_stays_applicable_whatever_tier_is_earned(
        self, definition: CheckDefinition
    ) -> None:
        """Tier arithmetic moves the numerator only.

        `assessable_share` is what multiplies the integer weight into the
        score denominator. Capping it by a tier fraction is what made our
        `effective_denominator` non-integral, which `lint-report-v1`
        forbids.
        """
        for ladder in (_ladder(), _ladder(t3=FAILED), _ladder(t3=UNASSESSABLE)):
            assert climb("pkg", definition, ladder).assessable_share == 1.0


class TestShorterLadders:
    """A check that declares fewer tiers carries its weight on those."""

    def test_a_two_tier_check_earns_everything_at_its_top(self) -> None:
        """A check declaring T0/T1 only makes T1 full weight.

        Renormalizing over the DECLARED ladder rather than all four
        tiers is what makes this true; against a fixed four-tier
        denominator such a check could never exceed half its weight.
        MIRI-PY-007 is the instance the standard currently ships.
        """
        definition = _check_shaped((Tier.T0, Tier.T1), WORKED_EXAMPLE_WEIGHT)

        outcome = climb("pkg", definition, [(Tier.T0, Rung.held), (Tier.T1, Rung.held)])

        assert outcome.tier_earned is Tier.T1
        assert outcome.earned_share == 1.0

    def test_a_parked_tier_is_dropped_without_being_reported(self) -> None:
        """T2 is parked for every run, so it is not a per-run drop.

        `tiers_unassessable` describes what THIS run could not judge, so
        a reader can tell whether the ladder was shortened by their
        artifact's circumstances or by ours. A tier parked for everyone
        pending corpus calibration is neither, and belongs in the
        standard's own notes rather than every outcome.
        """
        definition = _check_shaped((Tier.T0, Tier.T1, Tier.T2), _LIGHT_WEIGHT)

        outcome = climb(
            "pkg",
            definition,
            [(Tier.T0, Rung.held), (Tier.T1, Rung.held), (Tier.T2, Rung.held)],
        )

        assert outcome.tier_earned is Tier.T1
        assert outcome.earned_share == 1.0
        assert outcome.tiers_unassessable == ()


class TestTheLadderMustBeComplete:
    """A live declared tier without a rung is a crash, not a discount."""

    def test_an_omitted_live_tier_is_refused(self, definition: CheckDefinition) -> None:
        """Dropping T1 from the rungs must not quietly reprice the check.

        Renormalizing over the rungs we were HANDED is what makes short
        ladders work, and it is also what makes an omission invisible: a
        check graded over T0/T3 alone still reports a tidy full weight.
        """
        with pytest.raises(ValueError, match="declares live tiers"):
            climb("pkg", definition, [(Tier.T0, Rung.held), (Tier.T3, Rung.held)])

    def test_every_tiered_check_the_registry_ships_has_a_full_ladder(self) -> None:
        """The five live implementations satisfy the guard today.

        This is the assertion that the guard is dormant rather than
        wrong: it passes now because T2 is the only declared tier nobody
        supplies a rung for, and T2 is parked.
        """
        tiered = [d for d in get_registry().active() if d.tiers]
        assert len(tiered) == 5, [d.id for d in tiered]
        for check in tiered:
            live = [tier for tier in check.tiers or () if tier is not Tier.T2]
            climb("pkg", check, [(tier, Rung.held) for tier in live])

    def test_activating_t2_would_be_caught_rather_than_absorbed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The day T2 activates, the checks that omit it must fail loudly.

        This is the whole point of the guard, and it cannot be tested by
        waiting for corpus calibration. Every tiered implementation here
        supplies T0/T1/T3 and none supplies T2, so flipping the flag
        without adding those rungs would renormalize over three tiers and
        silently pay each of them the fourth tier's share.
        """
        import miri_py.features.score.engine.implementations._ladder as ladder

        monkeypatch.setattr(ladder, "T2_ACTIVE", True)
        declares_t2 = [
            d for d in get_registry().active() if d.tiers and Tier.T2 in d.tiers
        ]
        assert declares_t2, "no check declares T2; this guard has nothing to protect"

        for check in declares_t2:
            supplied = [
                (tier, Rung.held) for tier in check.tiers or () if tier is not Tier.T2
            ]
            with pytest.raises(ValueError, match="T2"):
                ladder.climb("pkg", check, supplied)
