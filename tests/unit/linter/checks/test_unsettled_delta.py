"""An empty delta over a collided index settles nothing.

`MIRI-PY-043` compares two `api_index` documents. `check-v3` governs
what an absent trigger means:

    if it provably does not apply the check is EXCLUDED ... if whether
    it applies cannot be settled the check is FORFEITED, because an
    unsettled condition is ignorance rather than scope

An empty delta over a complete index settles the condition: nothing
changed. Over an index that dropped definitions to bare-name collisions
it settles nothing, because the symbols that could have changed were
never on either side. A release deleting one of them produces the same
empty delta as a release that changed nothing, and the check was
reporting `condition_not_applicable` for both.

That mattered beyond a label. An exclusion leaves both sums, so the
MUST vanished from the measurement without the verdict going
`undetermined`. A forfeit keeps the denominator and makes it
`undetermined`, which is the honest report of not knowing.

The signal is computed from the wheel with no execution: the sources
are in the archive, so same-named public definitions can be counted
statically. `MIRI-PY-043` declares no `execution` capability and could
not have spent one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest

from miri_py.linter.checks import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.linter.checks.context import WheelContext
from miri_py.linter.checks.runner import run_checks
from tests.unit.linter.checks.test_implementations import build_wheel

CHECK: Final[str] = "MIRI-PY-043"

#: Two modules defining the same public name: one entry survives.
COLLIDING: Final[dict[str, str]] = {
    "example_pkg/alpha/__init__.py": 'def sync(x):\n    """E."""\n    return x\n',
    "example_pkg/beta/__init__.py": 'def sync(x):\n    """E."""\n    return x\n',
}

#: The same two modules with distinct names: nothing is lost.
DISTINCT: Final[dict[str, str]] = {
    "example_pkg/alpha/__init__.py": 'def aone(x):\n    """E."""\n    return x\n',
    "example_pkg/beta/__init__.py": 'def btwo(x):\n    """E."""\n    return x\n',
}


@pytest.fixture(name="registry", scope="module")
def _registry() -> CheckRegistry:
    """The vendored registry, loaded once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _outcome(tmp_path: Path, registry: CheckRegistry, members: dict[str, str]):
    """Score a release against an identical predecessor.

    Args:
        tmp_path: The test's directory.
        registry: The vendored definitions.
        members: Extra wheel members, present in both releases.

    Returns:
        The MIRI-PY-043 outcome.
    """
    built = []
    for name in ("prev", "curr"):
        directory = tmp_path / name
        directory.mkdir(parents=True, exist_ok=True)
        built.append(build_wheel(directory, members))
    outcomes = run_checks(built[1], registry, previous_wheel_path=built[0])
    return next(o for o in outcomes if o.check_id == CHECK)


@pytest.mark.unit
class TestTheSignalIsStatic:
    """No execution is needed to see what the index cannot reach."""

    def test_a_collision_is_counted_from_the_wheel(self, tmp_path: Path) -> None:
        """The sources are in the archive; nothing is imported."""
        tmp_path.mkdir(parents=True, exist_ok=True)
        context = WheelContext(build_wheel(tmp_path, COLLIDING))

        assert context.definitions_the_index_cannot_reach >= 1

    def test_distinct_names_leave_nothing_unreachable(self, tmp_path: Path) -> None:
        """The control, so the count is not simply always positive."""
        tmp_path.mkdir(parents=True, exist_ok=True)
        context = WheelContext(build_wheel(tmp_path, DISTINCT))

        assert context.definitions_the_index_cannot_reach == 0


@pytest.mark.unit
class TestAnUnsettledDeltaForfeits:
    """Ignorance is reported, not scoped away."""

    def test_a_collided_index_forfeits(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The regression. This was `condition_not_applicable`."""
        outcome = _outcome(tmp_path / "collided", registry, COLLIDING)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert (
            outcome.skip_reason is not SkipReason.CONDITION_NOT_APPLICABLE
        ), "an empty delta over a collided index was reported as settled"


@pytest.mark.unit
class TestASettledDeltaStillExcludes:
    """The control. Forfeiting everything would be the easy wrong fix.

    A release that genuinely changed nothing, measured against a
    complete index, has an inapplicable condition and must stay an
    exclusion. Turning every empty delta into a forfeit would make
    every unchanged release `undetermined`.
    """

    def test_a_complete_index_excludes(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Nothing changed, and nothing was hidden."""
        outcome = _outcome(tmp_path / "complete", registry, DISTINCT)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE
