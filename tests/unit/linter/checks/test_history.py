"""Unit tests for silent-removal detection (MIRI-PY-030)."""

import json
from pathlib import Path

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_deprecation_coherence import VALID_GUIDE
from tests.unit.linter.checks.test_implementations import (
    VALID_MANIFEST,
    build_wheel,
)


def manifest_with(names: list) -> str:
    """A valid manifest whose api_index carries the given component names."""
    return json.dumps(
        dict(
            VALID_MANIFEST,
            api_index={
                name: {"type": "function", "purpose": f"{name} API"} for name in names
            },
        )
    )


def wheel_with_api(tmp_path: Path, filename: str, names: list, guide=None) -> Path:
    """Build a wheel whose manifest exposes the given API names."""
    overrides = {"example_pkg/agent-metadata/sdk-manifest.json": manifest_with(names)}
    if guide is not None:
        overrides["example_pkg/agent-metadata/migration-guide.json"] = json.dumps(guide)
    subdir = tmp_path / filename
    subdir.mkdir()
    return build_wheel(subdir, overrides)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def outcome_030(current: Path, previous: Path | None, registry: CheckRegistry):
    """Run the checks and return the 030 outcome."""
    outcomes = run_checks(current, registry, previous_wheel_path=previous)
    return {o.check_id: o for o in outcomes}["MIRI-PY-030"]


@pytest.mark.unit
class TestSilentRemovals:
    """Removals must have been announced in the prior release's inventory."""

    def test_no_previous_wheel_forfeits(self, tmp_path: Path, registry: CheckRegistry):
        """Without the prior release the check forfeits, reported."""
        current = wheel_with_api(tmp_path, "current", ["stable_api"])
        outcome = outcome_030(current, None, registry)
        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE

    def test_stable_surface_is_not_applicable(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """A release that removes nothing has no removal to announce.

        Reported as a pass before, which read as "removals were checked
        and announced" about a release with no removals. The checklist
        awards a not-applicable skip full weight, so the score is
        unchanged.
        """
        previous = wheel_with_api(tmp_path, "prev", ["stable_api", "helper"])
        current = wheel_with_api(tmp_path, "curr", ["stable_api", "helper", "new_api"])
        outcome = outcome_030(current, previous, registry)
        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
        assert outcome.counts_full_weight

    def test_silent_removal_fails(self, tmp_path: Path, registry: CheckRegistry):
        """An interface that vanishes without prior deprecation is flagged."""
        previous = wheel_with_api(tmp_path, "prev", ["stable_api", "doomed_api"])
        current = wheel_with_api(tmp_path, "curr", ["stable_api"])
        outcome = outcome_030(current, previous, registry)
        assert outcome.status is OutcomeStatus.FAILED
        assert "doomed_api" in outcome.violations[0].message
        assert outcome.population == 1

    def test_announced_removal_passes(self, tmp_path: Path, registry: CheckRegistry):
        """A removal listed in the prior release's deprecations is fine."""
        guide = json.loads(json.dumps(VALID_GUIDE))
        guide["deprecations"] = [
            {
                "id": "deprecation_doomed_api",
                "deprecated": "doomed_api",
                "replacement": "stable_api",
                "removal_version": "1.2.0",
            }
        ]
        previous = wheel_with_api(
            tmp_path, "prev", ["stable_api", "doomed_api"], guide=guide
        )
        current = wheel_with_api(tmp_path, "curr", ["stable_api"])
        assert outcome_030(current, previous, registry).status is OutcomeStatus.PASSED


@pytest.mark.unit
class TestGracePeriod:
    """MIRI-PY-034 needs a two-deep release chain."""

    def run_034(self, current, priors, registry):
        """Run the checks with a prior-release chain, return 034."""
        outcomes = run_checks(current, registry, previous_wheel_paths=priors)
        return {o.check_id: o for o in outcomes}["MIRI-PY-034"]

    def test_single_prior_forfeits(self, tmp_path: Path, registry: CheckRegistry):
        """One prior wheel cannot establish a two-release window."""
        previous = wheel_with_api(tmp_path, "prev", ["api", "doomed"])
        current = wheel_with_api(tmp_path, "curr", ["api"])
        outcome = self.run_034(current, [previous], registry)
        assert outcome.skip_reason is SkipReason.PREVIOUS_RELEASE_UNAVAILABLE

    def test_two_release_deprecation_window_passes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """An interface deprecated across both priors may be removed."""
        guide = json.loads(json.dumps(VALID_GUIDE))
        guide["deprecations"] = [
            {"id": "d", "deprecated": "doomed", "replacement": "api"}
        ]
        grandparent = wheel_with_api(tmp_path, "gp", ["api", "doomed"], guide=guide)
        previous = wheel_with_api(tmp_path, "prev", ["api", "doomed"], guide=guide)
        current = wheel_with_api(tmp_path, "curr", ["api"])
        outcome = self.run_034(current, [previous, grandparent], registry)
        assert outcome.status is OutcomeStatus.PASSED

    def test_rushed_removal_fails(self, tmp_path: Path, registry: CheckRegistry):
        """Deprecated only in the immediate prior release = removed early."""
        guide = json.loads(json.dumps(VALID_GUIDE))
        guide["deprecations"] = [
            {"id": "d", "deprecated": "doomed", "replacement": "api"}
        ]
        grandparent = wheel_with_api(tmp_path, "gp", ["api", "doomed"])  # no guide
        previous = wheel_with_api(tmp_path, "prev", ["api", "doomed"], guide=guide)
        current = wheel_with_api(tmp_path, "curr", ["api"])
        outcome = self.run_034(current, [previous, grandparent], registry)
        assert outcome.status is OutcomeStatus.FAILED
        assert "fewer than two" in outcome.violations[0].message
