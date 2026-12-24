"""Rendering one scored wheel to the Rich console.

Split out of `score_cmd` when it crossed the file-size cap: the command
decides what to run and where output goes, and this decides what a
reader sees. The two changed for different reasons every time — a new
lens meant a new table here, a new flag meant new wiring there — which
is the definition of separate responsibilities.

Every renderer takes the finished report and prints; none of them
computes a number the report does not already carry.
"""

from __future__ import annotations

import textwrap
from typing import Final

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table

from ..engine import CheckOutcome, CheckRegistry, OutcomeStatus
from ..engine.lint_report import LintReport, SubstanceMetrics
from ..engine.presentation import SectionTier

_STATUS_GLYPHS: Final[dict[OutcomeStatus, str]] = {
    OutcomeStatus.PASSED: "[green]✓ pass[/green]",
    OutcomeStatus.FAILED: "[red]✗ fail[/red]",
    OutcomeStatus.SKIPPED: "[yellow]– skip[/yellow]",
}

_BAND_STYLES: Final[dict[str, str]] = {
    "gold": "bold yellow",
    "silver": "bold white",
    "bronze": "bold dark_orange",
    "non-conforming": "bold red",
}


def render_summary(
    console: Console, report: LintReport, registry: CheckRegistry
) -> None:
    """Render the two-score summary panel.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document.
        registry: The vendored definitions (names for the MUST failures).
    """
    conformance = report.scores.conformance_detail
    health = report.scores.health_detail
    band = conformance.band
    band_style = _BAND_STYLES.get(band, "bold")
    # Three states, not two. A forfeited MUST leaves the artifact
    # neither known to conform nor known to fail, and printing
    # NON-CONFORMING for it would assert a failure nobody established.
    # Spelled out here and again in the shipped example until the
    # report learned to answer it: one decision, one vocabulary.
    verdict = conformance.verdict().describe(conformance.verdict_count())
    lines = [
        # `/100` until 0.5.0: the denominator is now the weight that was
        # assessed, and 100% of 55 and 100% of 64 are different claims.
        # The band is not repeated beside the verdict — it *is* the
        # verdict, and printing both said the same word twice.
        f"Conformance: [bold]{conformance.score}%[/bold] of "
        f"{conformance.effective_denominator} "
        f"([{band_style}]{verdict}[/{band_style}])",
        f"Health:      [bold]{health.score}[/bold]/100 "
        f"via {health.method}/{health.profile} "
        f"({health.violation_count} violation(s))",
    ]
    if conformance.must_failures:
        lines.append("[red]MUST failures — non-conforming regardless of score:[/red]")
        lines.extend(
            f"  [red]•[/red] {check_id} — {registry.get(check_id).name}"
            for check_id in conformance.must_failures
        )
    if conformance.forfeited:
        lines.append(
            f"[yellow]Forfeited (skipped):[/yellow] "
            f"{len(conformance.forfeited)} check(s)"
        )
    console.print(
        Panel(
            "\n".join(lines),
            title=f"MIRI Score — {report.artifact.name} " f"{report.artifact.version}",
            border_style=band_style.split()[-1],
        )
    )


_SECTION_BAR_WIDTH: Final[int] = 24
_FULL_BAR: Final[float] = 100.0


#: How many cascade children to name before summarising the rest. Nine
#: numeric ids and their separators fit an indented 80-column line; past
#: that the list is evidence of scale rather than something a reader
#: reads item by item.
_CLEARS_NAMED: Final[int] = 9

#: Floor for wrapping fix steps. A very narrow terminal would
#: otherwise wrap every step to one word per line.
_MIN_WRAP_WIDTH: Final[int] = 48


def _cleared_ids(clears: list[str]) -> str:
    """The cascade children a root clears, as a readable list.

    Args:
        clears: Their full check ids.

    Returns:
        A count and the numeric suffixes, the tail summarised when there
        are more than fit on one line.
    """
    numbers = [item.rsplit("-", 1)[-1] for item in clears]
    shown = ", ".join(numbers[:_CLEARS_NAMED])
    remaining = len(numbers) - _CLEARS_NAMED
    if remaining > 0:
        shown = f"{shown} +{remaining} more"
    return f"{len(numbers)}: {shown}"


#: Indents for a fix step and its wrapped continuation.
_STEP_BULLET: Final[str] = "     • "
_STEP_HANGING: Final[str] = "       "


