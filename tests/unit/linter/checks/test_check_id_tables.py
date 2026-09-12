"""Every check id written as a literal must name a real check.

Three tables in this package list committee-owned check ids as string
literals and consume them with a membership test: `CORE_PROFILE_CHECK_IDS`
decides whether an artifact is core-conforming, `METADATA_ARTIFACT_CHECKS`
decides whether the generate hint is shown, and `CHECK_PREREQUISITE`
decides which failures are presented as cascade children.

A membership test cannot fail loudly. A misspelt or retired id simply
never matches: the check quietly stops counting toward core conformance,
or its card quietly stops being grouped. The archived violation
categoriser shipped exactly this — `codes=["SEC-002", "SEC-005"]`, two
ids no rule has ever emitted, matching nothing for as long as it existed.

`bindings.yaml` already carries this guarantee in its loader ("every
bound ID must exist and be active in the vendored registry"). These
tables are the same kind of table without it.

The ids are deliberately NOT a local enum: check identity is owned by
the standard and vendored at a pinned SHA, so a hand-written enum would
be a second declaration of the committee's vocabulary and would diverge
silently at the next `make sync-checks`. The registry stays the single
source of truth; this pins the literals against it.
"""

from __future__ import annotations

import pytest

from miri_py.linter.checks import get_registry
from miri_py.linter.checks.constants import CORE_PROFILE_CHECK_IDS
from miri_py.linter.checks.pdf_report import (
    CHECK_PREREQUISITE,
    METADATA_ARTIFACT_CHECKS,
)

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def active_ids() -> frozenset[str]:
    """Every check id the vendored registry defines and keeps active."""
    return frozenset(definition.id for definition in get_registry().active())


def _labelled() -> list[tuple[str, frozenset[str]]]:
    """Each table with the name to report it under."""
    return [
        ("CORE_PROFILE_CHECK_IDS", frozenset(CORE_PROFILE_CHECK_IDS)),
        ("METADATA_ARTIFACT_CHECKS", frozenset(METADATA_ARTIFACT_CHECKS)),
        ("CHECK_PREREQUISITE (keys)", frozenset(CHECK_PREREQUISITE)),
        ("CHECK_PREREQUISITE (values)", frozenset(CHECK_PREREQUISITE.values())),
    ]


class TestCheckIdTables:
    """The literal check ids resolve, and the prerequisite graph is sane."""

    @pytest.mark.parametrize(("name", "ids"), _labelled())
    def test_every_id_names_an_active_check(
        self, name: str, ids: frozenset[str], active_ids: frozenset[str]
    ) -> None:
        """No table names a check the registry does not define."""
        unresolved = sorted(ids - active_ids)
        assert not unresolved, (
            f"{name} names {unresolved}, which the vendored registry does "
            "not define as active - the membership test will never match"
        )

    def test_no_check_is_its_own_prerequisite(self) -> None:
        """A check cannot cascade from itself."""
        loops = sorted(k for k, v in CHECK_PREREQUISITE.items() if k == v)
        assert not loops, f"{loops} list themselves as their prerequisite"

    def test_prerequisite_chains_terminate(self) -> None:
        """Following prerequisites reaches a root, not a cycle.

        `019 -> 018 -> 006` is a real chain in this table, so the walk
        has to terminate rather than merely be one level deep.
        """
        for check_id in CHECK_PREREQUISITE:
            seen: list[str] = []
            current: str | None = check_id
            while current in CHECK_PREREQUISITE:
                assert current not in seen, (
                    f"prerequisite cycle reached from {check_id}: "
                    f"{' -> '.join([*seen, str(current)])}"
                )
                seen.append(str(current))
                current = CHECK_PREREQUISITE[current]

    def test_the_registry_was_actually_loaded(
        self, active_ids: frozenset[str]
    ) -> None:
        """Guard the guard.

        An empty registry would make every assertion above vacuous - the
        set difference against nothing is everything, so the tests would
        fail loudly rather than pass; this states the expectation
        directly so the reason is named.
        """
        assert len(active_ids) >= 40, (
            f"registry reports {len(active_ids)} active checks; the "
            "standard defines 40, so the tables above were compared "
            "against an incomplete corpus"
        )
