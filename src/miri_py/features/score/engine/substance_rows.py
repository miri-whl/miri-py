"""The two substance rows that price their own gap.

Every other row is a presence question — the document ships or it does
not. These two are measurements against a target, so they must also
answer "how much more, and what will it cost", in the unit a maintainer
actually spends: whole example files, doc files to edit. The arithmetic
lives here because it is the only part of the inventory that reasons
rather than reports.
"""

from __future__ import annotations

from typing import Final

from miri_framework.reporting.substance_models import (
    TARGET_DOCS_COVERAGE,
    TARGET_EXAMPLE_COVERAGE,
    SubstanceDocument,
    symbols_to_reach,
)

from .substance_lenses import DocsLens, ExamplesLens, SurfaceLens, suggest_symbols

#: Policy keys in policy/substance.yaml — one per situation.
FIX_EXAMPLES_THIN: Final[str] = "examples_thin"

#: What a teaching row says when its content is sound but installs
#: outside the package. It names no count: the layout row owns the
#: arithmetic of the move, and two rows pricing one fix is how a report
#: comes to contradict itself.
ORPHANED_CONTENT_POINTER: Final[str] = (
    "content is sound but installs outside the import package — no move "
    "is owed here; the layout row prices it and names every path"
)
FIX_DOCS_NO_CODE: Final[str] = "docs_no_code"
FIX_DOCS_NO_TEACHING_CODE: Final[str] = "docs_no_teaching_code"
FIX_DOCS_NAME_TOO_LITTLE: Final[str] = "docs_name_too_little"
DOCS_MENTION_FLOOR: Final[float] = 0.1
#: Docs score split: mention coverage carries 0.6, per-teaching-file
#: runnable code carries 0.4.
DOCS_MENTION_WEIGHT: Final[float] = 0.6
DOCS_TEACHING_WEIGHT: Final[float] = 0.4
#: Silent teaching docs named in the fix before a count speaks alone.
TEACHING_FILES_NAMED: Final[int] = 6
#: Untouched subsystems named in the examples work order.
MODULES_NAMED: Final[int] = 4
#: Above this many examples owed, the target is reported as a long haul
#: rather than a next step — the floors are provisional until T2
#: calibration, and a number nobody can reach reads as noise.
LONG_HAUL_EXAMPLES: Final[int] = 6


