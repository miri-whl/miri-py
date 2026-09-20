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

from typing import Final

from miri_framework.reporting.lint_report import (
    SubstanceDocument,
    SubstanceMetrics,
)

from .constants import FILE_SDK_MANIFEST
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

FILE_USAGE_PATTERNS: Final[str] = "usage-patterns.json"
FILE_MIGRATION_GUIDE: Final[str] = "migration-guide.json"
FILE_CHANGELOG: Final[str] = "changelog.json"
FILE_API_GRAPH: Final[str] = "api-graph.json"
FILE_LIFECYCLE: Final[str] = "lifecycle.json"
FILE_TEMPLATES: Final[str] = "TEMPLATES.json"
FILE_PROMPT_TEMPLATES: Final[str] = "prompt-templates.md"
FILE_TEST_PATTERNS: Final[str] = "test-patterns.json"
#: Policy keys in policy/substance.yaml — one per situation.
FIX_EXAMPLES_THIN: Final[str] = "examples_thin"
FIX_DOCS_NO_CODE: Final[str] = "docs_no_code"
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
FIX_DOCS_NO_TEACHING_CODE: Final[str] = "docs_no_teaching_code"
FIX_DOCSTRINGS_THIN: Final[str] = "docstrings_thin"
FIX_MANIFEST_ABSENT: Final[str] = "manifest_absent"
FIX_CONTENT_MISPLACED: Final[str] = "content_misplaced"

DOCSTRING_FLOOR: Final[float] = 0.5
DOCS_MENTION_FLOOR: Final[float] = 0.1
#: Below this purpose fraction the manifest row prescribes a fix.
PURPOSES_FLOOR: Final[float] = 0.5
#: Docs score split: mention coverage carries 0.6, per-teaching-file
#: runnable code carries 0.4.
DOCS_MENTION_WEIGHT: Final[float] = 0.6
DOCS_TEACHING_WEIGHT: Final[float] = 0.4
#: Fewer declared patterns than this and the row prescribes a fix.
PATTERNS_FLOOR: Final[int] = 3
#: Silent teaching docs named in the fix before a count speaks alone.
TEACHING_FILES_NAMED: Final[int] = 6
#: Untouched subsystems named in the examples work order.
MODULES_NAMED: Final[int] = 4
#: Above this many examples owed, the target is reported as a long haul
#: rather than a next step — the floors are provisional until T2
#: calibration, and a number nobody can reach reads as noise.
LONG_HAUL_EXAMPLES: Final[int] = 6
#: Provisional targets each row is scored against (T2 calibration
#: replaces them with committee numbers; until then they are printed
#: on every row so the aim is explicit, not implied).
TARGET_EXAMPLE_COVERAGE: Final[float] = 0.30
TARGET_DOCS_COVERAGE: Final[float] = 0.30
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


def _examples_owed(examples: ExamplesLens, surface: SurfaceLens) -> int:
    """How many more examples this package's own density implies.

    Args:
        examples: The measured examples.
        surface: The surface they are joined against.

    Returns:
        Example files still owed, 0 when the target is met and 1 when
        nothing ships yet (something must be written before a median
        exists to divide by).
    """
    owed = round(TARGET_EXAMPLE_COVERAGE * len(surface.names)) - examples.exercised
    if owed <= 0:
        return 0
    density = examples.median_new()
    return -(-owed // density) if density else 1


def _examples_gap(examples: ExamplesLens, surface: SurfaceLens) -> str:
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
    owed = round(TARGET_EXAMPLE_COVERAGE * total) - examples.exercised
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


def _untouched_modules(examples: ExamplesLens, surface: SurfaceLens) -> str:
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


def _examples_row(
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
            f"({round(TARGET_EXAMPLE_COVERAGE * total)} of {total} symbols) "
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
            else _examples_owed(examples, surface)
        ),
        effort_unit="example file(s) to write",
        fix=(
            ""
            if not total or coverage >= TARGET_EXAMPLE_COVERAGE
            else fixes[FIX_EXAMPLES_THIN].format(
                symbols=suggestions,
                gap=_examples_gap(examples, surface),
                modules=_untouched_modules(examples, surface),
                package=package or "the import package",
            )
        ),
        details=list(examples.details),
    )


