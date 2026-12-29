"""Five MIRI-PY checks judge a library, and a tool says it is not one.

Standard 0.10.0 made MIRI-PY-007, 008, 014, 015 and 036 apply to a
library only. A wheel declares `artifact_kind: "tool"` in `lifecycle.json`
to say it offers no import API anyone should call, and the five are then
excluded from the score, with the reason reported. Absent means library,
and so does an absent `lifecycle.json`. Under 0.9.0 the field did not
exist, and a tool wheel failed or forfeited all five.

The runner settles the condition from policy data before any capability,
so 015, which needs execution, is excluded rather than forfeited when the
run cannot execute (the precedence rule).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.engine.policy import get_policy
from miri_py.features.score import get_registry
from miri_py.features.score.engine import CheckRegistry, OutcomeStatus, SkipReason
from tests.unit.linter.checks.test_identity_security import (
    CHECK_LIFECYCLE_VALID,
    LIFECYCLE_MEMBER,
    lifecycle_wheel,
)
from tests.unit.linter.checks.test_implementations import build_wheel, outcome_map

#: The clause the standard writes into each library-only check's
#: fires_when. Reading the set from the standard, rather than spelling it
#: here, lets the policy be compared with the committee's text.
TOOL_EXCLUDES = 'artifact_kind: "tool"` EXCLUDES'


def library_only(registry: CheckRegistry) -> frozenset[str]:
    """The checks the standard says judge a library only.

    Args:
        registry: The check registry to read.

    Returns:
        The ids of the active checks whose fires_when excludes a tool.
    """
    return frozenset(
        check.id
        for check in registry.active()
        if any(TOOL_EXCLUDES in clause for clause in check.fires_when)
    )


LIBRARY_ONLY = library_only(get_registry())


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module.

    Returns:
        The check registry under test.
    """
    return CheckRegistry.load()


def declaring(kind: str | None):
    """A lifecycle mutation declaring one artifact kind, or none.

    Args:
        kind: The value of `artifact_kind`, or None to leave it out.

    Returns:
        The mutation.
    """

    def mutate(document: dict) -> None:
        if kind is not None:
            document["artifact_kind"] = kind

    return mutate


@pytest.mark.unit
class TestATool:
    """`artifact_kind: "tool"` takes the five out of scope."""

    def test_the_five_are_excluded_with_the_reason(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """Excluded, not failed or forfeited, and the reader is told why."""
        outcomes = outcome_map(lifecycle_wheel(tmp_path, declaring("tool")), registry)

        for check_id in LIBRARY_ONLY:
            outcome = outcomes[check_id]
            assert outcome.skip_reason is SkipReason.CONDITION_NOT_APPLICABLE, check_id
            assert "artifact_kind" in outcome.detail(), check_id

    def test_nothing_else_moves(self, tmp_path: Path, registry: CheckRegistry) -> None:
        """Only the five change: every other check reads the same."""
        (tmp_path / "lib").mkdir()
        (tmp_path / "tool").mkdir()
        library = outcome_map(
            lifecycle_wheel(tmp_path / "lib", declaring(None)), registry
        )
        tool = outcome_map(
            lifecycle_wheel(tmp_path / "tool", declaring("tool")), registry
        )

        moved = {
            check_id
            for check_id in library
            if (library[check_id].status, library[check_id].skip_reason)
            != (tool[check_id].status, tool[check_id].skip_reason)
        }
        assert moved <= LIBRARY_ONLY, sorted(moved - LIBRARY_ONLY)


@pytest.mark.unit
class TestALibrary:
    """Absent, explicit or no lifecycle.json at all: a library."""

    @pytest.mark.parametrize("kind", [None, "library"], ids=["absent", "library"])
    def test_the_five_judge_a_library(
        self, tmp_path: Path, registry: CheckRegistry, kind: str | None
    ) -> None:
        """No exclusion: each check runs or skips for its own reasons."""
        outcomes = outcome_map(lifecycle_wheel(tmp_path, declaring(kind)), registry)

        for check_id in LIBRARY_ONLY:
            assert not outcomes[check_id].exclusion, check_id

    def test_no_lifecycle_document_is_a_library(
        self, tmp_path: Path, registry: CheckRegistry
    ) -> None:
        """A wheel without the document declares nothing, so nothing is excluded."""
        outcomes = outcome_map(build_wheel(tmp_path, {}), registry)
        manifest_check = min(LIBRARY_ONLY)

        assert outcomes[manifest_check].status is OutcomeStatus.PASSED
        assert not outcomes[manifest_check].exclusion


@pytest.mark.unit
def test_the_policy_names_exactly_the_five() -> None:
    """The data says which checks, and it says the standard's five."""
    named = frozenset().union(
        *(exclusion.checks for exclusion in get_policy().declared_exclusions)
    )

    assert named == LIBRARY_ONLY


@pytest.mark.unit
class TestADocumentThatIsNotAnObject:
    """Valid JSON that isn't an object declares nothing."""

    @pytest.mark.parametrize("text", ["[]", "5", '"tool"', "true"])
    def test_the_run_finishes_and_nothing_is_excluded(
        self, tmp_path: Path, registry: CheckRegistry, text: str
    ) -> None:
        """It stopped the whole run with an AttributeError.

        Args:
            tmp_path: Where the wheel is built.
            registry: The check registry under test.
            text: What `lifecycle.json` holds.
        """
        wheel = build_wheel(tmp_path, {LIFECYCLE_MEMBER: text})

        outcomes = outcome_map(wheel, registry)

        assert outcomes[CHECK_LIFECYCLE_VALID].status is OutcomeStatus.FAILED
        for check_id in LIBRARY_ONLY:
            assert not outcomes[check_id].exclusion, check_id