def examples_owed(examples: ExamplesLens, surface: SurfaceLens) -> int:
    """How many more examples this package's own density implies.

    Args:
        examples: The measured examples.
        surface: The surface they are joined against.

    Returns:
        Example files still owed, 0 when the target is met and 1 when
        nothing ships yet (something must be written before a median
        exists to divide by).
    """
    needed = symbols_to_reach(TARGET_EXAMPLE_COVERAGE, len(surface.names))
    owed = needed - examples.exercised
    if owed <= 0:
        return 0
    density = examples.median_new()
    return -(-owed // density) if density else 1


def examples_gap(examples: ExamplesLens, surface: SurfaceLens) -> str:
    """The arithmetic between what is covered and what is asked.

    Prices the gap in the unit the maintainer actually spends — whole
    examples — using this package's own median example rather than an
    assumed one.

    Args:
        examples: The measured examples.
        surface: The surface they are joined against.

    Returns:
        One sentence stating the gap, the density, and the cost.
    """
    total = len(surface.names)
    owed = symbols_to_reach(TARGET_EXAMPLE_COVERAGE, total) - examples.exercised
    if owed <= 0:
        return ""
    density = examples.median_new()
    if not density:
        return (
            f"{examples.exercised} of {total} declared symbols covered; "
            f"the {TARGET_EXAMPLE_COVERAGE:.0%} target is {owed} more. "
        )
    needed = -(-owed // density)
    if needed > LONG_HAUL_EXAMPLES:
        return (
            f"{examples.exercised} of {total} declared symbols covered. "
            f"Your median example adds {density}, so the "
            f"{TARGET_EXAMPLE_COVERAGE:.0%} target is roughly {needed} more "
            "examples - a long haul, and these floors stay provisional "
            "until T2 calibration. Cover untouched subsystems first; the "
            "percentage follows. "
        )
    return (
        f"{examples.exercised} of {total} declared symbols covered; "
        f"{owed} short of the {TARGET_EXAMPLE_COVERAGE:.0%} target. Your "
        f"median example adds {density}, so about {needed} more would "
        "close it. "
    )


def untouched_modules(examples: ExamplesLens, surface: SurfaceLens) -> str:
    """Subsystems the examples never reach, largest first.

    A flat symbol count is not a task. "The reporting subsystem
    declares 35 symbols and no example touches one" names the file to
    write next.

    Args:
        examples: The measured examples.
        surface: The surface with its per-module grouping.

    Returns:
        One sentence naming the untouched subsystems, or "".
    """
    untouched = [
        (module, len(symbols))
        for module, symbols in surface.by_module.items()
        if not (symbols & examples.used)
    ]
    if not untouched:
        return ""
    ranked = sorted(untouched, key=lambda item: -item[1])[:MODULES_NAMED]
    named = ", ".join(f"{module} ({count})" for module, count in ranked)
    return f"No example touches these subsystems, symbol counts in brackets: {named}. "


def examples_row(
    examples: ExamplesLens,
    surface: SurfaceLens,
    suggestions: str,
    fixes: dict[str, str],
    package: str,
    executed: bool = False,
) -> SubstanceDocument:
    """The examples row: union coverage, orphaning noted, not hidden."""
    total = len(surface.names)
    coverage = examples.exercised / total if total else 0.0
    orphan_note = ""
    if examples.orphaned and not examples.discoverable:
        orphan_note = (
            f" (ALL {len(examples.orphaned)} orphaned at install "
            "- see the layout row)"
        )
    elif examples.orphaned:
        orphan_note = (
            f" ({len(examples.orphaned)} orphaned at install - see the layout row)"
        )
    return SubstanceDocument(
        name="examples/",
        present=examples.count > 0,
        score=round(min(coverage / TARGET_EXAMPLE_COVERAGE, 1.0), 2),
        target=(
            f"exercise ≥{TARGET_EXAMPLE_COVERAGE:.0%} of the "
            f"{surface.label} surface "
            f"({symbols_to_reach(TARGET_EXAMPLE_COVERAGE, total)} of {total} symbols) "
            "— teaching value only; placement is the layout row's score"
        ),
        tool=(
            "AST identifier join + radon complexity"
            + ("; executed this run" if executed else "; READ, NOT RUN this run")
        ),
        measured=(
            "absent"
            if not examples.count
            else f"{examples.count} file(s){orphan_note} · exercises "
            f"{examples.exercised}/{total} {surface.label} symbols"
        ),
        effort=(
            0
            if not total or coverage >= TARGET_EXAMPLE_COVERAGE
            else examples_owed(examples, surface)
        ),
        effort_unit="example file(s) to write",
        fix=(
            ORPHANED_CONTENT_POINTER
            if (not total or coverage >= TARGET_EXAMPLE_COVERAGE)
            and examples.orphaned
            and not examples.discoverable
            else ""
            if not total or coverage >= TARGET_EXAMPLE_COVERAGE
            else fixes[FIX_EXAMPLES_THIN].format(
                symbols=suggestions,
                gap=examples_gap(examples, surface),
                modules=untouched_modules(examples, surface),
                package=package or "the import package",
            )
        ),
        details=list(examples.details),
    )


def docs_row(
    docs: DocsLens,
    surface: SurfaceLens,
    suggestions: str,
    fixes: dict[str, str],
    orphaned: int = 0,
) -> SubstanceDocument:
    """The docs row: mention coverage AND per-teaching-file code.

    The bug the split formula replaces: one generated README block let
    the whole docs row claim "nothing owed" while the TEACHING docs
    had zero runnable code and 7% mention. The judgment is per
    teaching file now, and the direction names them.
    """
    total = len(surface.names)
    coverage = docs.mentioned / total if total else 0.0
    if docs.teaching_without_code:
        distinct: list[str] = []
        for name in docs.teaching_without_code:
            if name not in distinct:
                distinct.append(name)
        named = ", ".join(distinct[:TEACHING_FILES_NAMED])
        overflow = len(distinct) - TEACHING_FILES_NAMED
        if overflow > 0:
            named += f" (+{overflow} more)"
        # The cost, in the unit the maintainer spends: files to edit,
        # not symbols to chase. This is what makes the row comparable
        # with the examples row, where the unit is files to write.
        cost = f"{len(distinct)} file(s) to edit"
        blocks = docs.self_contained_blocks + docs.unbound_blocks
        containment = ""
        if docs.unbound_blocks:
            containment = (
                f"{docs.unbound_blocks} of {blocks} existing block(s) "
                "already assume a name the document never establishes, so "
                "a reader cannot copy them as they stand. "
            )
        fix = fixes[FIX_DOCS_NO_TEACHING_CODE].format(
            files=named,
            symbols=suggestions,
            cost=cost,
            containment=containment,
        )
    elif docs.code_blocks == 0:
        fix = fixes[FIX_DOCS_NO_CODE]
    elif total and coverage < DOCS_MENTION_FLOOR:
        fix = fixes[FIX_DOCS_NAME_TOO_LITTLE].format(
            mentioned=docs.mentioned,
            total=total,
            label=surface.label,
            floor=f"{DOCS_MENTION_FLOOR:.0%}",
            symbols=suggest_symbols(surface, docs.words),
        )
    elif orphaned:
        fix = ORPHANED_CONTENT_POINTER
    else:
        fix = ""
    # The layout row prices moving orphaned docs. Any other fix touches at
    # least one file, and a row priced at nothing is left out of the work
    # order.
    effort = (
        max(len(set(docs.teaching_without_code)), 1)
        if fix and fix != ORPHANED_CONTENT_POINTER
        else 0
    )
    return SubstanceDocument(
        name="docs/",
        present=docs.files > 0,
        score=round(
            DOCS_MENTION_WEIGHT * min(coverage / TARGET_DOCS_COVERAGE, 1.0)
            + DOCS_TEACHING_WEIGHT
            * (1.0 - (len(docs.teaching_without_code) / max(docs.teaching_total, 1))),
            2,
        )
        if docs.files
        else 0.0,
        target=(
            f"mention ≥{TARGET_DOCS_COVERAGE:.0%} of the "
            f"{surface.label} surface "
            f"({symbols_to_reach(TARGET_DOCS_COVERAGE, total)} of {total}) AND "
            "≥1 runnable block per teaching doc (60/40 split) — teaching "
            "value only; placement is the layout row's score"
        ),
        tool="identifier join + fenced-block count",
        measured=(
            f"{docs.files} .md in the wheel, {docs.total_bytes // 1024}KB · names "
            f"{docs.mentioned}/{total} {surface.label} symbols · "
            f"{docs.code_blocks} fenced python block(s), "
            f"{docs.self_contained_blocks} of which a reader can copy and run"
            if docs.files
            else "absent"
        ),
        effort=effort,
        effort_unit=("doc file(s) to edit" if docs.files else "doc file(s) to write"),
        fix=fix,
        details=list(docs.details),
    )