def _docs_row(
    docs: DocsLens,
    surface: SurfaceLens,
    suggestions: str,
    fixes: dict[str, str],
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
        fix = fixes[FIX_EXAMPLES_THIN].format(symbols=suggestions)
    else:
        fix = ""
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
            f"({round(TARGET_DOCS_COVERAGE * total)} of {total}) AND "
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
        effort=len(set(docs.teaching_without_code)) if fix else 0,
        effort_unit="doc file(s) to edit",
        fix=fix,
        details=list(docs.details),
    )


def _layout_row(
    layout: LayoutLens, package: str, fixes: dict[str, str]
) -> SubstanceDocument:
    """The layout row: distance from canonical, narrative attached."""
    return SubstanceDocument(
        name="layout vs PEP 427 / canonical",
        present=True,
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
            f"{layout.misplaced_total} file(s), "
            f"{layout.misplaced_bytes // 1024}KB in the PEP 427 .data scheme"
            if layout.misplaced
            else (
                f"{layout.canonical_count} teaching file(s) "
                f"({layout.discoverable_examples} example(s), "
                f"{layout.canonical_docs} doc(s)) — all importlib-reachable "
                "in the package; code and metadata are not counted here"
            )
        ),
        fix=fixes[FIX_CONTENT_MISPLACED] if layout.misplaced else "",
        details=list(layout.details),
    )


def _lifecycle_row(context: WheelContext, fixes: dict[str, str]) -> SubstanceDocument:
    """The lifecycle row: presence plus its support.status claim."""
    document, _ = context.agent_metadata_json(FILE_LIFECYCLE)
    support = (
        str((document or {}).get("support", {}).get("status", ""))
        if isinstance(document, dict)
        else ""
    )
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
    from ...core.conformance_receipt import RECEIPT_FILENAME, verify_receipt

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


def measure_substance(
    context: WheelContext, executed: bool = False
) -> SubstanceMetrics:
    """Measure the coverage lenses over one wheel.

    Args:
        context: The wheel under analysis.
        executed: Whether this run had execution enabled. The examples
            row reports complexity and error handling, which reads as
            though the files ran; by default nothing ran them, and a
            report must not imply evidence it does not have.

    Returns:
        The metrics; a wheel with no surface at all measures zero
        everywhere, which the report shows rather than hides.
    """
    audit = docstring_coverage(context)
    surface = surface_lens(context, audit, FILE_SDK_MANIFEST)
    examples = examples_lens(context, surface)
    docs = docs_lens(context, surface)
    patterns = patterns_lens(context, surface, FILE_USAGE_PATTERNS)
    package = context.package_import_name
    fixes = fix_texts()
    layout = layout_lens(context, package, len(examples.discoverable), fixes)
    suggestions = suggest_symbols(surface, examples.used)

    rows = [
        _manifest_row(surface, fixes),
        _docstrings_row(audit, fixes),
        _lifecycle_row(context, fixes),
        _readme_row(context, fixes),
        _examples_row(examples, surface, suggestions, fixes, package, executed),
        _docs_row(docs, surface, suggestions, fixes),
        _patterns_row(patterns, fixes),
        _shipped_row(
            context, FILE_MIGRATION_GUIDE, FIX_MIGRATION_ABSENT, fixes, "MIGRATION"
        ),
        _shipped_row(context, FILE_CHANGELOG, FIX_CHANGELOG_ABSENT, fixes, "CHANGELOG"),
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
    total = len(surface.names)
    return SubstanceMetrics(
        documents=rows,
        docs_code_blocks=docs.code_blocks,
        api_symbols=total,
        example_files=len(context.example_files),
        symbols_exercised=examples.exercised,
        example_coverage=round(examples.exercised / total, 4) if total else 0.0,
        doc_files=docs.files,
        docs_bytes=docs.total_bytes,
        symbols_mentioned=docs.mentioned,
        docs_coverage=round(docs.mentioned / total, 4) if total else 0.0,
        patterns_total=patterns.total,
        patterns_naming_real=patterns.naming_real,
        docstrings_documented=audit.documented,
        docstrings_total=audit.total,
        purposes_fraction=surface.purpose_fraction,
        layout_misplaced_files=layout.misplaced_total,
        layout_misplaced_bytes=layout.misplaced_bytes,
        layout=wheel_layout(
            context,
            package,
            layout,
            len(examples.discoverable),
            len(examples.orphaned),
            metadata_present,
            metadata_missing,
            fixes,
        ),
    )
