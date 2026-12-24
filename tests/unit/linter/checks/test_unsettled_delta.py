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

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.runner import run_checks
from tests.unit.linter.checks.test_implementations import VALID_MANIFEST, build_wheel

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

#: A module that will not parse. The collision test DETECTS a collision
#: and never establishes the absence of one, so a file it could not
#: read has to land in case 3 rather than case 2.
UNREADABLE: Final[dict[str, str]] = {
    **DISTINCT,
    "example_pkg/gamma/__init__.py": "def (\n",
}


MANIFEST_MEMBER: Final[str] = "example_pkg/agent-metadata/sdk-manifest.json"

#: `DISTINCT`'s two definitions, as entries a covering index carries.
DISTINCT_ENTRIES: Final[dict[str, dict[str, str]]] = {
    "aone": {"type": "function", "purpose": "Return its argument."},
    "btwo": {"type": "function", "purpose": "Return its argument."},
}


def _covering_manifest() -> str:
    """The base manifest, with entries reaching `DISTINCT`'s definitions.

    Returns:
        A serialized sdk-manifest whose `api_index` reaches every public
        definition of a wheel carrying `DISTINCT`.
    """
    api_index = {**VALID_MANIFEST["api_index"], **DISTINCT_ENTRIES}
    return json.dumps({**VALID_MANIFEST, "api_index": api_index})


def _scoped_manifest() -> str:
    """The base manifest, declaring a narrower surface.

    Returns:
        A serialized sdk-manifest with `surface_coverage: declared`.
    """
    return json.dumps(
        {
            **VALID_MANIFEST,
            "surface_coverage": "declared",
            "surface_scope": {"exclude": ["beta/*"]},
        }
    )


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

    def test_the_forfeit_names_the_right_reason(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """`previous_release_unavailable` said something false.

        We emitted it knowingly, for want of a right answer: the
        closed set had no reason meaning "the comparison could not be
        made from what was supplied". 0.8.0 added one. Until it did,
        a reader was told to re-run with `--previous-release` for a
        run that already had the previous release.
        """
        outcome = _outcome(tmp_path / "reason", registry, COLLIDING)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE
        assert outcome.skip_reason.recovery_flag == "", (
            "no flag recovers this: the inputs arrived and cannot "
            "settle the question"
        )

    def test_an_unreadable_source_forfeits(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Case 3's other half, and the one easy to miss.

        A clean collision count over a package the walk could not
        finish reading is not evidence of no collision. Reading it as
        case 2 would make an unparseable file BUY an exclusion.
        """
        outcome = _outcome(tmp_path / "unreadable", registry, UNREADABLE)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE

    def test_a_declared_surface_forfeits(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Case 1: the index describes a producer-declared subset.

        An empty delta cannot then be told apart from a change in the
        part that was never indexed. Nothing collides here and every
        file parses, so only the declaration can produce the forfeit.
        """
        outcome = _outcome(
            tmp_path / "declared",
            registry,
            {**DISTINCT, MANIFEST_MEMBER: _scoped_manifest()},
        )

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE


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
        members = {**DISTINCT, MANIFEST_MEMBER: _covering_manifest()}
        outcome = _outcome(tmp_path / "complete", registry, members)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE


@pytest.mark.unit
class TestADefinitionNoEntryReachesForfeits:
    """Standard 0.11.0's reach limb, the unit-level twin of golden P13.

    The index claims to cover the package and no name collides, yet two
    public definitions have no entry. Either could be added or removed
    without any key moving, so an empty delta is evidence of nothing.
    """

    def test_an_unreached_definition_forfeits(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """The same wheel as the control, minus the two entries."""
        outcome = _outcome(tmp_path / "unreached", registry, DISTINCT)

        assert outcome.status is OutcomeStatus.SKIPPED
        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE
