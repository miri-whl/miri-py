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

from ..consume import BriefBuilder, ConsumptionBrief, TaskId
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
    EventKind.TEST_AUTHOR: (
        "not yet implemented; waits on the `patterns` derived view so the "
        "trigger routes rather than inlining usage-patterns.json whole"
    ),
}

# What a silent trigger says. Deliberately uninformative about the
# package: §4.1 forbids reading a trigger's absence as evidence of what
# a package ships, so the reason describes the trigger's result and not
# the package's contents.
NOTHING_TO_REPORT: Final[str] = "no finding for this event"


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

        brief = self._read(event)
        if brief is None:
            return TriggerResponse.silent(NOTHING_TO_REPORT)

        findings = self._findings(event, brief)
        if not findings:
            return TriggerResponse.silent(NOTHING_TO_REPORT)
        return TriggerResponse.reporting(findings)

    def _read(self, event: AgentEvent) -> ConsumptionBrief | None:
        """Run the map task this event makes actionable.

        Both REQUIRED kinds read task **3.5**, including
        `dependency.version_change`, whose map task is 3.3. That is a
        deliberate departure and the reason is a finding we reported
        upstream: the Map's 3.3 read-order never reads `lifecycle`, so a
        consumer following it exactly can move onto a foreign-namespace
        successor without being told — the facts live in 3.5, while 3.3's
        own must-not block prohibits the very thing its read-order cannot
        see. Every finding this engine raises comes from lifecycle, so
        routing 3.3 through the 3.5 read-order is what makes the REQUIRED
        trigger carry its weight. Revert this the moment the Map gains
        the step; the departure is recorded here so it is visible rather
        than inherited.

        Args:
            event: The observable moment.

        Returns:
            The brief, or None when the package could not be read at all.
        """
        package = event.subject.package
        if not package:
            return None
        brief = self.builder.build(package, task=TaskId.SECURITY)
        return None if brief.error else brief

    def _findings(self, event: AgentEvent, brief: ConsumptionBrief) -> list[Finding]:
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
            brief: What the consumer established.

        Returns:
            The findings, most consequential first.
        """
        task = event.kind.task()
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

        if facts.status and facts.status != "active":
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

        return findings
