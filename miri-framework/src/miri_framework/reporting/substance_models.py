"""The coverage-lens vocabulary a report publishes beside its scores.

These models are what miri-py's score engine (`substance.py`) builds
and its score command (`cli/render.py`) draws: the teaching artifacts a wheel
ships, the layout it has against the layout the standard wants, and the
aggregate over both, and one row's movement between two reports. They are
independent of the score and outcome wire
models, which is why they are the half that moved when `lint_report`
crossed the ~700-line cap.

The questions the terminal, the HTML and the PDF all ask (what is owed, in
which order, how far a lens got) are methods here, so the three give one
answer.

`lint_report` re-exports the models, so every existing dotted path — and
the shim at `miri_py.features.score.engine.lint_report` — keeps resolving.
"""

from __future__ import annotations

import math
from typing import Final

from pydantic import Field

from .report_model import ReportModel

#: The shares each coverage lens is scored against, read by the rows, the
#: bars and the terminal alike. Provisional: T2 calibration replaces them
#: with committee numbers, and until then every row prints its target.
TARGET_EXAMPLE_COVERAGE: Final[float] = 0.30
TARGET_DOCS_COVERAGE: Final[float] = 0.30
TARGET_DOCSTRING_COVERAGE: Final[float] = 0.90
#: Usage patterns are counted, not shared: three naming real symbols.
TARGET_PATTERNS: Final[int] = 3

#: What `RowDelta` holds for a row that carried no score.
UNSCORED: Final[float] = -1.0
#: How a missing score and a missing count are printed.
NO_SCORE: Final[str] = "n/a"
NO_COUNT: Final[str] = "-"
#: How the work order says what it is sorted by.
ORDER_BLOCKED: Final[str] = "blockers first, then cheapest"
ORDER_CHEAPEST: Final[str] = "cheapest first"


def symbols_to_reach(target: float, total: int) -> int:
    """How many symbols it takes to reach a coverage target.

    Rounded up. The nearest whole number can fall short: 4 of 14 is the
    nearest to 30%, and it is 28.6%.

    Args:
        target: The share to reach, 0..1.
        total: How many symbols the surface has.

    Returns:
        The smallest count whose share is at least the target.
    """
    return math.ceil(target * total)


def _percent(score: float) -> str:
    """A 0..1 score as a reader sees it.

    Args:
        score: The score.

    Returns:
        The whole percentage, without a sign.
    """
    return f"{score * 100:.0f}"


class SubstanceDocument(ReportModel):
    """One teaching artifact: what ships, what it measures, what to do.

    Attributes:
        name: The artifact, as a reader knows it.
        present: Whether the wheel carries it at all.
        measured: The honest numbers, one line.
        fix: The concrete next action — empty when nothing is owed.
        effort: How many things a reader must touch to clear this row,
            0 when nothing is owed. Fourteen rows with no ordering is a
            pile, not a work order; this is what sorts them so the
            cheapest real win is visible without arithmetic.
        effort_unit: What is being counted — files to edit, examples to
            write, documents to generate. Two rows are only comparable
            when the reader can see the unit.
        blocking: Whether the other rows' fixes cannot take effect until
            this one is done. The work order sorts cheapest-first, which
            is the right default and the wrong answer for a prerequisite:
            a review panel found the only runtime-breaking move ranked
            LAST, behind optional metadata, because moving files costs
            more than generating a document. Generating more content into
            a directory that installs orphaned buys nothing.
    """

    name: str = ""
    present: bool = False
    #: 0..1 against the row's stated target; None for optional rows
    #: that are absent (nothing owed, nothing scored).
    score: float | None = None
    #: The measurable level to reach, numbers included - the row is
    #: fixed when score hits 1.0 against exactly this.
    target: str = ""
    #: The deterministic lens that produced the numbers.
    tool: str = ""
    measured: str = ""
    fix: str = ""
    effort: int = 0
    effort_unit: str = ""
    blocking: bool = False
    #: Per-file breakdown lines - the evidence behind `measured`,
    #: each carrying its CONTRIBUTION to the row aggregate.
    details: list[str] = Field(default_factory=list)

    def owes_a_fix(self) -> bool:
        """Whether a reader is told to do something about this row.

        Returns:
            True when the row names a fix.
        """
        return bool(self.fix)

    def is_work(self) -> bool:
        """Whether the row belongs in the work order.

        Returns:
            True when it names a fix and says how much work it is.
        """
        return self.owes_a_fix() and self.effort != 0

    def printed_score(self) -> str:
        """The score as a reader sees it.

        Returns:
            The whole percentage, or "n/a" for a row with no score.
        """
        return NO_SCORE if self.score is None else _percent(self.score)


class RowDelta(ReportModel):
    """One substance row's movement between two runs.

    Attributes:
        name: The row.
        before: Its score then, -1 when the row carried none.
        after: Its score now, -1 when it carries none.
    """

    name: str = ""
    before: float = UNSCORED
    after: float = UNSCORED

    @classmethod
    def between(cls, before: SubstanceDocument, after: SubstanceDocument) -> RowDelta:
        """The movement from one run's row to another's.

        Args:
            before: The row in the earlier run.
            after: The same row now.

        Returns:
            The movement.
        """
        return cls(
            name=after.name,
            before=UNSCORED if before.score is None else before.score,
            after=UNSCORED if after.score is None else after.score,
        )

    def gain(self) -> float:
        """How far the score rose.

        Returns:
            The rise; negative when the score fell.
        """
        return self.after - self.before

    def rose(self) -> bool:
        """Whether the row does better now.

        Returns:
            True when the score rose.
        """
        return self.after > self.before

    def printed_before(self) -> str:
        """The earlier score as a reader sees it.

        Returns:
            The whole percentage, or "n/a" when the row carried none.
        """
        return NO_SCORE if self.before < 0 else _percent(self.before)

    def printed_after(self) -> str:
        """The score now, as a reader sees it.

        Returns:
            The whole percentage, or "n/a" when the row carries none.
        """
        return NO_SCORE if self.after < 0 else _percent(self.after)


