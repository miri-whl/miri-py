"""Plan agent steps

The standard does not leave "how should an agent approach a package"
to taste. Each task has an ordered step list, and each step names both
the action and the *vehicle* that carries it — served over the wire, or
read from the installed filesystem. Following the order is what makes
one agent's reading of a package reproducible by another.

The second half is the safety rule that rides along: URLs found in
package metadata are untrusted input. ``guard_all`` classifies them
before anything dereferences one, so a hostile or malformed URL is
rejected as data rather than followed as an instruction.

Usage:
    python -m miri_framework.examples.plan_agent_steps

Steps:
- Read the consumption map.
- Plan the read steps.
- Report what each step established.

Category: consumption
Complexity: intermediate
Tags: consumption-map, planning, read-steps
Estimated time: 10 minutes
Prerequisites: none
Related patterns: answer_agent_events, serve_metadata
Key points:
- Every read step is named and skippable, and a skip carries its reason.
- The plan reports; it never resolves a URL or opens a declared pointer.
- A thin answer must look thin — silence about skipped steps is a lie.
"""

from __future__ import annotations

from miri_framework.consume import (
    TASK_STEPS,
    GuardedUrl,
    StepSpec,
    TaskId,
    UrlDisposition,
    guard_all,
)

DECLARED_URLS = (
    "https://example.com/demo-sdk/docs",
    "http://insecure.example/mirror",
    "javascript:alert(1)",
)


def steps_for(task: TaskId) -> list[StepSpec]:
    """The ordered steps the standard defines for one task.

    Args:
        task: The task an agent is carrying out.

    Returns:
        Its steps, in the order they are meant to be taken.
    """
    return [step for step in TASK_STEPS if step.task is task]


def safe_urls(raw: tuple[str, ...]) -> list[GuardedUrl]:
    """Classify declared URLs before anything dereferences one.

    Args:
        raw: URLs as the package declared them — untrusted.

    Returns:
        One verdict per URL, in the order given.
    """
    return guard_all(list(raw))


def main() -> None:
    """Print one task's steps, then the verdict on each declared URL."""
    for task in (TaskId.FIRST_USE, TaskId.UPGRADING):
        print(f"{task.name} (§{task.value}):")
        for step in steps_for(task):
            print(
                f"  {step.ordinal}. {step.action.value:10s} "
                f"via {step.vehicle.value:10s} — {step.purpose}"
            )

    # A malformed URL is a data defect, not a crash: the guard returns
    # a verdict for every input so the caller can report all of them.
    try:
        verdicts = safe_urls(DECLARED_URLS)
    except ValueError as error:
        print(f"cannot classify the declared URLs: {error}")
        return

    print("declared URLs:")
    for verdict in verdicts:
        usable = verdict.disposition is UrlDisposition.INERT_SAFE
        print(
            f"  {verdict.raw:40s} {verdict.disposition.value:18s} "
            f"{'safe to show' if usable else 'do not dereference'}"
        )


if __name__ == "__main__":
    main()
