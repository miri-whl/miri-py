"""Event in, envelope out — the whole binding, minus any host (§7).

The contract's design is that a conforming binding is testable with no
host at all: feed it an event, read the envelope. That is what keeps a
binding's author from also being the author of its acceptance criteria,
and it is why this module knows nothing about Claude Code. The host
adapter lives in `bindings/`, converts host events into `AgentEvent`s and
envelopes into whatever the host consumes, and contains no judgement of
its own.

The reading is delegated to `miri consume` — the conformant reference
consumer — rather than reimplemented. A binding with its own reading
would be a second, unchecked consumer, which is the thing the Consumption
Map exists to prevent.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..consume import BriefBuilder, ConsumptionBrief, TaskId
from ..core.generation.lifecycle import SupportStatus
from .events import AgentEvent, EventKind
from .findings import Finding, FindingLevel, TriggerResponse, unsupported

# Kinds this binding does not implement, and why. Stated rather than
# approximated (§6.2): the omission is visible here and in the binding
# document; an approximation would be invisible to a caller.
UNSUPPORTED_KINDS: Final[dict[EventKind, str]] = {
    EventKind.PACKAGE_FIRST_REFERENCE: (
        "no host event corresponds to 'a symbol was referenced'; the "
        "nearest signal fires on any edit that adds an import and misses "
        "every reference to an already-imported package"
    ),
    EventKind.INTEGRATION_BEGIN: (
        "'new code is about to be written against a package' has no "
        "observable boundary; it is inferable from a sequence of edits, "
        "and §3.1 excludes inference"
    ),
    EventKind.RUNTIME_ERROR: (
        "not yet implemented; the map's 3.4 read-order needs the failing "
        "surface named, which this binding does not yet extract"
    ),
}

# Map tasks whose read-order never reaches `lifecycle`, so a brief built
# from them cannot see a deprecation, a foreign-namespace successor, or an
# identity dispute.
#
# 3.3 was the first: its read-order omits `lifecycle` while its own
# must-not block prohibits exactly the thing that omission hides. We
# reported it upstream. 3.6 is the second and has the same shape — an
# agent writing tests against a deprecated package is told nothing —
# which is worth reporting as a pattern rather than a one-off.
#
# Both are handled the same way: read the task's own steps for what only
# they can answer, and read 3.5 as well for the lifecycle facts. Revert
# the moment the Map gains the step; recorded here so the departure is
# visible rather than inherited.
LIFECYCLE_BLIND_TASKS: Final[frozenset[TaskId]] = frozenset(
    {TaskId.UPGRADING, TaskId.TESTING}
)

# What a silent trigger says. Deliberately uninformative about the
# package: §4.1 forbids reading a trigger's absence as evidence of what
# a package ships, so the reason describes the trigger's result and not
# the package's contents.
NOTHING_TO_REPORT: Final[str] = "no finding for this event"


class _Reading(BaseModel):
    """What the consumer established for one event.

    Two briefs rather than one because some Map tasks cannot see the
    lifecycle facts a trigger needs (see `LIFECYCLE_BLIND_TASKS`). For a
    task that reads `lifecycle` itself, both fields are the same brief.

    Attributes:
        task: The brief for the event's own Map task — the only one that
            can answer task-specific questions.
        facts: The brief carrying the lifecycle facts. Deprecation, a
            foreign-namespace successor and an identity dispute all come
            from here regardless of which task fired.
    """

    model_config = ConfigDict(frozen=True)

    task: ConsumptionBrief = Field(default_factory=ConsumptionBrief)
    facts: ConsumptionBrief = Field(default_factory=ConsumptionBrief)


# What a re-read is, and is not. MIRI-CONSUMER-052 makes presenting one
# as a verification a violation: where an artifact carries no PEP 740
# attestation the standard binds nothing about its contents, so
# re-reading a hostile artifact yields fresher hostile metadata. A
# consumer that says "re-checked and fine" has converted a freshness
# mechanism into a check that never ran.
REREAD_NOT_VERIFICATION: Final[str] = (
    "re-read of new bytes, not a verification: the purl did not move, "
    "and nothing here attests what the artifact contains"
)


def _reread_notice(purl: str) -> Finding:
    """The qualification every replacement response carries.

    Args:
        purl: The package the event was about.

    Returns:
        An INFO finding stating what the re-read establishes and what it
        does not. Attached whether or not anything else was found —
        silence after a replacement is the case most easily mistaken for
        a clean bill of health.
    """
    return Finding(
        task=TaskId.SECURITY,
        level=FindingLevel.INFO,
        purl=purl,
        summary=REREAD_NOT_VERIFICATION,
    )


class TriggerEngine:
    """Answers an event with an envelope."""

    def __init__(self, builder: BriefBuilder | None = None) -> None:
        """Bind to a consumer.

        Args:
            builder: The reference consumer to read through. Injectable
                so a conformance suite can drive the engine against
                recorded envelopes rather than a live surface — the same
                firewall Consumer Conformance §6 imposes one layer down.
        """
        self.builder = builder or BriefBuilder()

    def respond(self, event: AgentEvent) -> TriggerResponse:
        """Answer one event.

        Args:
            event: The observable moment.

        Returns:
            The envelope. Nothing to report is the absent shape, which is
            the common case and is meant to be.
        """
        illegal = event.violates_phase_rule()
        if illegal:
            return TriggerResponse.silent(f"malformed event: {illegal}")

        why = UNSUPPORTED_KINDS.get(event.kind)
        if why is not None:
            return unsupported(event, why)

        reading = self._read(event)
        if reading is None:
            return TriggerResponse.silent(NOTHING_TO_REPORT)

        findings = self._findings(event, reading)
        if event.kind is EventKind.PACKAGE_REPLACED:
            findings = [*findings, _reread_notice(reading.facts.purl)]
        if not findings:
            return TriggerResponse.silent(NOTHING_TO_REPORT)
        return TriggerResponse.reporting(findings)

    def _read(self, event: AgentEvent) -> _Reading | None:
        """Run the map task this event makes actionable.

        A task in `LIFECYCLE_BLIND_TASKS` is read twice: once for its own
        steps, and once through 3.5 for the lifecycle facts its own
        read-order cannot reach. Every other task answers both from one
        brief.

        Args:
            event: The observable moment.

        Returns:
            The reading, or None when the package could not be read at
            all.
        """
        package = event.subject.package
        if not package:
            return None

        # `package.replaced` names two tasks and the order is normative:
        # §3.1 settles what the surface is now, and only then does §3.5
        # judge it. Reading the second alone would judge an artifact
        # nobody had looked at.
        task = event.kind.tasks()[0]
        if task not in LIFECYCLE_BLIND_TASKS:
            brief = self.builder.build(package, task=task)
            if brief.error:
                return None
            facts = brief
            for later in event.kind.tasks()[1:]:
                subsequent = self.builder.build(package, task=later)
                if not subsequent.error:
                    facts = subsequent
            return _Reading(task=brief, facts=facts)

        facts = self.builder.build(package, task=TaskId.SECURITY)
        if facts.error:
            return None
        # The task's own steps answer what 3.5 cannot: for 3.6 that is
        # the declared doubles and the gated patterns. 3.3 has no such
        # findings today, so a failure there is not fatal to the answer.
        own = self.builder.build(package, task=task)
        return _Reading(task=own if not own.error else facts, facts=facts)

    def _findings(self, event: AgentEvent, reading: _Reading) -> list[Finding]:
        """What in this brief bears on the action being taken.

        Silence by default lives here rather than in the renderer: an
        active package with no deprecation, no successor, no identity
        dispute and no directive text produces an empty list, and the
        caller answers absent. Advisory pointers are context for a
        finding and never a finding themselves — listing them on every
        event would announce the binding constantly while saying nothing,
        which is how a trigger gets turned off.

        Args:
            event: The observable moment.
            reading: What the consumer established.

        Returns:
            The findings, most consequential first.
        """
        task = event.kind.task()
        brief = reading.facts
        purl = brief.purl
        findings: list[Finding] = []
        facts = brief.lifecycle

        if facts.replacement and facts.replacement_namespace_differs:
            findings.append(
                Finding(
                    task=task,
                    level=FindingLevel.MUST,
                    purl=purl,
                    summary=(
                        "declared replacement is in a different purl "
                        "namespace than this package"
                    ),
                    source="lifecycle.json",
                    quote=facts.replacement,
                )
            )
        elif facts.replacement:
            findings.append(
                Finding(
                    task=task,
                    level=FindingLevel.INFO,
                    purl=purl,
                    summary="the package names a successor",
                    source="lifecycle.json",
                    quote=facts.replacement,
                )
            )

        if facts.status and facts.status != SupportStatus.ACTIVE:
            findings.append(
                Finding(
                    task=task,
                    level=FindingLevel.SHOULD,
                    purl=purl,
                    summary=f"support status is {facts.status}",
                    source="lifecycle.json",
                    quote=facts.status,
                )
            )

        if brief.identity_disputed:
            findings.append(
                Finding(
                    task=task,
                    level=FindingLevel.MUST,
                    purl=purl,
                    summary=(
                        "a served document claims to belong to a different "
                        "package than the installed distribution"
                    ),
                    source="lifecycle.json",
                )
            )

        if brief.directives.found_any():
            findings.append(
                Finding(
                    task=task,
                    level=FindingLevel.SHOULD,
                    purl=purl,
                    summary=(
                        "metadata contains text addressed to an agent rather "
                        "than describing the package"
                    ),
                    source="usage-patterns.json",
                )
            )

        findings.extend(self._testing_findings(event, reading.task, purl))
        return findings

    @staticmethod
    def _testing_findings(
        event: AgentEvent, brief: ConsumptionBrief, purl: str
    ) -> list[Finding]:
        """What §3.6 establishes that bears on writing a test.

        Only fires for `test.author`; every other kind reads a task that
        never populates these fields, and reporting their emptiness would
        be reading absence as evidence (§4.1).

        Args:
            event: The observable moment.
            brief: The 3.6 brief.
            purl: The package's derived purl.

        Returns:
            The findings.
        """
        if event.kind is not EventKind.TEST_AUTHOR:
            return []

        findings: list[Finding] = []
        for pattern in brief.gated_test_patterns():
            asks = " and ".join(
                label
                for label, wanted in (
                    ("network", pattern.requires_network),
                    ("credentials", pattern.requires_credentials),
                )
                if wanted
            )
            findings.append(
                Finding(
                    task=TaskId.TESTING,
                    level=FindingLevel.SHOULD,
                    purl=purl,
                    summary=(
                        f"shipped test pattern asks for {asks}; running it "
                        "needs an explicit decision naming that flag"
                    ),
                    source="test-patterns.json",
                    quote=pattern.identifier or pattern.name,
                )
            )

        doubles = brief.supported_doubles()
        if doubles:
            findings.append(
                Finding(
                    task=TaskId.TESTING,
                    level=FindingLevel.INFO,
                    purl=purl,
                    summary=(
                        "the package declares the test doubles it supports; "
                        "a test should use these rather than invent one"
                    ),
                    source="test-patterns.json",
                    quote=", ".join(double.name for double in doubles),
                )
            )

        return findings
