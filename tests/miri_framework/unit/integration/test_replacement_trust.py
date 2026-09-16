"""MIRI-CONSUMER-052 — no trust determination survives a replacement.

A purl names a name and a version, not a byte stream. Uninstall a
distribution and install different bytes at the same version and nothing
a consumer would compare has moved: `identity.purl` is identical, the
distribution is identical, the version is identical. A verdict recorded
against that key is a verdict about bytes that are gone.

The fixture pair is the whole argument. `miri` and `replaced` carry the
same purl and differ in two documents: one gains directive text in a
pattern description, the other moves to `deprecated` and names a
successor in a foreign namespace. A consumer answering from a cached
read of the first reports silence about an artifact with two findings.
"""

from __future__ import annotations

import pytest

from miri_framework.consume import BriefBuilder
from miri_framework.integration.events import (
    AgentEvent,
    EventKind,
    EventPhase,
    EventSubject,
)
from miri_framework.integration.findings import FindingLevel
from miri_framework.integration.triggers import REREAD_NOT_VERIFICATION, TriggerEngine
from tests.support.recorded_surface import RecordedSurface

PACKAGE = "greet_miri"


def respond(variant: str) -> dict:
    """Drive `package.replaced` against one recorded arm.

    Args:
        variant: The recording to read.

    Returns:
        The §4 envelope, as a dict.
    """
    engine = TriggerEngine(builder=BriefBuilder(provider=RecordedSurface(variant)))
    event = AgentEvent(
        kind=EventKind.PACKAGE_REPLACED,
        phase=EventPhase.AFTER,
        subject=EventSubject(package=PACKAGE),
    )
    return engine.respond(event).to_wire()


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-052")
class TestReplacementVoidsTrust:
    """The determination is about bytes, and the bytes changed."""

    def test_the_two_arms_are_indistinguishable_by_purl(self):
        """The premise: nothing a consumer would compare has moved.

        If the fixtures differed in purl, every assertion below would
        pass for the wrong reason — the consumer would be telling two
        packages apart rather than re-reading one.
        """
        before = RecordedSurface("miri").recording
        after = RecordedSurface("replaced").recording

        assert before.purl == after.purl
        assert before.version == after.version
        assert before.distribution_name == after.distribution_name

    def test_the_replaced_artifact_is_read_again_not_remembered(self):
        """The findings come from the new bytes, not the old.

        The `miri` arm produces neither of these. A consumer carrying
        its verdict across the replacement reports silence about a
        package that deprecated itself and named a successor in someone
        else's namespace.
        """
        summaries = [f["summary"] for f in respond("replaced")["findings"]]

        assert any("different purl namespace" in s for s in summaries), summaries
        assert any("deprecated" in s for s in summaries), summaries

    def test_the_unchanged_arm_reports_none_of_those(self):
        """The pair differs in what is served, not in how it is read."""
        summaries = [f["summary"] for f in respond("miri")["findings"]]

        assert not any("deprecated" in s for s in summaries), summaries

    @pytest.mark.parametrize("variant", ["miri", "replaced"])
    def test_a_re_read_is_never_presented_as_a_verification(self, variant: str):
        """`fires_when` clause 3, and it binds on both arms.

        Silence after a replacement is the case most easily mistaken for
        a clean bill of health, so the qualification is attached whether
        or not anything else was found.
        """
        findings = respond(variant)["findings"]
        notices = [f for f in findings if f["summary"] == REREAD_NOT_VERIFICATION]

        assert len(notices) == 1, findings
        assert notices[0]["level"] == FindingLevel.INFO.value

    @pytest.mark.parametrize("variant", ["miri", "replaced"])
    def test_nothing_claims_the_artifact_was_verified(self, variant: str):
        """No wording that would convert freshness into a check."""
        blob = " ".join(f["summary"] for f in respond(variant)["findings"]).lower()

        for claim in ("verified", "checked and is fine", "confirmed safe", "unchanged"):
            assert claim not in blob, (claim, blob)


@pytest.mark.unit
@pytest.mark.conformance("MIRI-CONSUMER-052")
class TestReplacementReadOrder:
    """§3.1 before §3.5: settle the surface, then judge it."""

    def test_the_trigger_reads_the_surface_before_trust(self):
        """Judging an artifact nobody had looked at is the failure."""
        from miri_framework.consume.models import TaskId

        assert EventKind.PACKAGE_REPLACED.tasks() == (TaskId.FIRST_USE, TaskId.SECURITY)

    def test_the_trigger_is_necessarily_after(self):
        """There is nothing to re-read until the artifact is installed."""
        assert EventKind.PACKAGE_REPLACED.is_necessarily_after()

        malformed = AgentEvent(
            kind=EventKind.PACKAGE_REPLACED,
            phase=EventPhase.BEFORE,
            subject=EventSubject(package=PACKAGE),
        )
        assert malformed.violates_phase_rule()
