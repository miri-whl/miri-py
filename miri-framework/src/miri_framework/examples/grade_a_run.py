"""Grade a run

Conformance and health answer different questions and must never be
collapsed. Conformance is a gate: one failed MUST makes the artifact
non-conforming whatever the number says. Health grades the severity of
what went wrong, and is a dashboard rather than a gate.

The third outcome below is the one worth studying: a SKIPPED check is
not a failure and never costs points. It leaves the denominator
instead, which is why a run can report full marks and still withhold a
verdict — the honest answer when a MUST was never assessed.

Usage:
    python -m miri_framework.examples.grade_a_run

Steps:
- Collect the run's outcomes.
- Score conformance and health separately.
- Read the verdict, not the percentage.

Category: scoring
Complexity: intermediate
Tags: conformance, health, skipped-checks
Estimated time: 10 minutes
Prerequisites: none
Related patterns: score_conformance, compare_scoring_methods
Key points:
- Conformance gates; health grades. Collapsing them hides a failed MUST.
- A skipped check costs nothing — it leaves the denominator instead.
- Full marks with an unassessed MUST is UNDETERMINED, not a pass.
"""

from __future__ import annotations

from miri_framework.engine.findings import (
    CheckOutcome,
    OutcomeStatus,
    Severity,
    SkipReason,
    Violation,
)
from miri_framework.scoring import HealthScore, health_score


def observed_outcomes() -> list[CheckOutcome]:
    """One run's outcomes: a pass, a failure, and an unassessed MUST.

    Returns:
        The outcomes, as a family's checks would report them.
    """
    return [
        CheckOutcome(check_id="MIRI-PY-001", status=OutcomeStatus.PASSED),
        CheckOutcome(
            check_id="MIRI-PY-007",
            status=OutcomeStatus.FAILED,
            violations=[
                Violation(
                    check_id="MIRI-PY-007",
                    severity=Severity.HIGH,
                    message="api_index entry names a module that does not import",
                    location="agent-metadata/sdk-manifest.json",
                )
            ],
        ),
        # Not a failure: the runner had no execution capability, so the
        # check never ran. It is excluded from the denominator, and the
        # grade stays undetermined until a run assesses it.
        CheckOutcome(
            check_id="MIRI-PY-015",
            status=OutcomeStatus.SKIPPED,
            skip_reason=SkipReason.EXECUTION_DISABLED,
        ),
    ]


def grade(outcomes: list[CheckOutcome]) -> HealthScore:
    """Score one run's outcomes by violation severity.

    Args:
        outcomes: What the checks reported.

    Returns:
        The health score: the number, the method and profile that
        produced it, and how many violations it weighed.
    """
    return health_score(outcomes)


def main() -> None:
    """Grade a run and print what each outcome contributed."""
    outcomes = observed_outcomes()

    # Scoring refuses malformed input rather than guessing a number:
    # a caller that built an outcome wrongly should hear about it here,
    # not read a plausible score that means nothing.
    try:
        score = grade(outcomes)
    except ValueError as error:
        print(f"cannot grade this run: {error}")
        return

    for outcome in outcomes:
        detail = outcome.skip_reason.value if outcome.skip_reason else ""
        for violation in outcome.violations:
            detail = f"{violation.severity.value}: {violation.message}"
        print(f"  {outcome.check_id}  {outcome.status.value:8s} {detail}")

    print(
        f"health {score.score} via {score.method} ({score.profile}) over "
        f"{score.violation_count} violation(s)"
    )
    print(
        "the skipped MUST costs nothing and is owed a verdict: "
        "re-run with execution enabled to settle it"
    )


if __name__ == "__main__":
    main()
