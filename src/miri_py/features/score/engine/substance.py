"""Substance metrics: how much of the declared surface the wheel teaches.

Report-level data, never a score input — the committee's precedent for
`population`/`violation_density` extended to the coverage lenses. The
score answers "is anything absent, false or stale"; these numbers
answer "how much does it teach", and they ride the report so the score
can never be read alone. When T2 activates (25 wheels / 10 publishers,
scoring-v1) these are the countables its floors price.

The scanners live in `substance_lenses` (one walk, one frozen result
each) and `substance_layout` (placement); this module only formats
their results into report rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from miri_framework.reporting.lint_report import (
    SubstanceDocument,
    SubstanceMetrics,
    WheelLayout,
)

from .constants import (
    FILE_API_GRAPH,
    FILE_CHANGELOG,
    FILE_LIFECYCLE,
    FILE_MIGRATION_GUIDE,
    FILE_SDK_MANIFEST,
    FILE_USAGE_PATTERNS,
    DocumentCondition,
)
from .context import WheelContext
from .substance_layout import LayoutLens, fix_texts, layout_lens, wheel_layout
from .substance_lenses import (
    DocsLens,
    DocstringAudit,
    ExamplesLens,
    PatternsLens,
    SurfaceLens,
    docs_lens,
    docstring_coverage,
    examples_lens,
    patterns_lens,
    suggest_symbols,
    surface_lens,
)
from .substance_rows import docs_row, examples_row

FILE_TEMPLATES: Final[str] = "TEMPLATES.json"
FILE_PROMPT_TEMPLATES: Final[str] = "prompt-templates.md"
FILE_TEST_PATTERNS: Final[str] = "test-patterns.json"
FIX_PATTERNS_THIN: Final[str] = "patterns_thin"
FIX_MIGRATION_ABSENT: Final[str] = "migration_absent"
FIX_CHANGELOG_ABSENT: Final[str] = "changelog_absent"
FIX_API_GRAPH_ABSENT: Final[str] = "api_graph_absent"
FIX_MANIFEST_PURPOSES_THIN: Final[str] = "manifest_purposes_thin"
FIX_LIFECYCLE_ABSENT: Final[str] = "lifecycle_absent"
FIX_README_ABSENT: Final[str] = "readme_absent"
FIX_TEMPLATES_ABSENT: Final[str] = "templates_absent"
FIX_PROMPT_TEMPLATES_ABSENT: Final[str] = "prompt_templates_absent"
FIX_TEST_PATTERNS_ABSENT: Final[str] = "test_patterns_absent"
FIX_DOCSTRINGS_THIN: Final[str] = "docstrings_thin"
FIX_MANIFEST_ABSENT: Final[str] = "manifest_absent"
FIX_CONTENT_MISPLACED: Final[str] = "content_misplaced"

DOCSTRING_FLOOR: Final[float] = 0.5
#: Below this purpose fraction the manifest row prescribes a fix.
PURPOSES_FLOOR: Final[float] = 0.5
#: Fewer declared patterns than this and the row prescribes a fix.
PATTERNS_FLOOR: Final[int] = 3
TARGET_PATTERNS: Final[int] = 3
TARGET_DOCSTRINGS: Final[float] = 0.90
TARGET_PURPOSES: Final[float] = 1.0


def _manifest_row(surface: SurfaceLens, fixes: dict[str, str]) -> SubstanceDocument:
    """The sdk-manifest row: purpose text density over api_index."""
    fix = ""
    if not surface.declared:
        fix = fixes[FIX_MANIFEST_ABSENT]
    elif surface.purpose_fraction < PURPOSES_FLOOR:
        fix = fixes[FIX_MANIFEST_PURPOSES_THIN]
    return SubstanceDocument(
        name=FILE_SDK_MANIFEST,
        present=surface.declared,
        score=round(min(surface.purpose_fraction / TARGET_PURPOSES, 1.0), 2)
        if surface.declared
        else 0.0,
        target=f"purpose text on {TARGET_PURPOSES:.0%} of api_index entries",
        tool="JSON field count over api_index",
        measured=(
            f"{surface.index_entries} api_index entries · "
            f"{surface.with_purpose} with a purpose ({surface.purpose_fraction:.1%})"
            if surface.declared
            else "absent"
        ),
        fix=fix,
    )


def _docstrings_row(audit: DocstringAudit, fixes: dict[str, str]) -> SubstanceDocument:
    """The source-docstrings row, with per-module evidence."""
    covered = audit.documented / audit.total if audit.total else 0.0
    return SubstanceDocument(
        name="source docstrings",
        present=audit.total > 0,
        score=round(min(covered / TARGET_DOCSTRINGS, 1.0), 2) if audit.total else 0.0,
        target=f"docstrings on ≥{TARGET_DOCSTRINGS:.0%} of public definitions",
        tool="AST walk, interrogate-class",
        measured=(
            f"{audit.documented}/{audit.total} public definitions documented "
            f"({covered:.1%})"
            if audit.total
            else "no public definitions found"
        ),
        fix=fixes[FIX_DOCSTRINGS_THIN]
        if audit.total and covered < TARGET_DOCSTRINGS
        else "",
        details=list(audit.thinnest),
    )


def _layout_row(
    layout: LayoutLens, package: str, fixes: dict[str, str]
) -> SubstanceDocument:
    """The layout row: distance from canonical, narrative attached."""
    return SubstanceDocument(
        name="layout vs PEP 427 / canonical",
        present=True,
        # Placement gates the rest. Until the files install inside the
        # package, MIRI-PY-014 and 015 cannot pass however much content
        # is added, so this outranks every cheaper row in the work order.
        blocking=bool(layout.misplaced or layout.orphaned_payload),
        score=layout.score,
        target=(
            "1.0 = every teaching file importlib-reachable in the "
            f"package: {package}/examples/*.py, {package}/docs/, "
            "agent-metadata/ (PEP 427 .data ships legally but "
            "installs where nothing reads)"
        ),
        tool="path scan + mapping heuristics",
        measured=(
            f"{layout.canonical_count} file(s) canonical · "
            f"{layout.misplaced_total} teaching file(s), "
            f"{layout.misplaced_bytes // 1024}KB in the PEP 427 .data scheme"
            + (
                f" · {sum(layout.orphaned_payload.values())} package data "
                "file(s) orphaned there too"
                if layout.orphaned_payload
                else ""
            )
            if layout.misplaced
            else (
                f"{layout.canonical_count} teaching file(s) "
                f"({layout.discoverable_examples} example(s), "
                f"{layout.canonical_docs} doc(s)) — all importlib-reachable "
                "in the package; code and metadata are not counted here"
            )
        ),
        # The row set `fix` and never `effort`, and the work order
        # requires both - so layout drift could not reach the one
        # section a producer reads for what to do next, however badly
        # the tree had drifted. Reported by the standards team, who
        # shipped AGENT_EXAMPLES.json to the package root, were told so
        # in a card that fires nothing, and read past it. A move is the
        # cheapest fix there is, so priced honestly it sorts to the top.
        fix=(
            fixes[FIX_CONTENT_MISPLACED]
            if (layout.misplaced or layout.index_misplaced or layout.orphaned_payload)
            else ""
        ),
        # Every file the producer has to move, including the package
        # data the teaching lens does not measure. This counted two for
        # a wheel with three orphaned files, and the uncounted one was
        # the lookup table whose absence raises FileNotFoundError — so
        # the work order under-priced the only fix that mattered.
        effort=(
            layout.misplaced_total
            + sum(layout.orphaned_payload.values())
            + (1 if layout.index_misplaced else 0)
        ),
        effort_unit="file(s) to move",
        details=list(layout.details),
    )


def _lifecycle_row(context: WheelContext, fixes: dict[str, str]) -> SubstanceDocument:
    """The lifecycle row: presence plus its support.status claim."""
    document, _ = context.agent_metadata_json(FILE_LIFECYCLE)
    lifecycle = context.shipped.lifecycle
    support = lifecycle.support.status if lifecycle is not None else ""
    return SubstanceDocument(
        name=FILE_LIFECYCLE,
        present=document is not None,
        score=1.0 if document is not None else 0.0,
        target="document present with support.status",
        tool="presence + JSON parse",
        measured=(
            f"present · support.status={support or '?'}"
            if document is not None
            else "absent"
        ),
        fix="" if document is not None else fixes[FIX_LIFECYCLE_ABSENT],
    )


def _receipt_row(context: WheelContext) -> SubstanceDocument:
    """Whether this wheel carries a conformance receipt that binds.

    Report data, never a score input: a self-issued receipt cannot
    raise anybody's grade. What it tells a reader is whether the
    publisher ran the linter over exactly these bytes, and whether the
    claim still describes this build.

    Args:
        context: The wheel under analysis.

    Returns:
        The row.
    """
    from .receipt import RECEIPT_FILENAME, verify_receipt

    record = context.dist_info and context.read_text(f"{context.dist_info}/RECORD")
    verdict = verify_receipt(record or "", context.dist_info_text(RECEIPT_FILENAME))
    return SubstanceDocument(
        name=RECEIPT_FILENAME,
        present=verdict.present,
        score=1.0 if verdict.binds else (0.0 if verdict.present else None),
        target="present and binding to this build's contents",
        tool="sha256 over RECORD, minus the receipt and RECORD themselves",
        measured=verdict.describe(),
        effort=0 if verdict.binds else 1,
        effort_unit="rebuild with miri build --attest",
        fix=(
            ""
            if verdict.binds
            else "build with miri build --attest so consumers can tell this "
            "wheel was linted, against which checklist commit, and under "
            "what capabilities - without paying for a full lint pass "
            "themselves. The receipt is self-issued and binds to the "
            "wheel's contents, so a stale or copied claim is detectable."
        ),
    )


def _readme_row(context: WheelContext, fixes: dict[str, str]) -> SubstanceDocument:
    """The agent-metadata README row."""
    present = any(
        member.endswith("agent-metadata/README.md") for member in context.names
    )
    return SubstanceDocument(
        name="agent-metadata/README.md",
        present=present,
        score=1.0 if present else 0.0,
        target="generated by miri build",
        tool="presence",
        measured="present" if present else "absent",
        fix="" if present else fixes[FIX_README_ABSENT],
    )


def _patterns_row(patterns: PatternsLens, fixes: dict[str, str]) -> SubstanceDocument:
    """The usage-patterns row: declared count and how many are real."""
    return SubstanceDocument(
        name=FILE_USAGE_PATTERNS,
        effort=0 if patterns.total >= PATTERNS_FLOOR else 1,
        effort_unit="document to regenerate",
        present=patterns.total > 0,
        measured=(
            f"{patterns.total} pattern(s), {patterns.naming_real} naming real symbols"
        ),
        fix=fixes[FIX_PATTERNS_THIN] if patterns.total < PATTERNS_FLOOR else "",
    )


def _shipped_row(
    context: WheelContext,
    basename: str,
    fix_key: str,
    fixes: dict[str, str],
    raw_hint: str = "",
    condition: DocumentCondition | None = None,
) -> SubstanceDocument:
    """A required document's presence row.

    Args:
        context: The wheel under analysis.
        basename: The agent-metadata document to look for.
        fix_key: Policy key for the absence prescription.
        fixes: The policy texts.
        raw_hint: Filename prefix of a markdown source that would
            convert into this document — an absent row that says only
            "absent" while the layout row lists that very file reads as
            a contradiction.
        condition: What the governing check decided about whether this
            document is owed at all. A conditional document the check
            calls not applicable must not appear in the work order.
    """
    document, _ = context.agent_metadata_json(basename)
    present = document is not None
    raw_shipped = raw_hint and any(
        member.rsplit("/", 1)[-1].upper().startswith(raw_hint)
        for member in context.names
    )
    measured = "present" if present else "absent"
    if not present and raw_shipped:
        measured = (
            f"absent — a {raw_hint.title()}* markdown ships elsewhere in "
            "the wheel; convert it (see the layout row MOVES)"
        )
    if not present and condition == DocumentCondition.NOT_APPLICABLE:
        return SubstanceDocument(
            name=basename,
            present=False,
            measured=(
                "absent, and not owed — the check that governs this "
                "document reports its condition does not apply to this "
                "release"
            ),
        )
    if not present and condition == DocumentCondition.UNDETERMINED:
        return SubstanceDocument(
            name=basename,
            present=False,
            measured=(
                "absent; whether it is owed could not be determined this "
                "run — re-run with --previous-release to settle it"
            ),
        )
    return SubstanceDocument(
        name=basename,
        present=present,
        measured=measured,
        effort=0 if present else 1,
        effort_unit="document to generate",
        fix="" if present else fixes[fix_key],
    )


def _optional_row(
    context: WheelContext, name: str, basename: str, fix_key: str, fixes: dict[str, str]
) -> SubstanceDocument:
    """An optional document's row: scored only when shipped."""
    document, _ = context.agent_metadata_json(basename)
    present = document is not None
    return SubstanceDocument(
        name=name,
        present=present,
        score=1.0 if present else None,
        target="optional - scored only when shipped",
        tool="presence",
        measured="present" if present else "absent",
        fix="" if present else fixes[fix_key],
    )


