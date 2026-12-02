"""The report's summary half: the verdict lines and the lens bars.

Split from `pdf_report` when it crossed the 700-line cap. This is what
the reader sees before any table — the two verdict sentences, the
section bars, and the substance lenses — and it is where a number has to
agree with the table further down. The lens targets below are the same
ones the substance rows are scored against, deliberately: a bar and a
row disagreeing about one artifact is two answers to one question.
"""

from __future__ import annotations

from typing import Final

from ..engine.policy import get_policy
from ..engine.registry import CheckRegistry
from .lint_report import LintReport, ReportSection, WireStatus
from .presentation import SectionBar, SectionTier, SubstanceBar

BAR_PRECISION: Final[int] = 1
#: A fraction as a percentage.
_FULL_BAR: Final[float] = 100.0
#: `CheckLevel.initial` for a MUST check.
LEVEL_MUST_INITIAL: Final[str] = "M"

TARGET_EXAMPLE_COVERAGE: Final[float] = 0.30
TARGET_DOCS_COVERAGE: Final[float] = 0.30
TARGET_DOCSTRING_COVERAGE: Final[float] = 0.90
#: Usage patterns are counted, not shared: three naming real symbols.
TARGET_PATTERNS: Final[int] = 3


#: The shares each coverage lens is scored against, matching the
#: substance rows exactly — a bar and a row that disagree about the same
#: artifact are two answers to one question.
def _against(measured: float, target: float) -> float:
    """How far a measurement got toward its target, capped at full.

    Args:
        measured: The measured fraction.
        target: The fraction the row is scored against.

    Returns:
        Progress toward the target, 0.0 to 1.0.
    """
    if target <= 0:
        return 1.0
    return min(measured / target, 1.0)


def _substance_bars(report: LintReport) -> list[SubstanceBar]:
    """The substance lens bars, shaped for the template.

    Args:
        report: The lint-report-v1 document.

    Returns:
        label/value/percent/tier rows; empty when unmeasured.
    """
    substance = report.scores.substance
    if substance is None:
        return []
    docstring_fraction = (
        substance.docstrings_documented / substance.docstrings_total
        if substance.docstrings_total
        else 0.0
    )
    # Each bar is read against the target its own row is scored against,
    # not against a scale invented here. Coverage of 34.6% filled a
    # bronze bar on a 0.9/0.5/0.25 ladder while the table two inches
    # below scored the same artifact 100 for clearing its 30% target —
    # two readings of one measurement, in one section, disagreeing.
    example_target = int(substance.api_symbols * TARGET_EXAMPLE_COVERAGE + 0.5)
    docs_target = int(substance.api_symbols * TARGET_DOCS_COVERAGE + 0.5)
    rows = [
        (
            "Examples exercise surface",
            f"{substance.symbols_exercised}/{substance.api_symbols} symbols "
            f"(target {example_target})",
            _against(substance.example_coverage, TARGET_EXAMPLE_COVERAGE),
        ),
        (
            "Docs mention surface",
            f"{substance.symbols_mentioned}/{substance.api_symbols} symbols "
            f"(target {docs_target})",
            _against(substance.docs_coverage, TARGET_DOCS_COVERAGE),
        ),
        (
            "Manifest purposes filled",
            f"{substance.purposes_fraction:.1%}",
            substance.purposes_fraction,
        ),
        (
            "Source docstrings",
            f"{substance.docstrings_documented}/{substance.docstrings_total}"
            if substance.docstrings_total
            else "-",
            _against(docstring_fraction, TARGET_DOCSTRING_COVERAGE),
        ),
        (
            f"Usage patterns (target {TARGET_PATTERNS})",
            str(substance.patterns_naming_real),
            min(substance.patterns_naming_real / TARGET_PATTERNS, 1.0),
        ),
    ]

    return [
        SubstanceBar(
            label=label,
            value=value,
            # Rounded for the bar's width, and the tier taken from the
            # unrounded value, as `_section_bar` does for the same
            # reason: 89.6% rounds to 90 and must not therefore be
            # drawn in the tier that 90 earns.
            percent=round(fraction * _FULL_BAR),
            tier=SectionTier.for_progress(fraction * _FULL_BAR),
        )
        for label, value, fraction in rows
    ]


def _verdict_line(report: LintReport) -> str:
    """The Conformance card's one-line verdict.

    Built its own three-way branch, which made this the third place the
    same three answers were spelled out — after the CLI panel and the
    shipped example. The report decides; this renders.

    Args:
        report: The lint-report-v1 document.

    Returns:
        The verdict, with the count of checks behind it.
    """
    detail = report.scores.conformance_detail
    return detail.verdict().describe(detail.verdict_count())


def _core_line(report: LintReport, registry: CheckRegistry) -> str:
    """The Conformance card's Miri Core on-ramp line.

    Args:
        report: The lint-report-v1 document.
        registry: Canonical definitions, for MUST levels.

    Returns:
        Core conformance status. A skipped Core MUST forbids the word
        CONFORMING — the panel caught the header declaring Core
        conformance while MIRI-PY-040 sat unassessed in the table.
    """
    core = get_policy().core_profile
    unassessed_core_must = sorted(
        entry.check_id
        for entry in report.outcomes
        if entry.status is WireStatus.SKIPPED
        and entry.check_id in core
        and registry.get(entry.check_id).level.initial == LEVEL_MUST_INITIAL
    )
    if report.scores.core_conforming:
        if unassessed_core_must:
            return (
                f"Miri Core profile: no Core failures — "
                f"{len(unassessed_core_must)} Core MUST not assessed"
            )
        return "Miri Core profile: CONFORMING"
    core_failing = sorted(
        check_id for check_id in report.must_failures if check_id in core
    )
    if not core_failing:
        return "Miri Core profile: not yet conforming"
    return (
        f"Miri Core profile: {len(core_failing)} Core check(s) still "
        "failing — pass every Core check to reach the on-ramp"
    )


def _section_bar(section: ReportSection) -> SectionBar:
    """One section's bar row.

    Args:
        section: The report's section entry.

    Returns:
        The row, with the percentage rounded for display and its tier
        picked from the unrounded value.
    """
    percent = section.percent
    return SectionBar(
        category=section.category,
        earned=section.earned,
        possible=section.possible,
        percent=round(percent, BAR_PRECISION),
        tier=SectionTier.for_percent(percent),
        skipped=section.skipped,
    )


def _section_bars(report: LintReport) -> list[SectionBar]:
    """The report's sections as bar-graph rows.

    Args:
        report: The lint report.

    Returns:
        One row per section, in report order.
    """
    return [_section_bar(section) for section in report.sections]
