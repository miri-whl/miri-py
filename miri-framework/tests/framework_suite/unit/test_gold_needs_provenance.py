"""Gold needs provenance as well as 90 points.

The checklist: "a public-index wheel reaches Gold only if MIRI-PY-005 (PEP 740
attestations) passes ... A wheel otherwise scoring 90 or more without
attestations is capped at Silver." The band was set from the score alone.
"""

import pytest

from miri_framework.engine import CheckOutcome, CheckRegistry, SkipReason
from miri_framework.engine.policy import get_policy
from miri_framework.reporting.report_scores import ConformanceDetail
from miri_framework.scoring import ConformanceScore, GradeBand, conformance_score

PROVENANCE = "MIRI-PY-005"
#: SHOULD checks whose failure takes the score under 90 without failing a MUST.
ENOUGH_SHOULDS_TO_MISS_GOLD = 9


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once.

    Returns:
        The registry.
    """
    return CheckRegistry.load()


def _score(registry: CheckRegistry, *replaced: CheckOutcome) -> ConformanceScore:
    """Score a wheel that passes everything but the outcomes given.

    Args:
        registry: The vendored registry.
        *replaced: Outcomes that take the place of a pass.

    Returns:
        The conformance score.
    """
    outcomes = {check.id: CheckOutcome.passed(check) for check in registry.active()}
    outcomes.update({outcome.check_id: outcome for outcome in replaced})
    return conformance_score(list(outcomes.values()), registry)


@pytest.mark.unit
class TestGoldNeedsProvenance:
    """What each answer from the provenance check does to the band."""

    def test_the_policy_names_the_check(self) -> None:
        """The id is policy data, so the scorer itself names no check."""
        assert get_policy().gold_requires == {PROVENANCE}

    def test_no_attestations_caps_at_silver(self, registry: CheckRegistry) -> None:
        """The score stays as it is; only the band drops.

        Args:
            registry: The vendored registry.
        """
        result = _score(registry, CheckOutcome.failed(registry.get(PROVENANCE), []))

        assert result.score >= 90
        assert result.band is GradeBand.SILVER
        assert result.gold_withheld_by == [PROVENANCE]
        assert result.is_conforming is True

    def test_an_unreached_index_caps_at_silver(self, registry: CheckRegistry) -> None:
        """Gold needs a pass, and a check nobody ran did not pass.

        Args:
            registry: The vendored registry.
        """
        result = _score(
            registry,
            CheckOutcome.skipped(
                registry.get(PROVENANCE), SkipReason.NETWORK_UNAVAILABLE
            ),
        )

        assert result.score == 100
        assert result.band is GradeBand.SILVER
        assert result.gold_withheld_by == [PROVENANCE]

    def test_a_private_wheel_still_reaches_gold(self, registry: CheckRegistry) -> None:
        """The condition covers a public index only.

        Args:
            registry: The vendored registry.
        """
        result = _score(
            registry,
            CheckOutcome.skipped(
                registry.get(PROVENANCE), SkipReason.CONDITION_NOT_APPLICABLE
            ),
        )

        assert result.band is GradeBand.GOLD
        assert result.gold_withheld_by == []

    def test_an_attested_wheel_reaches_gold(self, registry: CheckRegistry) -> None:
        """The control: everything passes, provenance included.

        Args:
            registry: The vendored registry.
        """
        result = _score(registry)

        assert result.band is GradeBand.GOLD
        assert result.gold_withheld_by == []

    def test_a_score_under_gold_withholds_nothing(
        self, registry: CheckRegistry
    ) -> None:
        """A wheel that is Silver on its score is not told it missed Gold.

        Args:
            registry: The vendored registry.
        """
        shoulds = [
            check
            for check in registry.active()
            if not check.is_must and check.id != PROVENANCE
        ]
        heaviest = sorted(shoulds, key=lambda check: -check.weight)

        result = _score(
            registry,
            CheckOutcome.failed(registry.get(PROVENANCE), []),
            *(
                CheckOutcome.failed(check, [])
                for check in heaviest[:ENOUGH_SHOULDS_TO_MISS_GOLD]
            ),
        )

        assert 75 <= result.score < 90
        assert result.band is GradeBand.SILVER
        assert result.gold_withheld_by == []

    def test_a_failed_must_still_wins(self, registry: CheckRegistry) -> None:
        """Non-conformance is decided before any band.

        Args:
            registry: The vendored registry.
        """
        result = _score(
            registry,
            CheckOutcome.failed(registry.get(PROVENANCE), []),
            CheckOutcome.failed(registry.get("MIRI-PY-018"), []),
        )

        assert result.band is GradeBand.NON_CONFORMING
        assert result.gold_withheld_by == []


@pytest.mark.unit
class TestTheReportSaysWhy:
    """A score of 98 beside `silver` needs its reason next to it."""

    def test_the_note_names_the_check(self, registry: CheckRegistry) -> None:
        """The published detail carries the id, and the note reads it.

        Args:
            registry: The vendored registry.
        """
        detail = ConformanceDetail.from_conformance(
            _score(registry, CheckOutcome.failed(registry.get(PROVENANCE), []))
        )

        assert detail.gold_withheld_by == [PROVENANCE]
        assert detail.gold_note() == f"Silver: Gold also needs {PROVENANCE} to pass"

    def test_gold_has_no_note(self, registry: CheckRegistry) -> None:
        """There is nothing to explain.

        Args:
            registry: The vendored registry.
        """
        detail = ConformanceDetail.from_conformance(_score(registry))

        assert detail.gold_note() == ""
