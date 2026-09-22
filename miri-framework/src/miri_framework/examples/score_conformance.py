"""Score conformance

Conformance is pass/fail. One failed MUST makes the artifact
non-conforming no matter how high the percentage climbs, because the
percentage measures earned weight while the verdict measures
obligations. The run below scores 50% and fails — and would still fail
at 95%.

A product normally loads its check definitions from the committee's
YAML through a configured registry; they are built inline here so the
example runs against nothing but this package. The shape is the same
either way, and it is worth reading once: a definition carries its own
level, weight and severity, so no caller can invent them.

Usage:
    python -m miri_framework.examples.score_conformance

Steps:
- Gather outcomes.
- Compute the gate.
- Report score, denominator and verdict together.

Category: scoring
Complexity: intermediate
Tags: conformance, must-gate, denominator
Estimated time: 10 minutes
Prerequisites: none
Related patterns: grade_a_run
Key points:
- The percentage is a share of the weight ASSESSED, so print the denominator.
- One failed MUST makes the artifact non-conforming whatever the number says.
- Raise capabilities to settle an undetermined run; do not lower the bar.
"""

from __future__ import annotations

from typing import Final

from miri_framework.engine.findings import (
    CheckOutcome,
    OutcomeStatus,
    Severity,
    Violation,
)
from miri_framework.engine.models import CheckExamples, SeveritySpec
from miri_framework.engine.registry import (
    CheckDefinition,
    CheckProvenance,
    CheckRegistry,
)
from miri_framework.scoring import ConformanceScore, conformance_score

STANDARD_VERSION: Final[str] = "0.6.0"
PLACEHOLDER_SHA: Final[str] = "0" * 40
PLACEHOLDER_DIGEST: Final[str] = "0" * 64


def define(
    check_id: str, name: str, level: str, weight: int, category: str
) -> CheckDefinition:
    """One check definition, as the committee's YAML would carry it.

    Args:
        check_id: The standard's id for the check.
        name: Its short name.
        level: MUST or SHOULD — the difference between a gate and a cost.
        weight: Points it contributes when assessed.
        category: The checklist section it belongs to.

    Returns:
        The definition.
    """
    return CheckDefinition(
        id=check_id,
        name=name,
        target="wheel",
        status="active",
        added_in=STANDARD_VERSION,
        level=level,
        category=category,
        weight=weight,
        conditional=False,
        severity=SeveritySpec(default=Severity.MEDIUM, violation_unit="file"),
        short_description=name,
        long_description=name,
        examples=CheckExamples(
            violation="a wheel shipping none", compliant="a wheel shipping one"
        ),
        suggested_fix=f"satisfy {check_id}",
        references=[],
    )


def registry() -> CheckRegistry:
    """A two-check registry with honest provenance.

    Returns:
        The registry the scorer reads levels and weights from.
    """
    definitions = [
        define("MIRI-PY-001", "Wheel structure valid", "MUST", 5, "Packaging Baseline"),
        define(
            "MIRI-PY-007", "sdk-manifest.json valid", "MUST", 5, "Agent Metadata Core"
        ),
    ]
    provenance = CheckProvenance(
        upstream_repo="miri-whl/miri-standard",
        upstream_path="standards/python/checks",
        commit_sha=PLACEHOLDER_SHA,
        checklist_version="0.3-draft",
        synced_at="2026-09-20T00:00:00Z",
        content_sha256=PLACEHOLDER_DIGEST,
        check_count=len(definitions),
    )
    return CheckRegistry({item.id: item for item in definitions}, provenance)


def grade(outcomes: list[CheckOutcome]) -> ConformanceScore:
    """Apply the gate to one run's outcomes.

    Args:
        outcomes: What the checks reported.

    Returns:
        The score, its band, and whether the artifact conforms.
    """
    return conformance_score(outcomes, registry())


def main() -> None:
    """Score a run where one MUST failed, and print the verdict."""
    outcomes = [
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
    ]

    # A registry that disagrees with itself is refused rather than
    # scored: a wrong weight would produce a number nobody could
    # reproduce from the standard.
    try:
        score = grade(outcomes)
    except ValueError as error:
        print(f"cannot score this run: {error}")
        return

    print(f"conformance {score.score}% — band {score.band.value}")
    print(f"conforming: {score.is_conforming}  must_failures: {score.must_failures}")
    print(
        "the number is earned weight; the verdict is obligations. "
        "One failed MUST decides it whatever the number says."
    )


if __name__ == "__main__":
    main()