@dataclass(frozen=True)
class _Lenses:
    """What every lens measured over one wheel.

    Attributes:
        audit: How much of the source its docstrings cover.
        surface: The public names the wheel declares.
        examples: What the shipped examples use.
        docs: What the shipped documents teach.
        patterns: What the usage patterns name.
        layout: Where the teaching content lies.
    """

    audit: DocstringAudit
    surface: SurfaceLens
    examples: ExamplesLens
    docs: DocsLens
    patterns: PatternsLens
    layout: LayoutLens

    def _share(self, count: int) -> float:
        """A count of names as a fraction of the declared surface.

        Args:
            count: How many of the names.

        Returns:
            The fraction; zero for a wheel that declares no surface.
        """
        total = len(self.surface.names)
        return round(count / total, 4) if total else 0.0

    def metrics(
        self, rows: list[SubstanceDocument], example_files: int, drawn: WheelLayout
    ) -> SubstanceMetrics:
        """The measurements as the report publishes them.

        Args:
            rows: One row per document.
            example_files: How many example files the wheel ships.
            drawn: The wheel's tree beside the canonical one.

        Returns:
            The metrics.
        """
        return SubstanceMetrics(
            documents=rows,
            docs_code_blocks=self.docs.code_blocks,
            api_symbols=len(self.surface.names),
            example_files=example_files,
            symbols_exercised=self.examples.exercised,
            example_coverage=self._share(self.examples.exercised),
            doc_files=self.docs.files,
            docs_bytes=self.docs.total_bytes,
            symbols_mentioned=self.docs.mentioned,
            docs_coverage=self._share(self.docs.mentioned),
            patterns_total=self.patterns.total,
            patterns_naming_real=self.patterns.naming_real,
            docstrings_documented=self.audit.documented,
            docstrings_total=self.audit.total,
            purposes_fraction=self.surface.purpose_fraction,
            layout_misplaced_files=self.layout.misplaced_total,
            layout_orphaned_payload=sum(self.layout.orphaned_payload.values()),
            layout_misplaced_bytes=self.layout.misplaced_bytes,
            layout=drawn,
        )


