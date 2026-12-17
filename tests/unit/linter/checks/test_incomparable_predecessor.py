"""A predecessor that was supplied is not a predecessor that was missing.

Reported as miri-py #33. A user passed `--previous-release` pointing at
their last pre-Miri wheel — readable, present, and carrying no
`agent-metadata/` — and every previous-release check answered
`previous_release_unavailable`. The report then told them to re-run with
the flag they had just used.

The reason was wrong rather than merely unhelpful. `previous_release_
unavailable` asserts that no prior release could be obtained, and one
had been. We emitted it knowingly, because the closed set held nothing
that meant "the inputs arrived and cannot answer the question". 0.8.0
added `comparison_not_possible` after we asked for it, and these tests
hold the three checks to using it.

The distinction is visible to a reader in one more place: no flag
recovers this reason, where `previous_release_unavailable` prints
"re-run with --previous-release".
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import build_wheel

#: The documents a pre-Miri wheel does not have.
STRIPPED: Final[dict[str, None]] = {
    "example_pkg/agent-metadata/sdk-manifest.json": None,
    "example_pkg/agent-metadata/usage-patterns.json": None,
}

#: The checks that compare this release against the last one.
COMPARING_CHECKS: Final[tuple[str, ...]] = ("MIRI-PY-030", "MIRI-PY-043")


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcomes(tmp_path: Path, registry: CheckRegistry) -> dict:
    """Score a Miri release against a pre-Miri predecessor.

    Args:
        tmp_path: The test's directory.
        registry: The vendored definitions.

    Returns:
        Outcomes by check id.
    """
    previous_dir = tmp_path / "prev"
    current_dir = tmp_path / "curr"
    previous_dir.mkdir(parents=True, exist_ok=True)
    current_dir.mkdir(parents=True, exist_ok=True)
    previous = build_wheel(previous_dir, STRIPPED)
    current = build_wheel(current_dir)
    return {
        outcome.check_id: outcome
        for outcome in run_checks(current, registry, previous_wheel_path=previous)
    }


@pytest.mark.unit
class TestASuppliedPredecessorIsNotMissing:
    """The reason has to describe what actually happened."""

    @pytest.mark.parametrize("check_id", COMPARING_CHECKS)
    def test_the_reason_says_the_comparison_failed(
        self, tmp_path: Path, registry: CheckRegistry, check_id: str
    ) -> None:
        """Not `previous_release_unavailable`: one was supplied."""
        outcome = _outcomes(tmp_path / check_id, registry)[check_id]

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE, check_id

    @pytest.mark.parametrize("check_id", COMPARING_CHECKS)
    def test_no_flag_is_offered(
        self, tmp_path: Path, registry: CheckRegistry, check_id: str
    ) -> None:
        """The half a reader sees. Re-running changes nothing."""
        outcome = _outcomes(tmp_path / f"{check_id}-flag", registry)[check_id]

        assert outcome.skip_reason.recovery_flag == "", check_id
        assert "--previous-release" not in outcome.skip_reason.describe(), check_id

    @pytest.mark.parametrize("check_id", COMPARING_CHECKS)
    def test_the_weight_is_still_forfeited(
        self, tmp_path: Path, registry: CheckRegistry, check_id: str
    ) -> None:
        """Renaming the reason must not quietly excuse the check.

        `comparison_not_possible` is a FORFEIT. An exclusion would drop
        the MUST from both sums and let a wheel nobody could compare
        read as conforming, which is the opposite of what #33 asked
        for.
        """
        outcome = _outcomes(tmp_path / f"{check_id}-weight", registry)[check_id]

        assert outcome.skip_reason.forfeits_weight, check_id
        assert not outcome.counts_full_weight, check_id
