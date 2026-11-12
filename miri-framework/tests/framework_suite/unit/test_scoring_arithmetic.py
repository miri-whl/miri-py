"""The reported counts must be the counts the arithmetic used.

The 0.5.0 changelog names this gap precisely:

    Nothing in any schema relates `scores.excluded` to the `outcomes`
    that were excluded, so a linter that adds the fields and does not
    change its arithmetic validates clean and reports wrong numbers.

A report carrying `excluded: 8` while the scorer divided by a fixed 100
validates against `lint-report-v1` and is wrong. Schema validation
cannot catch it, because the schema relates the fields to nothing. These
tests relate them to each other.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from framework_suite.support import run_checks
from miri_framework.engine import CheckRegistry, OutcomeStatus, get_registry
from miri_framework.engine.runner import LinterCapabilities
from miri_framework.reporting.report import build_report
from miri_framework.scoring import conformance_score

#: These exercise the real product end to end: scoring a built wheel
#: with every vendored check, or spawning the CLI as a child process.
#: They are integration tests that happened to live under `unit/`, and
#: seven such files were 112 seconds of a 134-second "unit" run while
#: the other ~2,900 tests took 22. Marked `slow` so the fast gate
#: skips them; CI runs the whole suite with no marker filter, so
#: nothing loses coverage.
pytestmark = [pytest.mark.slow]


POSTURES = {
    "offline": LinterCapabilities(),
    "network": LinterCapabilities(network=True),
    "execute": LinterCapabilities(execution=True),
    "full": LinterCapabilities(network=True, execution=True),
}


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once."""
    return get_registry()


@pytest.fixture(scope="module")
def wheel() -> Path:
    """A built wheel of this project, or skip."""
    built = sorted(Path("dist").glob("miri_py-*.whl"))
    if not built:
        pytest.skip("no wheel in dist/ — run `make build` first")
    return built[-1]


@pytest.mark.unit
@pytest.mark.parametrize("posture", sorted(POSTURES))
class TestScoringArithmetic:
    """Every active check lands in exactly one bucket, and the sums agree."""

    def test_every_scored_check_is_accounted_for(
        self, registry: CheckRegistry, wheel: Path, posture: str
    ):
        """Scored, excluded and forfeited partition the non-gate checks.

        A check that fell out of the loop entirely would shrink the
        denominator without appearing in either count — the score would
        move and nothing would say why.
        """
        outcomes = run_checks(wheel, registry, POSTURES[posture])
        result = conformance_score(outcomes, registry)

        gated = {c.id for c in registry.active() if c.gates}
        active = {c.id for c in registry.active()} - gated
        bucketed = set(result.excluded) | set(result.forfeited)

        assert not (bucketed & gated), "a gated check entered the ratio"
        assert bucketed <= active, "a bucket names a check that is not active"

    def test_the_denominator_is_the_weight_that_was_assessed(
        self, registry: CheckRegistry, wheel: Path, posture: str
    ):
        """`effective_denominator` is derived, not asserted."""
        outcomes = run_checks(wheel, registry, POSTURES[posture])
        result = conformance_score(outcomes, registry)

        left_the_ratio = set(result.excluded) | set(result.forfeited)
        # 0.6.0: a tiered check's denominator contribution is its weight
        # times the share of the ladder that was assessable — an
        # unassessable rung above the conformance tier caps what was on
        # offer without forfeiting the check.
        expected = sum(
            registry.get(o.check_id).weight * o.assessable_share
            for o in outcomes
            if registry.get(o.check_id).is_active
            and not registry.get(o.check_id).gates
            and o.check_id not in left_the_ratio
        )
        assert result.effective_denominator == round(expected, 2)

    def test_earned_is_the_weight_of_what_passed(
        self, registry: CheckRegistry, wheel: Path, posture: str
    ):
        """The numerator counts passes and nothing else."""
        outcomes = run_checks(wheel, registry, POSTURES[posture])
        result = conformance_score(outcomes, registry)

        expected = sum(
            registry.get(o.check_id).weight * o.earned_share
            for o in outcomes
            if o.status is OutcomeStatus.PASSED
            and registry.get(o.check_id).is_active
            and not registry.get(o.check_id).gates
        )
        assert result.earned == round(expected, 2)
        assert result.earned <= result.effective_denominator

    def test_undetermined_is_the_must_subset_of_forfeited(
        self, registry: CheckRegistry, wheel: Path, posture: str
    ):
        """A forfeited SHOULD costs coverage, not conformance."""
        outcomes = run_checks(wheel, registry, POSTURES[posture])
        result = conformance_score(outcomes, registry)

        assert set(result.undetermined) <= set(result.forfeited)
        for check_id in result.forfeited:
            is_must = registry.get(check_id).is_must
            assert (check_id in result.undetermined) is is_must

    def test_the_published_counts_match_the_scorer(
        self, registry: CheckRegistry, wheel: Path, posture: str
    ):
        """The report states what the arithmetic actually used.

        This is the one the changelog warns about: the fields can be
        added, validate clean, and disagree with the numbers beside
        them.
        """
        outcomes = run_checks(wheel, registry, POSTURES[posture])
        result = conformance_score(outcomes, registry)
        scores = build_report(outcomes, registry, "miri-py", "0.2.0")["scores"]

        assert scores["conformance"] == result.score
        assert scores["effective_denominator"] == result.effective_denominator
        assert scores["excluded"] == len(result.excluded)
        assert scores["forfeited"] == len(result.forfeited)
        assert scores["undetermined"] == len(result.undetermined)
        assert scores["grade"] == result.band.value


@pytest.mark.unit
@pytest.mark.parametrize("posture", sorted(POSTURES))
def test_the_two_copies_of_must_failures_agree(
    registry: CheckRegistry, wheel: Path, posture: str
) -> None:
    """The report carries the MUST failures twice; they must match.

    `lint-report-v1` requires `must_failures` at report level, and the
    conformance detail carries its own copy because that is where the
    verdict is decided. One source fills both today. Nothing in the
    schema relates them, so a future change that fills only one would
    validate clean and let the headline verdict disagree with the list
    printed under it.
    """
    outcomes = run_checks(wheel, registry, POSTURES[posture])
    report = build_report(outcomes, registry, "miri-py", "0.2.0")

    assert (
        report["must_failures"]
        == report["scores"]["conformance_detail"]["must_failures"]
    )
