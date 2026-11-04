"""A pass says how much of the population it rests on.

MIRI-PY-015 reported the same `pass` and `tier_earned: T1` whether 3 of
74 examples ran or all 74 did. Both are clean under the clause, because
an exempt example is compile-checked and satisfies it; but a producer
gating a release on that pass cannot act on the first the way they
would on the second, and the report gave them no way to tell
(miri-py #50, asked twice).
"""

from __future__ import annotations

import pytest

from miri_framework.engine.findings import CheckOutcome, OutcomeStatus
from miri_py.linter.checks import get_registry


@pytest.fixture
def definition():
    """A real shipped definition, so the test uses what we score with.

    Taken from the registry rather than named: the behaviour under test
    belongs to `CheckOutcome` and not to one committee id, and `src`
    carries a zero ceiling for check-id literals for the same reason.

    Returns:
        Any active definition.
    """
    return next(iter(get_registry().active()))


@pytest.mark.unit
class TestOutcomeEvidence:
    """What a pass carries beyond the verdict."""

    def test_a_pass_can_say_what_it_established(self, definition):
        """The Detail column is where a reader meets this."""
        outcome = CheckOutcome.passed(
            definition, evidence="3 of 74 example(s) executed, 71 exempt"
        )
        assert outcome.status is OutcomeStatus.PASSED
        assert "3 of 74" in outcome.detail()

    def test_a_pass_without_evidence_reads_as_before(self, definition):
        """Silence stays silent: every other check is unchanged."""
        assert CheckOutcome.passed(definition).evidence == ""

    def test_evidence_does_not_disturb_the_verdict(self, definition):
        """Reported, never scored."""
        bare = CheckOutcome.passed(definition)
        told = CheckOutcome.passed(definition, evidence="1 of 1 executed")
        assert told.earned_share == bare.earned_share
        assert told.status is bare.status
