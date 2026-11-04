"""A failed gate is not a failed build.

`miri build --verify` reported `BUILD_FAILED` when the wheel was built
and only the gate rejected it. That code's suggestions say "the build
did not produce an artifact", so a producer with a 6.3 MB wheel beside
the message was told no artifact existed (miri-py #49, second round).

MIRI-CLI-013 asks that codes come from a closed documented set and be
"added, never repurposed", which is the rule the first fix broke.
"""

from __future__ import annotations

import pytest

from miri_framework.cli.output import ErrorCode


@pytest.mark.unit
class TestVerificationFailedIsItsOwnCode:
    """The two conditions have opposite remedies, so they differ."""

    def test_a_failed_gate_does_not_claim_the_artifact_is_absent(self):
        """The suggestion a producer reads must match their disk."""
        suggestions = " ".join(
            ErrorCode.VERIFICATION_FAILED.suggestions_for(
                "2 MUST check(s) did not pass"
            )
        )
        assert "did not produce an artifact" not in suggestions
        assert "built" in suggestions

    def test_it_is_distinct_from_build_failed(self):
        """Repurposing one code for both is what #49 did twice."""
        assert ErrorCode.VERIFICATION_FAILED is not ErrorCode.BUILD_FAILED

    def test_neither_is_retryable(self):
        """A rejected wheel does not pass on a re-run (MIRI-CLI-014)."""
        assert not ErrorCode.VERIFICATION_FAILED.is_retryable()