def measure_substance(
    context: WheelContext,
    executed: bool = False,
    conditions: dict[str, DocumentCondition] | None = None,
) -> SubstanceMetrics:
    """Measure the coverage lenses over one wheel.

    Args:
        context: The wheel under analysis.
        executed: Whether this run had execution enabled. The examples
            row reports complexity and error handling, which reads as
            though the files ran; by default nothing ran them, and a
            report must not imply evidence it does not have.
        conditions: Artifact name to the verdict its governing check
            reached on the condition — "not_applicable" when the
            standard says the document is not owed at all,
            "undetermined" when this run could not tell. Absent means
            the document is plainly owed. Without this the work order
            demanded documents the check table called not applicable.

    Returns:
        The metrics; a wheel with no surface at all measures zero
        everywhere, which the report shows rather than hides.
    """
    audit = docstring_coverage(context)
    surface = surface_lens(context, audit)
    examples = examples_lens(context, surface)
    docs = docs_lens(context, surface)
    patterns = patterns_lens(context, surface)
    package = context.package_import_name
    fixes = fix_texts()
    layout = layout_lens(context, package, len(examples.discoverable), fixes)
    suggestions = suggest_symbols(surface, examples.used)

    unmet = conditions or {}
    rows = [
        _manifest_row(surface, fixes),
        _docstrings_row(audit, fixes),
        _lifecycle_row(context, fixes),
        _readme_row(context, fixes),
        examples_row(examples, surface, suggestions, fixes, package, executed),
        docs_row(docs, surface, suggestions, fixes, orphaned=len(layout.markdown)),
        _patterns_row(patterns, fixes),
        _shipped_row(
            context,
            FILE_MIGRATION_GUIDE,
            FIX_MIGRATION_ABSENT,
            fixes,
            "MIGRATION",
            unmet.get(FILE_MIGRATION_GUIDE),
        ),
        _shipped_row(
            context,
            FILE_CHANGELOG,
            FIX_CHANGELOG_ABSENT,
            fixes,
            "CHANGELOG",
            unmet.get(FILE_CHANGELOG),
        ),
        _layout_row(layout, package, fixes),
        _optional_row(
            context,
            "templates/ + TEMPLATES.json",
            FILE_TEMPLATES,
            FIX_TEMPLATES_ABSENT,
            fixes,
        ),
        _optional_row(
            context,
            FILE_PROMPT_TEMPLATES,
            FILE_PROMPT_TEMPLATES,
            FIX_PROMPT_TEMPLATES_ABSENT,
            fixes,
        ),
        _optional_row(
            context,
            FILE_TEST_PATTERNS,
            FILE_TEST_PATTERNS,
            FIX_TEST_PATTERNS_ABSENT,
            fixes,
        ),
        _shipped_row(context, FILE_API_GRAPH, FIX_API_GRAPH_ABSENT, fixes),
        _receipt_row(context),
    ]
    core_documents = (
        FILE_SDK_MANIFEST,
        FILE_USAGE_PATTERNS,
        FILE_CHANGELOG,
        FILE_MIGRATION_GUIDE,
        FILE_LIFECYCLE,
    )
    metadata_present = tuple(
        basename
        for basename in core_documents
        if context.agent_metadata_json(basename)[0] is not None
    )
    metadata_missing = tuple(
        basename for basename in core_documents if basename not in metadata_present
    )
    lenses = _Lenses(audit, surface, examples, docs, patterns, layout)
    return lenses.metrics(
        rows,
        len(context.example_files),
        wheel_layout(
            context,
            package,
            layout,
            len(examples.discoverable),
            len(examples.orphaned),
            metadata_present,
            metadata_missing,
            fixes,
            conditions,
        ),
    )