def _fix_steps(console: Console, steps: list[str]) -> list[str]:
    """One check's remediation steps, wrapped and escaped for Rich.

    Escaped because the steps are the only place the output names the
    TOML tables a producer has to edit, and Rich reads `[project]` and
    `[tool.miri.lifecycle]` as style markup and prints **nothing** in
    their place. Unescaped, the one instruction a blocked producer came
    for is the one word the renderer deletes.

    Wrapped here rather than by Rich so a continuation line lines up
    under its own bullet instead of under the step before it.

    Args:
        console: The console, for its width.
        steps: The definition's remediation steps, as written upstream.

    Returns:
        Ready-to-print lines, empty when there are no steps.
    """
    width = max(console.width, _MIN_WRAP_WIDTH)
    lines: list[str] = []
    for step in steps:
        wrapped = textwrap.wrap(
            step,
            width=width,
            initial_indent=_STEP_BULLET,
            subsequent_indent=_STEP_HANGING,
        )
        lines.extend(escape(line) for line in wrapped)
    return lines


def render_first_move(console: Console, report: LintReport) -> None:
    """What to fix first, and what fixing it clears.

    The conformance twin of `render_work_order`. A wheel with no
    `agent-metadata/` fails thirteen MUST checks, and this command
    printed thirteen rows of `✗ fail  lifecycle.json` and no
    instruction — while the definitions carrying `suggested_fix`, and
    the prerequisite chain that collapses those thirteen into one root,
    were already loaded in memory. The remedy reached the PDF only, so
    the producers who most needed it were the ones who never generated
    a PDF. Two consumer teams reported the lifecycle checks as
    unsatisfiable in one month, having read the output that says which
    checks failed and nothing about what to declare.

    Cascade children are named but not instructed. Twelve of those
    thirteen clear themselves once their prerequisite passes, and
    issuing twelve more fix lines would misreport the size of the job.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document, which carries the triage.
    """
    move = report.first_move
    if move is None:
        return
    roots = len(move.groups)
    console.print(
        f"\n[bold]First move — {move.total} MUST failure(s), "
        f"{roots} root cause(s)[/bold]"
    )
    if move.layout_note:
        console.print(f"  [yellow]{escape(move.layout_note)}[/yellow]")
    for position, group in enumerate(move.groups, 1):
        console.print(f"  {position}. [red]{group.root}[/red] — {escape(group.name)}")
        if group.suggested_fix:
            console.print(f"     {escape(group.suggested_fix)}")
        if group.clears:
            # On its own line, and numeric. Appended to the name it ran
            # past 80 columns and Rich broke it mid-list, so the ids
            # wrapped as "020,\n021," and read as two separate facts.
            console.print(f"     [dim]clears {_cleared_ids(group.clears)}[/dim]")
        for line in _fix_steps(console, group.steps):
            console.print(f"[dim]{line}[/dim]")
    if move.command:
        console.print(f"  [bold]Then run:[/bold] {move.command}")


def render_movement(console: Console, report: LintReport) -> None:
    """What moved since the report named by --compare-to.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document.
    """
    moved = report.comparison
    if moved is None:
        return
    console.print(
        f"\n[bold]Since {moved.against}[/bold] ({moved.against_run.describe()})"
    )
    if not moved.comparable:
        console.print(
            "  [yellow]not directly comparable — the runs had different "
            "capabilities, so the numbers measure different things[/yellow]"
        )
    if moved.conformance_before != report.scores.conformance:
        console.print(
            f"  conformance {moved.conformance_before}% of "
            f"{moved.denominator_before} → {report.scores.conformance}% of "
            f"{report.scores.effective_denominator}"
        )
    for row in moved.rows:
        was = "n/a" if row.before < 0 else f"{row.before * 100:.0f}"
        now = "n/a" if row.after < 0 else f"{row.after * 100:.0f}"
        arrow = "[green]▲[/green]" if row.after > row.before else "[red]▼[/red]"
        console.print(f"  {arrow} {row.name}: {was} → {now}")
    if moved.cleared:
        console.print(f"  [green]no longer owed:[/green] {', '.join(moved.cleared)}")
    if moved.newly_owed:
        console.print(f"  [red]newly owed:[/red] {', '.join(moved.newly_owed)}")
    if not (moved.rows or moved.cleared or moved.newly_owed):
        console.print("  nothing moved")


