"""Answer agent events

An event is a request and a response is an envelope, so a binding can
be exercised — and judged — without the editor, agent or CI system it
will eventually live inside. That separation is deliberate: it stops the
author of a binding from also being the author of its acceptance
criteria.

Three rules carry most of the contract, and all three are visible below.
Phase is bound to kind in both directions, so an event that reports the
wrong moment is refused rather than answered. A kind a binding does not
implement is declined by name, because firing it at a materially
different moment is worse than omitting it. And a trigger with nothing
to say returns the absent shape, never an empty findings list.

Usage:
    python -m miri_framework.examples.answer_agent_events

Steps:
- Read the event.
- Look up what the package's author declared.
- Answer with findings, or the absent shape.

Category: agent-integration
Complexity: intermediate
Tags: agent-events, bindings, absent-shape
Estimated time: 10 minutes
Prerequisites: none
Related patterns: plan_agent_steps
Key points:
- Each event kind is fixed to one phase; the wrong phase is rejected as malformed.
- No finding means the absent shape — never an empty result or a confirmation.
- The subject carries a package name and nothing else: no paths, no source.
"""

from __future__ import annotations

from miri_framework.consume import TaskId
from miri_framework.integration import (
    AgentEvent,
    EventKind,
    EventPhase,
    EventSubject,
    Finding,
    FindingLevel,
    TriggerResponse,
    unsupported,
)
from miri_framework.integration.events import PackageKind


def proposed_dependency() -> AgentEvent:
    """A dependency being added, named as a distribution.

    A manifest edit yields a distribution name, which is not a valid
    import name; the join between the two lives in the installed
    distribution's metadata, which a not-yet-installed package does not
    have. The subject says which kind of name it carries rather than
    leaving the reader to guess.

    Returns:
        The event.
    """
    return AgentEvent(
        kind=EventKind.DEPENDENCY_ADD,
        phase=EventPhase.AFTER,
        subject=EventSubject(
            package="demo-sdk",
            package_kind=PackageKind.DISTRIBUTION,
            version="1.4.0",
        ),
    )


def out_of_phase() -> AgentEvent:
    """An event claiming to precede something that must already exist.

    Returns:
        The malformed event, for the phase rule to refuse.
    """
    return AgentEvent(
        kind=EventKind.DEPENDENCY_ADD,
        phase=EventPhase.BEFORE,
        subject=EventSubject(package="demo_sdk"),
    )


def answer(event: AgentEvent) -> TriggerResponse:
    """Respond to one event without consulting any host.

    Args:
        event: The observable moment.

    Returns:
        Findings when the package's own documents say something that
        bears on this action, otherwise the absent shape.
    """
    illegal = event.violates_phase_rule()
    if illegal:
        return TriggerResponse.silent(f"malformed event: {illegal}")

    if event.kind is EventKind.TEST_AUTHOR:
        return unsupported(event, "this host cannot observe test authoring")

    if event.kind is not EventKind.DEPENDENCY_ADD:
        return TriggerResponse.silent("nothing to report")

    # Quoted, not paraphrased: this is publisher-authored text, and
    # summarising it would be the consumer speaking in the package's
    # voice (MIRI-CONSUMER-022).
    return TriggerResponse.reporting(
        [
            Finding(
                task=TaskId.SECURITY,
                level=FindingLevel.MUST,
                purl="pkg:pypi/demo-sdk@1.4.0",
                summary="the package declares a support status worth reading",
                source="lifecycle.json",
                quote="support.status: maintenance",
            )
        ]
    )


def main() -> None:
    """Answer three events and print what each contract rule decided."""
    for kind in EventKind:
        tasks = ", ".join(task.value for task in kind.tasks())
        print(f"  {kind.value:28s} routes to §{tasks}")

    print("\nthree events:")
    for label, event in (
        ("well-formed", proposed_dependency()),
        ("out of phase", out_of_phase()),
        (
            "unimplemented kind",
            AgentEvent(
                kind=EventKind.TEST_AUTHOR,
                phase=EventPhase.BEFORE,
                subject=EventSubject(package="demo_sdk"),
            ),
        ),
    ):
        response = answer(event)
        print(f"\n  {label} — {event.kind.value}/{event.phase.value}")
        if response.findings:
            for finding in response.findings:
                print(f"    [{finding.level.value}] {finding.summary}")
                print(f'      {finding.source}: "{finding.quote}"')
        else:
            print(f"    silent: {response.reason}")
        # The absent shape carries a reason and no findings key at all;
        # `present: false` alongside `findings: []` is forbidden, and
        # the constructors are what make it unbuildable.
        print(f"    wire keys: {sorted(response.to_wire())}")

    print(
        "\na binding that cannot observe a moment declines it by name; "
        "one that fires it anyway is reporting a different moment under "
        "a contract kind's name, which a caller cannot detect"
    )


if __name__ == "__main__":
    main()
