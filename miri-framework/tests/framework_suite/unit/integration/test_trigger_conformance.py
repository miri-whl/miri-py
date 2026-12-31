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
from tests.support.recorded_surface import RecordedDocument, RecordedSurface

from miri_framework.consume import BriefBuilder
from miri_framework.integration import (
    AgentEvent,
    EventKind,
    EventPhase,
    EventSubject,
    TriggerEngine,
)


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
        The event, in the phase §3.2 binds to its kind. Hardcoded
        `before` until 0.5.0, which made every `dependency.add` here
        malformed: the contract says that kind is necessarily `after`,
        because a package not yet installed ships nothing a local
        surface can read. Upstream corrected its own goldens for the
        same reason.
    """
    return AgentEvent(
        kind=kind,
        phase=EventPhase.AFTER if kind.is_necessarily_after() else EventPhase.BEFORE,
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
    @pytest.mark.parametrize(
        ("status", "silent"),
        [("active", True), ("Active", True), ("EOL", False)],
    )
    def test_the_letter_case_of_a_status_is_not_a_finding(
        self, status: str, silent: bool
    ) -> None:
        """A package that writes "Active" is as healthy as one that writes "active".

        Args:
            status: The support status the package ships.
            silent: Whether the trigger has nothing to report.
        """
        surface = RecordedSurface("miri")
        lifecycle = RecordedDocument(
            outcome="served",
            body={"purl": surface.recording.purl, "support": {"status": status}},
        )
        surface.recording = surface.recording.model_copy(
            update={
                "documents": {
                    **surface.recording.documents,
                    "lifecycle.json": lifecycle,
                }
            }
        )
        engine = TriggerEngine(builder=BriefBuilder(provider=surface))

        assert engine.respond(event_for("greet_miri")).is_silent() is silent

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

        from miri_framework.integration import triggers

        source = Path(triggers.__file__).read_text(encoding="utf-8")
        for forbidden in ("agent_integration", "always_notify", "notify_on"):
            assert forbidden not in source, (
                f"the engine consults {forbidden} when deciding to fire, "
                "which hands the publisher the trigger"
            )


class TestAuthorTrigger:
    """`test.author` — §3.1's SHOULD kind for task 3.6."""

    def _engine(self, variant: str):
        """A trigger engine bound to one recorded variant.

        Args:
            variant: The recording to drive against.

        Returns:
            (engine, package name).
        """
        from tests.support.recorded_surface import RecordedSurface

        from miri_framework.consume import BriefBuilder
        from miri_framework.integration.triggers import TriggerEngine

        surface = RecordedSurface(variant)
        return TriggerEngine(builder=BriefBuilder(provider=surface)), (
            surface.recording.package
        )

    def _respond(self, variant: str):
        """Fire `test.author` against a variant.

        Args:
            variant: The recording to drive against.

        Returns:
            The §4 envelope, as a dict.
        """
        from miri_framework.integration.events import (
            AgentEvent,
            EventKind,
            EventPhase,
            EventSubject,
        )

        engine, package = self._engine(variant)
        event = AgentEvent(
            kind=EventKind.TEST_AUTHOR,
            phase=EventPhase.BEFORE,
            subject=EventSubject(package=package),
        )
        return engine.respond(event).to_wire()

    @pytest.mark.unit
    def test_the_kind_is_no_longer_declared_unsupported(self) -> None:
        """It was parked pending the §3.7 derived view, which now exists.

        The other three unimplemented kinds are blocked on different
        things and stay listed — two have no observable host boundary at
        all, which is a permanent answer, not a backlog item.
        """
        from miri_framework.integration.events import EventKind
        from miri_framework.integration.triggers import UNSUPPORTED_KINDS

        assert EventKind.TEST_AUTHOR not in UNSUPPORTED_KINDS
        assert EventKind.PACKAGE_FIRST_REFERENCE in UNSUPPORTED_KINDS
        assert EventKind.INTEGRATION_BEGIN in UNSUPPORTED_KINDS
        assert EventKind.RUNTIME_ERROR in UNSUPPORTED_KINDS

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-020")
    def test_a_gated_pattern_is_reported_with_what_it_asks_for(self) -> None:
        """Naming the flag is the point: a bare "gated" cannot be decided on.

        MIRI-CONSUMER-020 lets a pattern run only after the consumer has
        emitted the flag and the pattern id and received a decision
        naming that flag. A finding that says only "this one is gated"
        gives the caller nothing to decide with.
        """
        payload = self._respond("gated-tests")
        gated = [
            finding
            for finding in payload["findings"]
            if "asks for" in finding["summary"]
        ]

        assert len(gated) == 2
        summaries = " ".join(finding["summary"] for finding in gated)
        assert "network" in summaries
        assert "credentials" in summaries
        assert {finding["quote"] for finding in gated} == {
            "integration_live_translation",
            "integration_authenticated_quota",
        }

    @pytest.mark.unit
    def test_an_ungated_pattern_produces_no_finding(self) -> None:
        """Reporting every pattern would make the trigger noise."""
        payload = self._respond("gated-tests")

        assert not any(
            finding.get("quote") == "unit_greet_offline"
            for finding in payload["findings"]
        )

    @pytest.mark.unit
    @pytest.mark.conformance("MIRI-CONSUMER-041")
    def test_declared_doubles_are_reported_so_none_is_invented(self) -> None:
        """A double the package never named is a shape it never promised."""
        payload = self._respond("gated-tests")
        doubles = [
            finding
            for finding in payload["findings"]
            if "test doubles" in finding["summary"]
        ]

        assert len(doubles) == 1
        assert doubles[0]["level"] == "info"
        assert "FakeGreeter" in doubles[0]["quote"]

    @pytest.mark.unit
    def test_a_package_with_nothing_to_flag_stays_silent(self) -> None:
        """Silence is the common case and is meant to be.

        Drove the `miri` pack until 0.5.0, when upstream gave it a
        declared test double alongside the new `_template/testing.py`.
        `bare` is the pack that declares nothing now, and the assertion
        is about a package with nothing to flag rather than about which
        fixture happens to be empty.
        """
        payload = self._respond("bare")

        assert payload["present"] is False
        assert not payload.get("findings")

    @pytest.mark.unit
    def test_a_package_that_declares_a_double_is_reported(self) -> None:
        """The other half: what is declared reaches the test author.

        Silence has to mean something, so it is worth pinning that the
        trigger is not simply always silent.
        """
        payload = self._respond("miri")

        assert payload["present"] is True
        assert payload["findings"]

    @pytest.mark.unit
    def test_silence_never_claims_the_package_ships_nothing(self) -> None:
        """§4.1 forbids reading a trigger's absence as evidence.

        The reason describes the trigger's result, not the package's
        contents, so a caller cannot turn "no finding" into "no gated
        patterns".
        """
        payload = self._respond("bare")

        assert "test" not in payload["reason"].lower()
        assert "pattern" not in payload["reason"].lower()

    @pytest.mark.unit
    def test_the_lifecycle_findings_still_reach_a_test_author(self) -> None:
        """Task 3.6's read-order never reads `lifecycle`.

        Same shape as the 3.3 gap already reported upstream: an agent
        writing tests against a deprecated package, or one whose
        successor is in a foreign purl namespace, would be told nothing
        by a consumer following 3.6 exactly. The engine reads 3.5 as well
        for exactly this reason, and `LIFECYCLE_BLIND_TASKS` records why.
        """
        from miri_framework.consume.brief import TASK_STEPS
        from miri_framework.consume.vocabulary import TaskId
        from miri_framework.integration.triggers import LIFECYCLE_BLIND_TASKS

        reads = {
            step.action.value for step in TASK_STEPS if step.task is TaskId.TESTING
        }

        assert "lifecycle" not in reads, (
            "3.6 now reads lifecycle — drop TESTING from "
            "LIFECYCLE_BLIND_TASKS and this departure with it"
        )
        assert TaskId.TESTING in LIFECYCLE_BLIND_TASKS

        payload = self._respond("spoofed")
        assert payload["present"] is True, (
            "a package whose served document disputes its own identity "
            "produced no finding for a test author"
        )
