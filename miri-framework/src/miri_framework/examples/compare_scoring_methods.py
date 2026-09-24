"""Compare scoring methods

Health is a dashboard, not a gate, and a dashboard is only readable if
you know what it measures. The four methods below disagree on purpose:
weighted-linear deducts a flat cost per severity, exponential decay
punishes the first few violations hardest, tiered penalty applies bands,
and risk-weighted composites severity with frequency. Handed identical
counts they return different numbers, none of them wrong.

Which is why a health score is never reported bare. Every score carries
the method and profile that produced it, because "82" means nothing
until you know which of these said it.

Usage:
    python -m miri_framework.examples.compare_scoring_methods

Steps:
- Build one set of violations.
- Grade it under each method.
- Compare the spread.

Category: scoring
Complexity: advanced
Tags: scoring-methods, profiles, severity
Estimated time: 15 minutes
Prerequisites: none
Related patterns: grade_a_run
Key points:
- The same violations grade differently under different methods — say which you used.
- A naked score is unreadable; publish the method and profile beside it.
- Profiles change severity weighting, not what counts as a failure.
"""

from __future__ import annotations

from miri_framework.scoring.base import (
    QualityLevel,
    ScoreExplanation,
    ScoringMethod,
    ScoringMethodName,
    ScoringPreset,
    ScoringResult,
    ViolationCount,
    ViolationSeverity,
)
from miri_framework.scoring.factory import ScoringFactory


def observed_violations() -> ViolationCount:
    """One run's violations, bucketed by severity.

    Returns:
        The counts every method below is handed.
    """
    return ViolationCount(low=2, minor=1, medium=3, high=1)


def grade_each_way(violations: ViolationCount) -> dict[str, float]:
    """Score one set of violations under every built-in method.

    Args:
        violations: The counts to grade.

    Returns:
        Method name to score, in the order the methods are declared.
    """
    scores: dict[str, float] = {}
    for method_name in ScoringMethodName:
        method: ScoringMethod = ScoringFactory.create(method_name.value)
        scores[method_name.value] = method.calculate_score(violations)
    return scores


def explain(method_name: str, violations: ViolationCount) -> ScoreExplanation:
    """The full working behind one method's number.

    Args:
        method_name: Which method to run.
        violations: The counts to grade.

    Returns:
        The explanation: base score, deduction, and the methodology
        sentence describing how the deduction was reached.
    """
    return ScoringFactory.create(method_name).explain_score(violations)


def main() -> None:
    """Grade one run every way, then explain one of the numbers."""
    violations = observed_violations()
    print(
        f"{violations.total()} violation(s): "
        + ", ".join(
            f"{severity.name.lower()}={count}"
            for severity, count in violations.by_severity().items()
            if count
        )
    )

    # The spread is the point: these are the same violations every time.
    print("\nthe same run, four methods:")
    for name, score in grade_each_way(violations).items():
        print(f"  {name:20s} {score:6.2f}  {QualityLevel.for_score(score).value}")

    print("\npresets are named configurations of those methods:")
    for preset in ScoringPreset:
        print(f"  {preset.value}")

    detail = explain(ScoringMethodName.WEIGHTED_LINEAR.value, violations)
    print(f"\nhow {detail.method} reached {detail.final_score}:")
    print(f"  base {detail.base_score} − {detail.score_reduction} deducted")

    # The method-specific working is genuinely optional: an explanation
    # carries the numbers either way, and only a method that has a
    # formula to show fills this in.
    methodology = detail.methodology
    if methodology is None:
        print("  (this method publishes no formula)")
    else:
        print(f"  {methodology.formula}")
        print(f"  per-severity cost: {methodology.weights}")

    # The same explanation as the reporting model carries it, so a
    # report and a console print can never disagree about a number.
    result = ScoringResult.from_explanation(detail)
    print(f"  as reported: {result.final_score} ({result.quality_level})")

    # An unknown method is refused rather than quietly scored as the
    # default — a silent fallback is how a run gets graded by something
    # nobody chose.
    try:
        ScoringFactory.create("vibes")
    except ValueError as error:
        print(f"\nunknown method refused: {error}")

    print(
        f"\nseverity ranks {ViolationSeverity.LOW.value}-"
        f"{ViolationSeverity.CRITICAL.value}; a health score without its "
        "method and profile is not a score, it is a rumour"
    )


if __name__ == "__main__":
    main()