def render_sections(console: Console, report: LintReport) -> None:
    """Render the per-section score bars.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document (its ``sections`` array).
    """
    sections = report.sections
    if not sections:
        return
    table = Table(
        title="Section Scores",
        show_header=True,
        header_style="bold cyan",
        expand=False,
    )
    table.add_column("Section")
    table.add_column("Score", justify="right")
    table.add_column("")
    for section in sections:
        percent = section.percent
        style = SectionTier.for_percent(percent).color
        filled = round(_SECTION_BAR_WIDTH * percent / _FULL_BAR)
        bar = "█" * filled + "░" * (_SECTION_BAR_WIDTH - filled)
        table.add_row(
            section.category,
            f"{section.earned} / {section.possible}",
            f"[{style}]{bar}[/{style}]",
        )
    console.print(table)


def render_checks_table(
    console: Console, registry: CheckRegistry, outcomes: list[CheckOutcome]
) -> None:
    """Render the per-check results grouped by checklist category.

    Args:
        console: The Rich console to print to.
        registry: The vendored definitions (names, categories, weights).
        outcomes: One outcome per active check.
    """
    by_id = {outcome.check_id: outcome for outcome in outcomes}
    table = Table(show_header=True, header_style="bold cyan", expand=False)
    table.add_column("Check", style="dim")
    table.add_column("Name")
    table.add_column("Lvl", justify="center")
    table.add_column("Wt", justify="right")
    table.add_column("Result", justify="left")
    table.add_column("Detail", overflow="fold", max_width=48)

    previous_category: str | None = None
    for definition in registry.active():
        outcome: CheckOutcome = by_id[definition.id]
        if definition.category != previous_category:
            table.add_section()
            table.add_row(f"[bold]{definition.category}[/bold]", "", "", "", "", "")
            previous_category = definition.category
        # The same three branches the PDF renderer computes, and they
        # disagreed about the words: this printed the skip reason's
        # enum value with underscores swapped — "condition not
        # applicable", "network" — where the PDF said "not applicable"
        # and named the flag that would answer it. The reason describes
        # itself now, and both renderers say the same thing.
        detail = outcome.detail()
        table.add_row(
            definition.id,
            definition.name,
            definition.level.initial,
            str(definition.weight),
            _STATUS_GLYPHS[outcome.status],
            detail,
        )
    console.print(table)


def _substance_bars(
    substance: SubstanceMetrics,
) -> list[tuple[str, str, float]]:
    """The lens rows the substance bar table draws.

    Args:
        substance: The measured lenses.

    Returns:
        (label, printed value, 0..1 fraction) per bar.
    """
    docstring_fraction = (
        substance.docstrings_documented / substance.docstrings_total
        if substance.docstrings_total
        else 0.0
    )
    docstring_value = (
        f"{substance.docstrings_documented}/{substance.docstrings_total}"
        if substance.docstrings_total
        else "-"
    )
    purpose_fraction = substance.purposes_fraction
    return [
        (
            "Examples exercise surface",
            f"{substance.symbols_exercised}/{substance.api_symbols} symbols",
            substance.example_coverage,
        ),
        (
            "Docs mention surface",
            f"{substance.symbols_mentioned}/{substance.api_symbols} symbols",
            substance.docs_coverage,
        ),
        (
            "Manifest purposes filled",
            f"{purpose_fraction:.1%}",
            purpose_fraction,
        ),
        (
            "Source docstrings",
            docstring_value,
            docstring_fraction,
        ),
        (
            "Usage patterns (vs 3)",
            str(substance.patterns_naming_real),
            min(substance.patterns_naming_real / 3, 1.0),
        ),
    ]


#: Rich style per layout-node status (see substance_layout statuses).
_DRIFT_STYLES: Final[dict[str, str]] = {
    "attached": "green",
    "present": "green",
    "orphaned": "bold red",
    "detached": "yellow",
    "partial": "yellow",
    "incoming": "yellow",
    "misplaced": "bold red",
    "missing": "dim",
}


def _render_layout_drift(console: Console, substance: SubstanceMetrics) -> None:
    """The drift graphic: the shipped tree beside the canonical one.

    Args:
        console: The Rich console to print to.
        substance: The measured lenses carrying the layout nodes.
    """
    layout = substance.layout
    if not layout.have:
        return
    drift = Table(
        title="Layout — this wheel vs canonical",
        show_header=True,
        header_style="bold cyan",
        expand=False,
    )
    drift.add_column("This wheel ships")
    drift.add_column("Canonical MIRI layout")
    rows = max(len(layout.have), len(layout.target))
    for position in range(rows):
        cells = []
        for side in (layout.have, layout.target):
            if position >= len(side):
                cells.append("")
                continue
            node = side[position]
            style = _DRIFT_STYLES.get(node.status, "")
            count = f" [{node.count} {node.unit}]" if node.count else ""
            note = f"\n[dim]{node.note}[/dim]" if node.note else ""
            cells.append(
                f"[{style}]{node.label}{count}[/{style}]{note}"
                if style
                else f"{node.label}{count}{note}"
            )
        drift.add_row(*cells)
    console.print(drift)


