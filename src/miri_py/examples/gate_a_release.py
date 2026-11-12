"""Gate a release on the conformance verdict

A score is not a gate. Conformance has three answers, not two, and only
one of them is a pass: a run that could not assess a MUST returns
UNDETERMINED, which reads as 100% and must not ship. Gating on the
percentage alone lets exactly that through.

This scores a deliberately bare wheel and shows the decision a release
pipeline makes from the verdict — never from the number beside it.

Usage:
    python -m miri_py.examples.gate_a_release

Steps:
- Score the artifact.
- Read the verdict, not the percentage.
- Ship only on a conforming verdict; an undetermined one is not a pass.

Category: release
Complexity: intermediate
Tags: conformance, gating, ci
Estimated time: 5 minutes
Prerequisites: none
Related patterns: quickstart, read_a_package
Key points:
- 100% of a small denominator is not a pass — read the verdict.
- UNDETERMINED means a MUST was never assessed; it blocks a release.
- Raise capabilities (--network, --execute) to settle an undetermined run rather than lowering the bar.
Antipatterns:
- name: Gating on the percentage instead of the verdict
  severity: correctness
  wrong_code: if report.scores.conformance >= 90: ship()
  right_code: if report.scores.conformance_detail.is_conforming: ship()
  why: A run that could not assess a MUST returns UNDETERMINED and still reads as 100%, so the number alone ships a wheel whose obligation was never checked.
- name: Reporting a score without its denominator
  severity: correctness
  wrong_code: print(f"conformance: {report.scores.conformance}%")
  right_code: print(f"{c.score}% of {c.effective_denominator}")
  why: The percentage is a share of the weight that was assessed, so 100% of 48 and 100% of 12 are one number over different evidence and are not comparable.
"""

import sys
import tempfile
from pathlib import Path
from typing import Final

from miri_py.examples.quickstart import demo_wheel, score_wheel

# What the gate returns to its caller. A release pipeline reads these,
# so the undetermined case is a block and not a pass.
SHIP: Final[int] = 0
BLOCK: Final[int] = 1

# This example reports rather than gates: it prints the decision it
# would make. Returning BLOCK here would say the EXAMPLE failed, and
# the demo subject is non-conforming by design.
SUCCESS_EXIT: Final[int] = 0


def gate(wheel: Path) -> int:
    """The decision a release pipeline makes about one artifact.

    Args:
        wheel: The wheel to judge.

    Returns:
        SHIP when the verdict is conforming, BLOCK otherwise — including
        when the verdict is undetermined, which is not a pass.
    """
    conformance = score_wheel(wheel).scores.conformance_detail
    return SHIP if conformance.is_conforming else BLOCK


def main() -> int:
    """Score a bare wheel and print the decision it earns.

    Returns:
        Process exit code: always 0. The subject's verdict is printed,
        not returned.
    """
    with tempfile.TemporaryDirectory() as workspace:
        wheel = demo_wheel(Path(workspace))
        conformance = score_wheel(wheel).scores.conformance_detail
        decision = gate(wheel)

    # The number and the verdict are printed together on purpose: the
    # percentage is a share of the weight that was ASSESSED, so it means
    # nothing without the denominator or the verdict beside it.
    print(
        f"Conformance: {conformance.score}% of "
        f"{conformance.effective_denominator} ({conformance.band})"
    )
    print(f"Verdict:     {conformance.verdict().describe(conformance.verdict_count())}")
    print(f"Decision:    {'SHIP' if decision == SHIP else 'BLOCK'}")
    return SUCCESS_EXIT


if __name__ == "__main__":
    sys.exit(main())