class LayoutNode(ReportModel):
    """One entry in a layout tree, HAVE or TARGET side.

    Attributes:
        label: The path as displayed, indentation included.
        count: How many of `unit` the slot holds (0 = not counted).
        unit: What `count` counts. The HAVE side counts files on disk;
            a TARGET slot may count core documents instead, and
            rendering both as "file(s)" put "3 file(s)" opposite a real
            5 with no way to reconcile them.
        status: attached/orphaned/detached on the HAVE side;
            present/partial/incoming/missing on the TARGET side.
        note: Install destination, what is still owed, or the move that
            fills the slot.
    """

    label: str = ""
    count: int = 0
    unit: str = "file(s)"
    status: str = ""
    note: str = ""


class WheelLayout(ReportModel):
    """The layout drift graphic: what ships vs the canonical tree.

    Attributes:
        have: The wheel's actual top-level layout.
        target: The canonical MIRI layout with per-slot status.
    """

    have: list[LayoutNode] = Field(default_factory=list)
    target: list[LayoutNode] = Field(default_factory=list)


class SubstanceMetrics(ReportModel):
    """Coverage lenses: how much of the declared surface is taught.

    Report-level data, never a score input (the population/density
    precedent). The score answers absent/false/stale; these answer how
    much — riding the header so the score is never read alone. When T2
    activates (scoring-v1) these are the countables its floors price.

    Attributes:
        api_symbols: Top-level declared surface size.
        example_files: Shipped example modules.
        symbols_exercised: Surface symbols some example actually uses.
        example_coverage: Fraction of the surface examples exercise.
        doc_files: Shipped markdown documents.
        docs_bytes: Shipped markdown volume.
        symbols_mentioned: Surface symbols the docs name.
        docs_coverage: Fraction of the surface the docs mention.
        patterns_total: Usage patterns shipped.
        patterns_naming_real: Patterns whose text names a real symbol.
        docstrings_documented: Public definitions with docstrings.
        docstrings_total: All public definitions.
        purposes_fraction: api_index entries carrying purpose text.
        layout_misplaced_files: Teaching files outside importlib-reachable
            locations (a .data tree, a stray root).
        layout_misplaced_bytes: Their combined size.
        layout: The drift graphic data — actual vs canonical tree.
    """

    api_symbols: int = 0
    example_files: int = 0
    symbols_exercised: int = 0
    example_coverage: float = 0.0
    doc_files: int = 0
    docs_bytes: int = 0
    symbols_mentioned: int = 0
    docs_coverage: float = 0.0
    patterns_total: int = 0
    patterns_naming_real: int = 0
    docs_code_blocks: int = 0
    docstrings_documented: int = 0
    docstrings_total: int = 0
    purposes_fraction: float = 0.0
    layout_misplaced_files: int = 0
    #: Package data the scheme detached — counted apart from the
    #: teaching files above, because it is a different defect. A report
    #: that folds them into one number says 2 in one place and 3 in
    #: another and looks like it cannot count; a report that names both
    #: sets says what it measured.
    layout_orphaned_payload: int = 0
    layout_misplaced_bytes: int = 0
    layout: WheelLayout = Field(default_factory=WheelLayout)
    #: The per-artifact breakdown the substance section renders.
    documents: list[SubstanceDocument] = Field(default_factory=list)

    def shipped(self) -> int:
        """How many of the artifacts the wheel carries.

        Returns:
            The count.
        """
        return sum(1 for row in self.documents if row.present)

    def work_order(self) -> list[SubstanceDocument]:
        """The rows to work on: blockers first, then the cheapest.

        Sorting on effort alone put the one runtime-breaking move last,
        because moving files costs more than generating a document, and a
        document generated into a detached directory is as unreachable as
        the old one.

        Returns:
            The rows that name a fix and its effort, in that order.
        """
        owed = [row for row in self.documents if row.is_work()]
        return sorted(owed, key=lambda row: (not row.blocking, row.effort))

    def work_order_rule(self) -> str:
        """What the work order is sorted by, for its heading.

        Returns:
            One phrase. It mentions blockers only when a row is one.
        """
        blocked = any(row.blocking for row in self.work_order())
        return ORDER_BLOCKED if blocked else ORDER_CHEAPEST

    def docstring_coverage(self) -> float:
        """The share of public definitions that have a docstring.

        Returns:
            0..1; 0 when the wheel has no public definition.
        """
        if not self.docstrings_total:
            return 0.0
        return self.docstrings_documented / self.docstrings_total

    def printed_docstrings(self) -> str:
        """The docstring count as a reader sees it.

        Returns:
            "documented/total", or "-" when there is nothing to document.
        """
        if not self.docstrings_total:
            return NO_COUNT
        return f"{self.docstrings_documented}/{self.docstrings_total}"

    def patterns_progress(self) -> float:
        """How far the usage patterns got toward their target.

        Returns:
            0..1, capped at the target.
        """
        return min(self.patterns_naming_real / TARGET_PATTERNS, 1.0)

    def layout_drifted(self) -> bool:
        """Whether any file installs where no importing reader finds it.

        Returns:
            True for a misplaced teaching file or detached package data.
        """
        return bool(self.layout_misplaced_files or self.layout_orphaned_payload)
