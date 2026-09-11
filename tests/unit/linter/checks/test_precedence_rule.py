"""Evaluate the condition before the capability.

0.5.0's precedence rule for a check that is both `conditional` and
capability-gated:

1. The condition provably does not apply -> EXCLUDED. The capability is
   irrelevant.
2. The condition provably applies and the capability is absent ->
   FORFEITED.
3. Whether the condition applies cannot itself be decided -> FORFEITED,
   because a condition that cannot be settled is ignorance rather than
   scope.

Both leave the score untouched. They differ in what they claim, and a
forfeited MUST leaves conformance `undetermined` where an excluded one
does not — so getting this backwards withholds a verdict the linter
could have given, or gives one it could not.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry, SkipReason, get_registry
from miri_py.linter.checks.context import WheelContext
from miri_py.linter.checks.implementations.history import _absent_prior_release
from miri_py.linter.checks.runner import NORMATIVE_OFFLINE_FALLBACKS

DUAL_FLAGGED = (
    "MIRI-PY-005",
    "MIRI-PY-009",
    "MIRI-PY-030",
    "MIRI-PY-034",
    "MIRI-PY-035",
)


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
class TestDualFlaggedChecks:
    """The five the standard names, and which the runner defers to."""

    def test_the_standard_still_names_five(self, registry: CheckRegistry):
        """A sixth would need its own decision, not this list's default."""
        dual = sorted(
            check.id
            for check in registry.active()
            if check.conditional and check.requirements
        )
        assert dual == sorted(DUAL_FLAGGED), dual

    def test_005_is_knowingly_excluded_from_deferral(self):
        """Its implementation FAILS without the network instead of skipping.

        Deferring to it would fail an artifact for something nobody
        checked. The gate in the runner is a workaround; the
        implementation is what should change. Pinned so that fixing it
        is a deliberate act rather than something that quietly starts
        working.
        """
        assert "MIRI-PY-005" not in NORMATIVE_OFFLINE_FALLBACKS

    @pytest.mark.parametrize(
        "check_id", ["MIRI-PY-009", "MIRI-PY-030", "MIRI-PY-034", "MIRI-PY-035"]
    )
    def test_the_others_decide_for_themselves(self, check_id: str):
        """The runner hands these over rather than skipping them."""
        assert check_id in NORMATIVE_OFFLINE_FALLBACKS


@pytest.mark.unit
class TestPriorReleasePrecedence:
    """MIRI-PY-030 and 034, whose condition is "is there a predecessor?"."""

    def test_no_network_cannot_settle_the_condition(
        self, registry: CheckRegistry, wheel: Path
    ):
        """Case 3: unable to decide, so forfeit rather than assume."""
        context = WheelContext(wheel, network_allowed=False)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE

    def test_an_index_that_lists_nothing_settles_it(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Case 1: provably a first release, so exclude.

        The obligation never existed — a first release has nothing to
        diff against — and reporting that as a forfeit would withhold
        conformance over a check that was never owed.
        """
        from miri_py.linter.checks.implementations import network

        monkeypatch.setattr(network, "fetch_published_versions", lambda _ctx: [])
        context = WheelContext(wheel, network_allowed=True)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_an_unreachable_index_does_not_settle_it(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Case 3 again: a linter that cannot reach an index knows nothing.

        `None` means the query failed, which is not the same answer as
        an index replying "no releases" — and conflating them would turn
        every offline run into a claimed first release.
        """
        from miri_py.linter.checks.implementations import network

        monkeypatch.setattr(network, "fetch_published_versions", lambda _ctx: None)
        context = WheelContext(wheel, network_allowed=True)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE

    def test_published_priors_that_were_not_fetched_forfeit(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Case 2: the condition applies and the evidence is absent."""
        from miri_py.linter.checks.implementations import network

        monkeypatch.setattr(network, "fetch_published_versions", lambda _ctx: ["0.1.0"])
        context = WheelContext(wheel, network_allowed=True)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE
