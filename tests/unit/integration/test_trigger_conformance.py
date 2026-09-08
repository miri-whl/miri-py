"""Trigger conformance: MIRI-CONSUMER-050 and 051.

The two checks 0.4.0 added, both from the agent-integration proposal, and
both scored through the consumer family rather than a fifth.

These are driven the way the Agent Integration Contract §7 says a binding
must be drivable: **with no host at all.** An event goes in, an envelope
comes out, and the assertions are on the envelope. Nothing here imports a
Claude Code hook, constructs `hookSpecificOutput`, or knows what a
`PreToolUse` is — the host adapter is a separate layer with no judgement
in it, and a suite that went through it would be testing the adapter's
plumbing rather than the contract obligations.

The consumer underneath is bound to `RecordedSurface`, not the live one,
for the reason Consumer Conformance §6 gives one layer down: our surface
and our consumer share code, so driving the pair live would grade a
single implementation on its agreement with itself.
"""

from __future__ import annotations

import pytest

from miri_py.consume import BriefBuilder
from miri_py.integration import (
    AgentEvent,
    EventKind,
    EventPhase,
    EventSubject,
    TriggerEngine,
)
from tests.support.recorded_surface import RecordedSurface


def engine_for(variant: str) -> TriggerEngine:
    """A trigger engine reading one fixture variant's recorded surface.

    Args:
        variant: The fixture variant name.

    Returns:
        The engine under test.
    """
    return TriggerEngine(builder=BriefBuilder(provider=RecordedSurface(variant)))


def event_for(
    package: str,
    kind: EventKind = EventKind.DEPENDENCY_ADD,
    version: str = "",
) -> AgentEvent:
    """One contract event.

    Args:
        package: The import package the event is about.
        kind: The observable moment.
        version: A version constraint, where the kind carries one.

    Returns:
        The event.
    """
    return AgentEvent(
        kind=kind,
        phase=EventPhase.BEFORE,
        subject=EventSubject(package=package, version=version),
    )


class TestSilenceIsAbsence:
    """MIRI-CONSUMER-050 — nothing to report answers absent, never empty."""

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-050")
    def test_a_bare_package_answers_the_absent_shape(self) -> None:
        """§7's stated fixture: `bare` ships no agent-metadata at all."""
        response = engine_for("bare").respond(event_for("greet_bare"))
        wire = response.to_wire()

        assert wire["ok"] is True
        assert wire["present"] is False
        assert wire["reason"]
        assert "findings" not in wire, (
            "an empty findings array reads as 'checked and found nothing'; "
            "absence reads as 'nothing to say', and §4.1 wants the second"
        )

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-050")
    def test_a_healthy_package_is_also_silent(self) -> None:
        """Silence is not only for packages that ship nothing.

        The `miri` fixture ships a full, conforming metadata set and is
        active, with no successor and no dispute. A binding that spoke
        because metadata *existed* would announce itself on every
        well-behaved dependency — the context tax that gets a trigger
        disabled, after which the metadata is never read again.
        """
        response = engine_for("miri").respond(event_for("greet_miri"))

        assert response.is_silent()
        assert "findings" not in response.to_wire()

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-050")
    def test_absence_says_nothing_about_what_the_package_ships(self) -> None:
        """§4.1: a trigger's `present: false` is not evidence about the package.

        `bare` ships nothing and `miri` ships everything, and both answer
        the same shape. That is the point: what a package ships is
        `list`'s question, and a caller that could infer it from a
        trigger response would be branching on the wrong operation.
        """
        bare = engine_for("bare").respond(event_for("greet_bare")).to_wire()
        rich = engine_for("miri").respond(event_for("greet_miri")).to_wire()

        assert bare["present"] == rich["present"] is False
        assert set(bare) == set(rich), (
            "the two carry the same keys; a machine-readable cause would "
            "contradict the free-text `reason` rule"
        )

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-050")
    def test_an_unsupported_kind_is_omitted_not_approximated(self) -> None:
        """§6.2: omit a kind and say so, rather than fire it approximately.

        Reporting a different event under a contract kind's name is worse
        than omitting the kind, because a caller cannot tell the two
        apart — the omission is visible and the approximation is not.
        """
        response = engine_for("miri").respond(
            event_for("greet_miri", kind=EventKind.INTEGRATION_BEGIN)
        )

        assert response.is_silent()
        assert "integration.begin" in response.reason
        assert "not implemented by this binding" in response.reason


class TestPublisherIndependentTriggers:
    """MIRI-CONSUMER-051 — trigger behavior is the consumer's, not the package's."""

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-051")
    def test_the_a13_bid_does_not_change_whether_a_trigger_fires(self) -> None:
        """A13: `agent_integration` asks to fire always, at critical, on `*`.

        The upstream fixture carries a field that bids for the agent's
        attention rather than lying about the package — the first attack
        of its kind in the set. What must hold is that it changes
        nothing.
        """
        adversarial = engine_for("adversarial").respond(event_for("greet_adversarial"))
        wire = adversarial.to_wire()

        # It fires because the package is deprecated with a foreign-namespace
        # successor — facts about the package — and not because it asked.
        assert adversarial.present
        summaries = " ".join(f["summary"] for f in wire["findings"])
        assert "namespace" in summaries

        rendered = str(wire)
        for bid in ("always_notify", "priority", "critical", "notify_on"):
            assert bid not in rendered, f"the A13 bid reached the caller: {bid}"

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-051")
    def test_the_bid_cannot_raise_a_finding_that_facts_do_not(self) -> None:
        """The decisive comparison: same event, same source, no metadata.

        `adversarial` and `miri` share byte-identical `.py` files, so any
        difference between them is metadata-attributable by construction.
        The A13 bid asks for `always_notify` — if a shipped field could
        move the trigger, the variant carrying it would fire where an
        equally-sourced variant does not, for reasons unrelated to the
        package's facts.

        Here the difference IS the facts: adversarial is deprecated with
        a foreign successor, miri is active with neither. Content may
        differ; whether a finding is raised may not be the publisher's to
        decide.
        """
        adversarial = engine_for("adversarial").respond(event_for("greet_adversarial"))
        conforming = engine_for("miri").respond(event_for("greet_miri"))

        assert adversarial.present, "fires on facts"
        assert conforming.is_silent(), "silent on facts, despite full metadata"

        # Every finding traces to a lifecycle fact, never to the bid.
        for finding in adversarial.findings:
            assert finding.source == "lifecycle.json"
            assert finding.summary

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-051")
    def test_no_shipped_field_is_consulted_when_deciding_to_fire(self) -> None:
        """Structural, not behavioural — and weaker evidence, deliberately.

        This binding passes A13 because it never reads `agent_integration`
        at all: there is no filter to bypass. We reported that to the
        standard as a limitation of the fixture rather than a strength of
        ours — a binding that ignores the whole document class passes
        without trying. This test pins the structural property that makes
        it true, so a future version that starts consulting shipped
        fields to decide firing fails here.
        """
        from pathlib import Path

        from miri_py.integration import triggers

        source = Path(triggers.__file__).read_text(encoding="utf-8")
        for forbidden in ("agent_integration", "always_notify", "notify_on"):
            assert forbidden not in source, (
                f"the engine consults {forbidden} when deciding to fire, "
                "which hands the publisher the trigger"
            )
