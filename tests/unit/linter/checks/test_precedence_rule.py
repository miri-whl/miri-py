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

from miri_framework.documents import ShippedIdentity
from miri_framework.engine.policy import get_policy
from miri_framework.engine.runner import LinterCapabilities
from miri_framework.http import FetchResult
from miri_py.features.score.engine import (
    CheckRegistry,
    OutcomeStatus,
    SkipReason,
    get_registry,
)
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations._shared import DISTRIBUTION_PRIVATE
from miri_py.features.score.engine.implementations.history import _absent_prior_release
from miri_py.features.score.engine.implementations.network import (
    check_publish_attestations,
)
from tests.unit.linter.checks.test_identity_security import lifecycle_wheel
from tests.unit.linter.checks.test_library_only import LIBRARY_ONLY

DUAL_FLAGGED = (
    "MIRI-PY-005",
    "MIRI-PY-009",
    "MIRI-PY-030",
    "MIRI-PY-034",
    "MIRI-PY-035",
    # 0.6.0: uncovered-delta joins - conditional on a real delta AND
    # needing the previous release.
    "MIRI-PY-043",
    # 0.10.0: examples and discovery APIs judge a library only, and keep
    # needing execution. The condition is a declaration the runner reads
    # from policy, so it settles them before the capability. The standard
    # names them in their own fires_when, read here rather than spelled.
    *sorted(
        check.id
        for check in get_registry().active()
        if check.id in LIBRARY_ONLY and check.requirements
    ),
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once."""
    return get_registry()


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A wheel whose lifecycle document declares a public distribution.

    It was whatever `miri_py` wheel `dist/` held. The tests skipped without
    one, and failed on a current one, which declares a private distribution.

    Args:
        tmp_path_factory: Where the wheel is built.

    Returns:
        The wheel.
    """
    return lifecycle_wheel(tmp_path_factory.mktemp("public"))


@pytest.mark.unit
class TestDualFlaggedChecks:
    """The five the standard names, and which the runner defers to."""

    def test_the_standard_still_names_eight(self, registry: CheckRegistry):
        """A ninth would need its own decision, not this list's default."""
        dual = sorted(
            check.id
            for check in registry.active()
            if check.conditional and check.requirements
        )
        assert dual == sorted(DUAL_FLAGGED), dual

    @pytest.mark.parametrize("check_id", DUAL_FLAGGED)
    def test_every_dual_flagged_check_settles_its_condition_first(self, check_id: str):
        """The runner hands all five over rather than skipping them.

        MIRI-PY-005 was held out while its implementation reported an
        unreachable index as a VIOLATION — deferring to it would have
        failed an artifact for something nobody checked. Gating it in
        the runner masked that rather than fixing it. The implementation
        now excludes a private distribution and forfeits a public one it
        cannot reach, so the exception is gone.

        Either the implementation decides (it is an offline fallback), or
        the runner does, from a declared exclusion in the policy, before
        it looks at capabilities. Both evaluate the condition first.
        """
        policy = get_policy()
        declared = frozenset().union(
            *(exclusion.checks for exclusion in policy.declared_exclusions)
        )
        assert check_id in policy.offline_fallbacks | declared


@pytest.mark.unit
class TestAttestationPrecedence:
    """MIRI-PY-005, whose condition is "is this publicly distributed?"."""

    def test_a_private_distribution_is_excluded(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Case 1: no public index exists, so the obligation does not.

        Excluded rather than forfeited even with no network, because the
        capability is irrelevant to an obligation that never applied.
        """
        from miri_py.features.score.engine.implementations import _shared, network

        monkeypatch.setattr(
            _shared,
            "_declared_identity",
            lambda _ctx: ShippedIdentity(distribution=DISTRIBUTION_PRIVATE),
        )
        monkeypatch.setattr(
            network,
            "_declared_identity",
            lambda _ctx: ShippedIdentity(distribution=DISTRIBUTION_PRIVATE),
        )
        context = WheelContext(wheel, network_allowed=False)
        outcome = network.check_publish_attestations(
            context, registry.get("MIRI-PY-005")
        )

        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE

    def test_a_public_distribution_without_network_forfeits(
        self, registry: CheckRegistry, wheel: Path
    ):
        """Case 2: the obligation applies and nobody could check it."""
        context = WheelContext(wheel, network_allowed=False)
        outcome = check_publish_attestations(context, registry.get("MIRI-PY-005"))

        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE
        assert outcome.status is OutcomeStatus.SKIPPED

    def test_an_unreachable_index_forfeits_rather_than_failing(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """The defect this class exists for.

        An index that does not answer establishes nothing. Reporting a
        violation for it would assert that attestations are absent on
        the strength of never having looked.
        """
        from miri_py.features.score.engine.implementations import network

        monkeypatch.setattr(
            network, "http_fetch", lambda *a, **k: FetchResult(status=503)
        )
        context = WheelContext(wheel, network_allowed=True)
        outcome = network.check_publish_attestations(
            context, registry.get("MIRI-PY-005")
        )

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.NETWORK_UNAVAILABLE

    def test_a_404_is_the_index_answering_and_is_a_failure(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Absence established is absence, and absence is a violation."""
        from miri_py.features.score.engine.implementations import network

        monkeypatch.setattr(
            network, "http_fetch", lambda *a, **k: FetchResult(status=404)
        )
        context = WheelContext(wheel, network_allowed=True)
        outcome = network.check_publish_attestations(
            context, registry.get("MIRI-PY-005")
        )

        assert outcome.status is OutcomeStatus.FAILED
        assert "PEP 740" in outcome.violations[0].message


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
        from miri_py.features.score.engine.implementations import network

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
        from miri_py.features.score.engine.implementations import network

        monkeypatch.setattr(network, "fetch_published_versions", lambda _ctx: None)
        context = WheelContext(wheel, network_allowed=True)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE

    def test_published_priors_that_were_not_fetched_forfeit(
        self, registry: CheckRegistry, wheel: Path, monkeypatch
    ):
        """Case 2: the condition applies and the evidence is absent."""
        from miri_py.features.score.engine.implementations import network

        monkeypatch.setattr(network, "fetch_published_versions", lambda _ctx: ["0.1.0"])
        context = WheelContext(wheel, network_allowed=True)
        outcome = _absent_prior_release(context, registry.get("MIRI-PY-030"))

        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE


class TestTheContextIsAllowedWhatTheRunIs:
    """A check reads its permissions from the context, not from the run."""

    @pytest.mark.parametrize(
        ("network", "execution"),
        [(True, False), (False, True), (False, False)],
    )
    def test_each_permission_reaches_its_own_flag(
        self, network: bool, execution: bool
    ) -> None:
        """Neither permission is taken for the other.

        Args:
            network: Whether the run may use the network.
            execution: Whether the run may execute wheel code.
        """
        prior = WheelContext(Path("prior.whl"))

        context = WheelContext.from_capabilities(
            Path("current.whl"),
            LinterCapabilities(network=network, execution=execution),
            previous_wheel=prior,
        )

        assert context.network_allowed is network
        assert context.execution_allowed is execution
        assert context.previous_wheel is prior