def render_work_order(console: Console, substance: SubstanceMetrics) -> None:
    """The owed rows: blockers first, then the cheapest real win.

    Fourteen rows with no ordering is a pile. Each row prices itself in
    its own unit — files to edit, examples to write, documents to
    generate — and this sorts them so the next move is the first line
    rather than a judgement the reader has to make.

    Cheapest-first alone got that wrong in the one case where the order
    matters most. Moving files is expensive and generating a document is
    cheap, so a wheel whose content installs orphaned had its only
    runtime-breaking fix ranked LAST, behind optional metadata — advice
    that has the producer generate more content into a directory nothing
    can read. A row that gates the others now outranks them, and effort
    orders what remains.

    Args:
        console: The Rich console to print to.
        substance: The measured lenses.
    """
    owed = [row for row in substance.documents if row.fix and row.effort]
    if not owed:
        return
    blocked = any(row.blocking for row in owed)
    heading = "blockers first, then cheapest" if blocked else "cheapest first"
    console.print(f"\n[bold]Work order — {heading}[/bold]")
    ordered = sorted(owed, key=lambda item: (not item.blocking, item.effort))
    for position, row in enumerate(ordered, 1):
        prefix = "[bold]unblocks the rest —[/bold] " if row.blocking else ""
        console.print(
            f"  {position}. {prefix}{row.name} — {row.effort} {row.effort_unit}"
        )


def render_substance(console: Console, report: LintReport) -> None:
    """Render the substance inventory: what ships, and what to fix.

    Report data, never a score input — the per-artifact answer to
    "how would a reader know what to improve". Rendered after the
    check table so the score's context arrives with its remedy.

    Args:
        console: The Rich console to print to.
        report: The lint-report-v1 document.
    """
    substance = report.scores.substance
    if substance is None:
        return
    shipped = sum(1 for row in substance.documents if row.present)
    render_work_order(console, substance)
    _render_layout_drift(console, substance)
    bars = Table(
        title=(
            f"Substance Scores — {shipped}/{len(substance.documents)} "
            "artifacts shipped (report data, not score)"
        ),
        show_header=True,
        header_style="bold cyan",
        expand=False,
    )
    bars.add_column("Lens")
    bars.add_column("Value", justify="right")
    bars.add_column("")
    for label, value, fraction in _substance_bars(substance):
        style = SectionTier.for_percent(fraction * _FULL_BAR).color
        filled = round(_SECTION_BAR_WIDTH * fraction)
        bar = "█" * filled + "░" * (_SECTION_BAR_WIDTH - filled)
        bars.add_row(label, value, f"[{style}]{bar}[/{style}]")
    console.print(bars)
    table = Table(
        title="Substance — what the wheel teaches (report data, not score)",
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("Artifact", style="cyan", no_wrap=True)
    table.add_column("Score", justify="right")
    table.add_column("Measured (tool)")
    table.add_column("Target", max_width=26, overflow="fold")
    table.add_column("What to do", overflow="fold", max_width=44)
    for row in substance.documents:
        evidence = f"{row.measured}  [dim]({row.tool})[/dim]"
        if row.details:
            evidence += "".join(f"\n[dim]{line}[/dim]" for line in row.details)
        if row.score is None:
            printed = "n/a"
        else:
            style = SectionTier.for_percent(row.score * _FULL_BAR).color
            printed = f"[{style}]{row.score * 100:.0f}[/{style}]"
        table.add_row(
            row.name,
            printed,
            evidence,
            row.target,
            row.fix or "[green]nothing owed[/green]",
        )
    console.print(table)
    console.print(
        "[dim]How measured: coverage = |api_index ∩ identifiers in the "
        "artifact| / |api_index|; code blocks are fenced ```python; "
        "complexity via radon; docstrings counted on public defs. "
        "External lenses installed: radon ✓ interrogate ✓ — pydoclint, "
        "proselint, textstat, sybil not installed (pip install to add "
        "signature-coherence, prose and doctest lenses). Floors "
        "activate with T2 at 25 wheels / 10 publishers.[/dim]"
    )
