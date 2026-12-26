"""Unit tests for the finding model and the two-score engine."""

import pytest
from pydantic import ValidationError

from miri_framework.engine import (
    CheckOutcome,
    CheckRegistry,
    OutcomeStatus,
    SkipReason,
    Violation,
)
from miri_framework.engine.models import Severity
from miri_framework.reporting.presentation import SectionTier
from miri_framework.scoring import (
    ExponentialDecayParameters,
    GradeBand,
    TieredPenaltyParameters,
    conformance_score,
    health_score,
    score,
    section_scores,
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def outcomes_all_passing(registry: CheckRegistry) -> dict:
    """Passing outcomes for every active check, keyed by check id."""
    return {check.id: CheckOutcome.passed(check) for check in registry.active()}


def fail_with_violations(
    registry: CheckRegistry, outcomes: dict, check_id: str, count: int
) -> None:
    """Replace one outcome with a failure carrying `count` violations."""
    definition = registry.get(check_id)
    outcomes[check_id] = CheckOutcome.failed(
        definition,
        [
            Violation.for_check(definition, f"violation {index + 1}")
            for index in range(count)
        ],
    )


@pytest.mark.unit
class TestFindingModel:
    """Violations carry standard IDs and standard severities."""

    def test_violation_stamped_from_definition(self, registry: CheckRegistry):
        """Violation.for_check copies the standard severity, never local."""
        definition = registry.get("MIRI-PY-015")
        violation = Violation.for_check(definition, "examples/advanced.py fails")
        assert violation.check_id == "MIRI-PY-015"
        assert violation.severity is definition.severity.default

    def test_failed_outcome_defaults_to_one_violation(self, registry: CheckRegistry):
        """A failure without explicit violations still carries one."""
        outcome = CheckOutcome.failed(registry.get("MIRI-PY-001"), [])
        assert outcome.status is OutcomeStatus.FAILED
        assert len(outcome.violations) == 1

    def test_conditional_skip_counts_full_weight(self, registry: CheckRegistry):
        """Condition-not-applicable skips score their full weight."""
        outcome = CheckOutcome.skipped(
            registry.get("MIRI-PY-024"), SkipReason.CONDITION_NOT_APPLICABLE
        )
        assert outcome.counts_full_weight is True

    def test_unavailable_skip_forfeits_weight(self, registry: CheckRegistry):
        """Previous-release-unavailable skips forfeit their weight."""
        outcome = CheckOutcome.skipped(
            registry.get("MIRI-PY-030"), SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        )
        assert outcome.counts_full_weight is False

    def test_a_skip_without_a_reason_is_rejected(self):
        """A reasonless skip would forfeit its weight without saying so.

        `counts_full_weight` reads the reason to decide whether a
        skipped check keeps its weight; with no reason it reaches
        neither branch, returns False, and the check is scored as
        forfeited with nothing in the report explaining why. The
        checklist requires a skipped outcome to name its reason, so
        construction is where that is enforced.
        """
        with pytest.raises(ValidationError, match="must name its skip_reason"):
            CheckOutcome(check_id="MIRI-PY-005", status=OutcomeStatus.SKIPPED)

    def test_a_skip_describes_itself_in_one_vocabulary(self, registry: CheckRegistry):
        """The console and the PDF print the same words for one skip.

        They computed the same three branches separately and disagreed:
        the console printed the reason's enum value with the underscores
        swapped, the PDF named the flag that would answer it.
        """
        outcome = CheckOutcome.skipped(
            registry.get("MIRI-PY-015"), SkipReason.EXECUTION_DISABLED
        )
        assert outcome.detail() == "not assessed — re-run with --execute"

    def test_a_not_applicable_skip_does_not_offer_a_flag(self, registry: CheckRegistry):
        """Nothing the reader can pass makes an inapplicable check run."""
        outcome = CheckOutcome.skipped(
            registry.get("MIRI-PY-024"), SkipReason.CONDITION_NOT_APPLICABLE
        )
        assert outcome.detail() == "not applicable"

    def test_an_outcome_answers_which_status_it_has(self, registry: CheckRegistry):
        """Exactly one of the three predicates holds, the one its status names.

        Callers compared `status` with the enum themselves, in nine
        modules; the outcome answers instead, under names apart from the
        `passed`, `failed` and `skipped` constructors. Any check will do.
        """
        definition = next(iter(registry.active()))
        outcomes = {
            OutcomeStatus.PASSED: CheckOutcome.passed(definition),
            OutcomeStatus.FAILED: CheckOutcome.failed(definition, []),
            OutcomeStatus.SKIPPED: CheckOutcome.skipped(
                definition, SkipReason.CONDITION_NOT_APPLICABLE
            ),
        }
        for status, outcome in outcomes.items():
            answers = {
                OutcomeStatus.PASSED: outcome.is_passed(),
                OutcomeStatus.FAILED: outcome.is_failed(),
                OutcomeStatus.SKIPPED: outcome.is_skipped(),
            }
            assert answers == {each: each is status for each in OutcomeStatus}


@pytest.mark.unit
class TestConformanceScore:
    """The checklist's additive model with MUST gating."""

    def test_perfect_wheel_is_gold(self, registry: CheckRegistry):
        """All checks passing scores 100, Gold, conforming."""
        result = conformance_score(
            list(outcomes_all_passing(registry).values()), registry
        )
        assert result.score == 100
        assert result.is_conforming is True
        assert result.band is GradeBand.GOLD

    def test_must_failure_caps_at_74(self, registry: CheckRegistry):
        """Any failing MUST check caps the reported score at 74.

        MIRI-PY-001 carries `scoring: gate` since 0.5.0, so failing it
        costs no weight — the uncapped percentage stays 100 because
        everything measured passed. It still makes the artifact
        non-conforming, which is the whole job of a gate: a precondition
        is not a measurement, and counting it as both would count one
        fact twice.
        """
        outcomes = outcomes_all_passing(registry)
        fail_with_violations(registry, outcomes, "MIRI-PY-001", 1)  # MUST, gate
        result = conformance_score(list(outcomes.values()), registry)
        assert result.raw_score == 100
        assert result.score == 74
        assert result.capped is True
        assert result.is_conforming is False
        assert result.band is GradeBand.NON_CONFORMING
        assert result.must_failures == ["MIRI-PY-001"]

    def test_should_failures_reduce_score_without_gating(self, registry: CheckRegistry):
        """SHOULD failures cost weight but never conformance."""
        outcomes = outcomes_all_passing(registry)
        fail_with_violations(registry, outcomes, "MIRI-PY-017", 1)  # SHOULD, w2
        fail_with_violations(registry, outcomes, "MIRI-PY-034", 1)  # SHOULD, w2
        result = conformance_score(list(outcomes.values()), registry)
        assert result.score == 96
        assert result.is_conforming is True
        assert result.band is GradeBand.GOLD

    def test_conditional_skip_scores_full_weight(self, registry: CheckRegistry):
        """A conditional check whose trigger is absent loses no points."""
        outcomes = outcomes_all_passing(registry)
        outcomes["MIRI-PY-024"] = CheckOutcome.skipped(
            registry.get("MIRI-PY-024"), SkipReason.CONDITION_NOT_APPLICABLE
        )
        result = conformance_score(list(outcomes.values()), registry)
        assert result.score == 100
        assert result.forfeited == []

    def test_forfeited_skip_is_reported(self, registry: CheckRegistry):
        """A forfeit costs the claim, not the score.

        Under 0.4.0 this lost MIRI-PY-030's five points and still
        reported conformance. 0.5.0 reverses both halves: the check
        leaves the numerator *and* the denominator, so everything
        assessed passed and the score is 100 — but it was a MUST that
        went unassessed, so the artifact is not known to conform.
        """
        outcomes = outcomes_all_passing(registry)
        outcomes["MIRI-PY-030"] = CheckOutcome.skipped(
            registry.get("MIRI-PY-030"), SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
        )  # MUST — a skip is not a failure, and no longer a deduction
        result = conformance_score(list(outcomes.values()), registry)
        assert result.score == 100
        # 95 -> 96 at 0.6.0: MIRI-PY-030's weight went 5 -> 4 in the
        # twelve-check redistribution, so forfeiting it leaves more.
        assert result.effective_denominator == 96
        assert result.is_conforming is False
        assert result.band is GradeBand.UNDETERMINED
        assert result.forfeited == ["MIRI-PY-030"]
        assert result.undetermined == ["MIRI-PY-030"]
        assert result.must_failures == []


@pytest.mark.unit
class TestHealthScore:
    """Baseline weighted-linear health with versioned profiles."""

    def test_health_is_never_naked(self, registry: CheckRegistry):
        """Every health score declares its method and profile."""
        result = health_score([])
        assert result.method == "weighted_linear"
        assert result.profile == "balanced@1"
        assert result.score == 100.0

    def test_unknown_profile_rejected(self):
        """An unknown profile name is an error, not a silent default."""
        with pytest.raises(ValueError, match="unknown health profile"):
            health_score([], profile="balanced@99")


@pytest.mark.unit
class TestWheelABWorkedExample:
    """End-to-end reproduction of the accepted proposal's §5 worked example.

    The maintainers' response §4-3 asks for exactly this: MIRI-PY-015 is
    defined as MEDIUM per failing example, so the published numbers must
    reproduce from shipped severity data alone.
    """

    def build(self, registry: CheckRegistry, failing_examples: int) -> list:
        """The worked example: 015 (M) fails, 017 + 034 (S) fail, rest pass."""
        outcomes = outcomes_all_passing(registry)
        fail_with_violations(registry, outcomes, "MIRI-PY-015", failing_examples)
        fail_with_violations(registry, outcomes, "MIRI-PY-017", 2)  # MINOR x2
        fail_with_violations(registry, outcomes, "MIRI-PY-034", 1)  # MINOR x1
        return list(outcomes.values())

    def test_wheel_a_one_broken_example(self, registry: CheckRegistry):
        """Wheel A: 1 of 40 examples broken → (74, 95.6).

        93 → 92 at 0.5.0 (015 went 3 → 4); 92 → 91 at 0.6.0: 015 took
        half of withdrawn 016's weight and stands at 5, so the three
        failing checks cost 5 + 2 + 2 of an applicable 100.
        """
        result = score(self.build(registry, failing_examples=1), registry)
        assert result.conformance.raw_score == 91
        assert result.conformance.score == 74
        assert result.conformance.is_conforming is False
        assert result.health.score == 95.6  # 100 − (1×2 + 3×0.8)
        assert result.health.violation_count == 4

    def test_wheel_b_all_broken_examples(self, registry: CheckRegistry):
        """Wheel B: all 40 examples broken → (74, 17.6)."""
        result = score(self.build(registry, failing_examples=40), registry)
        assert result.conformance.score == 74
        assert result.health.score == 17.6  # 100 − (40×2 + 3×0.8)

    def test_scores_carry_provenance(self, registry: CheckRegistry):
        """The combined result declares checklist version and pinned SHA."""
        result = score(self.build(registry, failing_examples=1), registry)
        assert result.checklist_version == registry.provenance.checklist_version
        assert result.checks_commit_sha == registry.provenance.commit_sha


@pytest.mark.unit
class TestPopulationAndDensity:
    """Population is report data; density derives from it; neither is scored."""

    def test_density_derives_from_population(self, registry: CheckRegistry):
        """40 of 400 broken → density 0.10; population never enters the score."""
        definition = registry.get("MIRI-PY-015")
        violations = [
            Violation.for_check(definition, f"example {index}") for index in range(40)
        ]
        outcome = CheckOutcome.failed(definition, violations, population=400)
        assert outcome.violation_density == 0.10

    def test_density_none_without_population(self, registry: CheckRegistry):
        """Per-artifact units carry no population and no density."""
        outcome = CheckOutcome.failed(registry.get("MIRI-PY-001"), [])
        assert outcome.population is None
        assert outcome.violation_density is None

    def test_score_ignores_population(self, registry: CheckRegistry):
        """Identical violations score identically regardless of population."""
        definition = registry.get("MIRI-PY-015")
        violations = [
            Violation.for_check(definition, f"example {index}") for index in range(40)
        ]
        small = CheckOutcome.failed(definition, violations, population=40)
        large = CheckOutcome.failed(definition, violations, population=400)
        assert health_score([small]).score == health_score([large]).score


@pytest.mark.unit
class TestLowScoreNonConformance:
    """Score below Bronze is non-conforming even without MUST failures."""

    def test_heavy_forfeits_leave_conformance_undetermined(
        self, registry: CheckRegistry
    ):
        """Forfeiting nearly everything is ignorance, not failure.

        This asserted the opposite under 0.4.0: forfeits dropped the
        score below Bronze and the wheel was reported non-conforming.
        That said an artifact nobody examined had been found wanting.
        0.5.0 makes forfeits leave the ratio, so the score describes
        only what was assessed, and the unassessed MUSTs withhold the
        verdict instead of inventing one.
        """
        outcomes = []
        for check in registry.active():
            if check.id in ("MIRI-PY-001", "MIRI-PY-002"):
                outcomes.append(CheckOutcome.passed(check))
            else:
                outcomes.append(
                    CheckOutcome.skipped(check, SkipReason.EXECUTION_DISABLED)
                )
        result = conformance_score(outcomes, registry)
        assert result.is_conforming is False
        assert result.band is GradeBand.UNDETERMINED
        assert result.must_failures == []
        assert result.undetermined, "MUST checks went unassessed"


@pytest.mark.unit
class TestAnnexMethods:
    """Annex methods compute their published formulas, always declared."""

    def build_violations(self, registry: CheckRegistry) -> list:
        """Two MEDIUM violations on the examples check."""
        definition = registry.get("MIRI-PY-015")
        return [
            CheckOutcome.failed(
                definition,
                [Violation.for_check(definition, f"v{index}") for index in range(2)],
            )
        ]

    def test_exponential_decay_formula(self, registry: CheckRegistry):
        """100·e^(−k·Σ(severity²·count)) with k=0.05: 2 MEDIUM → 40.66."""
        result = health_score(
            self.build_violations(registry), method="exponential_decay"
        )
        assert result.score == 40.66  # 100·e^(−0.05·(9·2))
        assert result.method == "exponential_decay"
        # The parameters are a typed model now; the published JSON is
        # still the dict this used to compare against.
        assert isinstance(result.parameters, ExponentialDecayParameters)
        assert result.parameters.sensitivity_factor == 0.05
        assert result.model_dump(mode="json")["parameters"] == {
            "sensitivity_factor": 0.05
        }

    def test_tiered_penalty_caps(self, registry: CheckRegistry):
        """Escalating penalties respect the per-severity cap."""
        result = health_score(self.build_violations(registry), method="tiered_penalty")
        # 2 MEDIUM at balanced weight 2.0: 2.0 + 2.4 = 4.4 < cap 25
        assert result.score == 95.6
        assert isinstance(result.parameters, TieredPenaltyParameters)
        assert result.parameters.escalation_factor == 1.2
        assert result.parameters.cap_for(Severity.MEDIUM) == 25.0

    def test_risk_weighted_formula(self, registry: CheckRegistry):
        """100/(1+Σ(severity³·count)/threshold): 2 MEDIUM → 64.94."""
        result = health_score(self.build_violations(registry), method="risk_weighted")
        assert result.score == 64.94  # 100/(1+54/100)

    def test_unknown_method_rejected(self, registry: CheckRegistry):
        """An unknown method is an error, not a silent baseline."""
        with pytest.raises(ValueError, match="unknown health method"):
            health_score([], method="vibes")

    def test_baseline_carries_no_parameters(self, registry: CheckRegistry):
        """weighted_linear needs no parameters beyond the profile."""
        result = health_score([])
        assert result.parameters is None


@pytest.mark.unit
class TestSectionScores:
    """Per-category conformance breakdown mirrors the conformance rules."""

    def test_sections_tile_the_checklist(self, registry: CheckRegistry):
        """Possible points sum to 100 and every category appears once."""
        outcomes = [CheckOutcome.passed(check) for check in registry.active()]
        sections = section_scores(outcomes, registry)
        assert sum(section.possible for section in sections) == 100
        categories = [section.category for section in sections]
        assert len(categories) == len(set(categories))

    def test_earned_sums_to_raw_conformance_score(self, registry: CheckRegistry):
        """Section earned values always reconcile with the raw score."""
        outcomes = []
        for index, check in enumerate(registry.active()):
            if index % 3 == 0:
                outcomes.append(
                    CheckOutcome.failed(check, [Violation.for_check(check, "broken")])
                )
            elif index % 3 == 1:
                outcomes.append(
                    CheckOutcome.skipped(check, SkipReason.NETWORK_UNAVAILABLE)
                )
            else:
                outcomes.append(CheckOutcome.passed(check))
        sections = section_scores(outcomes, registry)
        conformance = conformance_score(outcomes, registry)
        # Section `earned` is weight; `raw_score` is now a percentage of
        # the applicable weight, so the two are only equal when nothing
        # left the ratio. Compare weight against weight.
        assert sum(section.earned for section in sections) == conformance.earned
        # 14/13 -> 15/14 at 0.6.0: 43 active checks tile the modulo-3
        # pattern differently (ceil(43/3) failures, 14 skips).
        assert sum(section.failed for section in sections) == 15
        assert sum(section.skipped for section in sections) == 14

    def test_condition_not_applicable_counts_as_earned(self, registry: CheckRegistry):
        """A non-forfeiting skip earns its category the full weight."""
        active = registry.active()
        outcomes = [CheckOutcome.passed(check) for check in active[1:]]
        outcomes.insert(
            0, CheckOutcome.skipped(active[0], SkipReason.CONDITION_NOT_APPLICABLE)
        )
        sections = section_scores(outcomes, registry)
        assert all(section.earned == section.possible for section in sections)


@pytest.mark.unit
class TestSectionTier:
    """The five-tier graph scale reuses the checklist band cutoffs."""

    def test_tiers_follow_band_cutoffs(self):
        """Blue only at 100%; then gold/silver/bronze/critical bands."""
        for_percent = SectionTier.for_percent
        assert for_percent(100.0) is SectionTier.PERFECT
        assert for_percent(99.9) is SectionTier.GOLD
        assert for_percent(90.0) is SectionTier.GOLD
        assert for_percent(75.0) is SectionTier.SILVER
        assert for_percent(50.0) is SectionTier.BRONZE
        assert for_percent(49.9) is SectionTier.CRITICAL
        assert for_percent(0.0) is SectionTier.CRITICAL

    def test_tier_values_are_the_css_class_names(self):
        """The member value is what the PDF template writes."""
        assert SectionTier.PERFECT == "perfect"
        assert SectionTier.CRITICAL == "critical"

    def test_every_tier_carries_its_own_colour(self):
        """The colour lived in a dict in `score_cmd`; it lives here now."""
        colours = {tier.color for tier in SectionTier}
        assert len(colours) == len(SectionTier)
        assert all(colour.startswith("#") for colour in colours)


@pytest.mark.unit
class TestProgressLadder:
    """The substance lenses score on a second ladder, deliberately.

    `for_percent` reads a share of what was available. A lens reads
    progress toward its own target and saturates there, so a lens that
    merely met its 30% coverage target also arrives at 100 — on the
    section ladder that is `perfect`, the top tier, and most bars in the
    report would read as flawless.

    These thresholds were bare 0.9 / 0.5 / 0.25 literals inside a nested
    function in `pdf_summary`, the fourth place this vocabulary's
    cutoffs had been written down. `SectionTier` exists because of the
    first three.
    """

    def test_the_two_ladders_disagree_and_that_is_the_point(self):
        """70% is silver as progress and bronze as a share.

        Pinned because the two are easy to conflate, and conflating
        them is what a refactor toward "one tier function" would do.
        """
        assert SectionTier.for_progress(70.0) is SectionTier.SILVER
        assert SectionTier.for_percent(70.0) is SectionTier.BRONZE

    def test_meeting_a_target_is_gold_not_perfect(self):
        """The top tier stays on the scale where it means something."""
        assert SectionTier.for_progress(100.0) is SectionTier.GOLD
        assert SectionTier.PERFECT not in {
            SectionTier.for_progress(percent) for percent in range(0, 101)
        }

    def test_the_progress_cutoffs(self):
        """90 / 50 / 25, which is what the nested function used."""
        for_progress = SectionTier.for_progress
        assert for_progress(90.0) is SectionTier.GOLD
        assert for_progress(89.9) is SectionTier.SILVER
        assert for_progress(50.0) is SectionTier.SILVER
        assert for_progress(49.9) is SectionTier.BRONZE
        assert for_progress(25.0) is SectionTier.BRONZE
        assert for_progress(24.9) is SectionTier.CRITICAL

    def test_a_bar_takes_its_tier_from_the_unrounded_value(self):
        """89.6% displays as 90 and must not be drawn as gold.

        The replaced code picked the tier from the raw fraction and
        rounded only for the bar's width, as `SectionBar.from_section` does. Taking
        the tier from the rounded number promotes a lens a tier at four
        cutoffs.
        """
        fraction = 0.896

        assert round(fraction * 100) == 90
        assert SectionTier.for_progress(fraction * 100) is SectionTier.SILVER
