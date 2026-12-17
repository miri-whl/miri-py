"""The coverage-lens vocabulary a report publishes beside its scores.

These four models are what miri-py's score engine (`substance.py`) builds
and its score command (`cli/render.py`) draws: the teaching artifacts a wheel
ships, the layout it has against the layout the standard wants, and the
aggregate over both. They are independent of the score and outcome wire
models, which is why they are the half that moved when `lint_report`
crossed the ~700-line cap.

`lint_report` re-exports all four, so every existing dotted path — and
the shim at `miri_py.features.score.engine.lint_report` — keeps resolving.
"""

from __future__ import annotations

from pydantic import Field

from .report_model import ReportModel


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

    def headline(self) -> str:
        """The one line the header carries beside the score.

        Returns:
            The substance summary; floors deliberately absent until T2
            calibration makes them committee numbers.
        """
        return (
            f"examples {self.example_coverage:.1%} · "
            f"docs {self.docs_coverage:.1%} · "
            f"patterns {self.patterns_naming_real} "
            f"[T2 pending corpus calibration]"
        )
