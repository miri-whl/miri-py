"""The substance scanners: one lens, one frozen result, no side effects.

Each lens walks the wheel once and returns everything its report row
needs — counts, joins, and capped per-file evidence lines. The row
construction in `substance.py` only formats; it never re-scans. Every
number is a pure function of the wheel bytes.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from miri_framework.documents import ShippedQuickReference
from miri_framework.documents.manifest import ApiEntry

from .context import WheelContext
from .doc_blocks import unbound_local_names
from .substance_layout import FENCED_PYTHON

IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SUGGESTED_SYMBOLS: Final[int] = 5
# Per-row evidence caps: the top contributors carry the story; a
# 155-file wheel must not print 155 sub-lines.
EXAMPLE_DETAIL_CAP: Final[int] = 10
DOC_DETAIL_CAP: Final[int] = 12
DOCSTRING_EVIDENCE_CAP: Final[int] = 5
#: The subsystem of a symbol whose entry names no folder.
_ROOT_MODULE: Final[str] = "(root)"
#: The package-root document a reader is expected to find.
FILE_README: Final[str] = "README.md"
#: `<package>/README.md` is two segments; anything deeper is internal.
_ROOT_README_DEPTH: Final[int] = 2


@dataclass(frozen=True)
class DocstringAudit:
    """What the wheel's own modules document, with evidence.

    Attributes:
        documented: Public definitions opening with a docstring.
        total: All public definitions.
        public_names: The public definition names — the AST-derived
            surface joined against when no sdk-manifest declares one.
        thinnest: Evidence lines for the least-documented modules, so
            the percentage is auditable rather than asserted.
    """

    documented: int
    total: int
    public_names: frozenset[str]
    thinnest: tuple[str, ...]


def _distinct_labels(members: list[str], segments: int = 3) -> list[str]:
    """Short display labels, lengthened only where they would collide.

    Args:
        members: Member paths to label.
        segments: Trailing path segments to start from.

    Returns:
        One label per member, in order. Two files that share their last
        three segments (google ships several transports/base.py) get
        longer labels instead of two identical evidence lines with
        different numbers.
    """
    labels = ["/".join(member.split("/")[-segments:]) for member in members]
    depth = segments
    while len(set(labels)) < len(labels) and depth < max(
        member.count("/") + 1 for member in members
    ):
        depth += 1
        seen: dict[str, int] = {}
        for label in labels:
            seen[label] = seen.get(label, 0) + 1
        labels = [
            "/".join(member.split("/")[-depth:]) if seen[label] > 1 else label
            for member, label in zip(members, labels, strict=False)
        ]
    return labels


def docstring_coverage(context: WheelContext) -> DocstringAudit:
    """Public defs with docstrings across the wheel's own modules.

    The interrogate-class lens, computed in-house so it is a pure
    function of wheel bytes: module, class and function definitions
    not underscore-prefixed, counted documented when their body opens
    with a string.

    Args:
        context: The wheel under analysis.

    Returns:
        The audit, evidence naming the thinnest modules.
    """
    documented = 0
    total = 0
    names: set[str] = set()
    per_file: list[tuple[float, int, int, str]] = []
    for member in context.names:
        if not member.endswith(".py") or "/examples/" in member:
            continue
        try:
            tree = ast.parse(context.read_text(member) or "")
        except SyntaxError:
            continue
        file_documented = 0
        file_total = 0
        for node in ast.walk(tree):
            if isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ) and not node.name.startswith("_"):
                file_total += 1
                file_documented += ast.get_docstring(node) is not None
                names.add(node.name)
        if file_total:
            per_file.append(
                (file_documented / file_total, file_documented, file_total, member)
            )
        documented += file_documented
        total += file_total
    worst = sorted(per_file)[:DOCSTRING_EVIDENCE_CAP]
    labels = _distinct_labels([member for _, _, _, member in worst])
    thinnest = tuple(
        f"{label}: {file_documented}/{file_total} documented"
        for (_, file_documented, file_total, _), label in zip(
            worst, labels, strict=False
        )
        if file_documented < file_total
    )
    return DocstringAudit(
        documented=documented,
        total=total,
        public_names=frozenset(names),
        thinnest=thinnest,
    )


@dataclass(frozen=True)
class SurfaceLens:
    """The symbol surface every other lens joins against.

    Attributes:
        names: The surface symbols.
        label: Provenance for report prose — "declared" when the
            sdk-manifest ships an api_index, "public (AST-derived)"
            when the package's own definitions stand in for one.
        declared: Whether an api_index declared the surface.
        index_entries: api_index entry count (0 when absent).
        with_purpose: Entries carrying non-blank purpose text.
        purpose_fraction: with_purpose over index_entries.
        headline_symbols: quick_reference's primary classes and key
            methods — the first symbols a thin wheel should teach.
        by_module: Declared symbols grouped by the subsystem that
            defines them, from each api_index entry's own `file`. A
            flat "cover 28 more symbols" is not a task; "the reporting
            subsystem has 35 declared symbols and no example touches
            one" names the file to write.
    """

    names: frozenset[str]
    label: str
    declared: bool
    index_entries: int
    with_purpose: int
    purpose_fraction: float
    headline_symbols: tuple[str, ...]
    by_module: dict[str, frozenset[str]]


def _module_of(entry: ApiEntry | None) -> str:
    """The subsystem an api_index entry belongs to.

    Args:
        entry: The entry, or None when it didn't read.

    Returns:
        The folder of the entry's file, or `(root)` when it names none.
    """
    source = "" if entry is None else entry.file or ""
    return source.rpartition("/")[0] or _ROOT_MODULE


def _symbols_by_module(
    entries: Sequence[tuple[str, ApiEntry | None]],
) -> dict[str, frozenset[str]]:
    """The public symbols an api_index declares, by subsystem.

    Args:
        entries: Every api_index key with its entry.

    Returns:
        Subsystem to its symbols. A method's key counts as its class.
    """
    grouped: dict[str, set[str]] = {}
    for key, entry in entries:
        if key.startswith("_"):
            continue
        grouped.setdefault(_module_of(entry), set()).add(key.split(".")[0])
    return {module: frozenset(symbols) for module, symbols in grouped.items()}


def surface_lens(context: WheelContext, audit: DocstringAudit) -> SurfaceLens:
    """The wheel's symbol surface, declared or derived.

    The manifest declares the surface; without one, the package's own
    public definitions ARE the surface (the docstring walk already
    collects them). A wheel that never adopted MIRI still gets an
    honest coverage number instead of "nothing to join against".

    Args:
        context: The wheel under analysis.
        audit: The docstring audit carrying the AST-derived fallback.

    Returns:
        The surface with its provenance.
    """
    manifest = context.shipped.manifest
    entries = [] if manifest is None else manifest.entries()
    reference = (
        None if manifest is None else manifest.quick_reference
    ) or ShippedQuickReference()
    by_module = _symbols_by_module(entries)
    declared = frozenset[str]().union(*by_module.values())
    with_purpose = sum(
        entry is not None and bool((entry.purpose or "").strip())
        for _key, entry in entries
    )
    return SurfaceLens(
        names=declared or frozenset(audit.public_names),
        by_module=by_module,
        label="declared" if entries else "public (AST-derived)",
        declared=bool(entries),
        index_entries=len(entries),
        with_purpose=with_purpose,
        purpose_fraction=with_purpose / len(entries) if entries else 0.0,
        headline_symbols=reference.primary_classes + reference.key_methods,
    )


@dataclass(frozen=True)
class ExamplesLens:
    """Every example in the wheel, judged wherever it lies.

    Attributes:
        discoverable: Members under a shipped import package —
            attached at install, importlib-reachable.
        orphaned: Members anywhere else (a `.data` tree, a stray
            root) — pip installs them detached from the package.
        used: Identifiers the examples exercise (names, attributes,
            imports).
        exercised: Surface symbols the union covers.
        details: Capped per-file evidence lines, best contributors
            first.
        per_file_new: New-to-the-union symbol counts, one per example,
            highest first. The median is what one more example is
            worth, which is the only honest way to price the gap.
    """

    discoverable: tuple[str, ...]
    orphaned: tuple[str, ...]
    used: frozenset[str]
    exercised: int
    details: tuple[str, ...]
    per_file_new: tuple[int, ...]

    def median_new(self) -> int:
        """Symbols a typical example of this package adds.

        Returns:
            The median new-to-the-union count, 0 when no example ships.
        """
        if not self.per_file_new:
            return 0
        ordered = sorted(self.per_file_new)
        return ordered[len(ordered) // 2]

    @property
    def count(self) -> int:
        """All example files, wherever they lie."""
        return len(self.discoverable) + len(self.orphaned)


def _example_detail(source: str, member: str, surface: frozenset[str]) -> str:
    """One example's quality line: size, complexity, error handling.

    Args:
        source: The example's text.
        member: Its member path.
        surface: The surface symbols.

    Returns:
        The per-file evidence line (radon complexity when available).
    """
    lines = source.count("\n") + 1
    used = len(surface & set(IDENTIFIER.findall(source)))
    handles = "try/except shown" if "except" in source else "no error handling"
    complexity = ""
    try:
        from radon.complexity import cc_visit  # type: ignore[import-untyped]

        blocks = cc_visit(source)
        worst = max((block.complexity for block in blocks), default=1)
        complexity = f" · max complexity {worst} (radon)"
    except (ImportError, SyntaxError):
        pass
    name = member.rsplit("/", 1)[-1]
    return f"{name}: {lines} lines · uses {used} symbols · {handles}{complexity}"


def examples_lens(context: WheelContext, surface: SurfaceLens) -> ExamplesLens:
    """Measure every example, discoverable or not.

    `context.example_files` matches any examples/ tree in the wheel.
    The lens measures ALL of them — teaching value does not vanish
    because the address is wrong; placement is the layout row's score.

    Args:
        context: The wheel under analysis.
        surface: The surface to join against.

    Returns:
        The lens, evidence capped to the top contributors.
    """
    import_roots = set(context.import_name_candidates)
    discoverable = [
        member
        for member in context.example_files
        if member.split("/", 1)[0] in import_roots
    ]
    orphaned = [
        member
        for member in context.example_files
        if member.split("/", 1)[0] not in import_roots
    ]
    used: set[str] = set()
    rows: list[tuple[int, str]] = []
    for member in [*discoverable, *orphaned]:
        source = context.read_text(member) or ""
        words = set(IDENTIFIER.findall(source))
        contribution = len((surface.names & words) - used)
        rows.append(
            (
                contribution,
                _example_detail(source, member, surface.names)
                + f" ({contribution} new to the union)",
            )
        )
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
            elif isinstance(node, ast.Import | ast.ImportFrom):
                for alias in node.names:
                    used.add((alias.asname or alias.name).split(".")[-1])
    details = [
        line for _, line in sorted(rows, key=lambda row: -row[0])[:EXAMPLE_DETAIL_CAP]
    ]
    if len(rows) > EXAMPLE_DETAIL_CAP:
        details.append(f"+ {len(rows) - EXAMPLE_DETAIL_CAP} more example file(s)")
    return ExamplesLens(
        discoverable=tuple(discoverable),
        orphaned=tuple(orphaned),
        used=frozenset(used),
        exercised=len(surface.names & used),
        details=tuple(details),
        per_file_new=tuple(count for count, _ in rows),
    )


def _is_teaching_doc(member: str) -> bool:
    """Is this markdown addressed to a consumer, or an internal note?

    Args:
        member: The wheel member path.

    Returns:
        True for anything under a `docs/` directory (wherever the
        producer put it) and for a package-root README; False for a
        README buried in a source subpackage, which is written for
        whoever maintains that subpackage.
    """
    parts = member.split("/")
    if "docs" in parts[:-1]:
        return True
    return parts[-1] == FILE_README and len(parts) <= _ROOT_README_DEPTH


@dataclass(frozen=True)
class DocsLens:
    """Every markdown DOC MEMBER in the wheel, wherever it lies.

    "Wherever it lies" is the point — a doc member counts whether it sits
    canonically or in a `.data/` bucket — but it was never every markdown
    file: `_is_doc_member` requires a `docs/` directory in the path or a
    README near the root. A wheel with markdown elsewhere has more `.md`
    than this counts, which is how the layout row and the docs row came
    to publish two true counts one apart.

    Attributes:
        files: How many markdown doc members the wheel carries.
        total_bytes: Their combined size.
        words: Every identifier the docs name.
        mentioned: Surface symbols the docs name.
        code_blocks: Fenced python blocks across all of them.
        teaching_total: docs/ files — the denominator the
            teaching-without-code judgment is scored over.
        self_contained_blocks: Blocks whose every name is bound by the
            document itself — a reader can copy them and they run.
        unbound_blocks: Blocks that assume a name the document never
            establishes (`client`, an id variable). Not a false claim,
            so not a check violation; a direct measure of how much a
            reader must reconstruct before anything runs.
        teaching_without_code: docs/ files with zero runnable blocks —
            the per-file judgment that stops one generated README from
            covering for silent teaching docs.
        details: Capped per-file evidence lines, most mentions first.
    """

    files: int
    total_bytes: int
    words: frozenset[str]
    mentioned: int
    code_blocks: int
    teaching_total: int
    teaching_without_code: tuple[str, ...]
    self_contained_blocks: int
    unbound_blocks: int
    details: tuple[str, ...]


def docs_lens(context: WheelContext, surface: SurfaceLens) -> DocsLens:
    """Measure every markdown file against the surface.

    Args:
        context: The wheel under analysis.
        surface: The surface to join against.

    Returns:
        The lens, evidence capped to the top mentioners.
    """
    doc_words: set[str] = set()
    total_bytes = 0
    files = 0
    blocks_total = 0
    rows: list[tuple[int, str]] = []
    teaching_total = 0
    unbound_ordinals = 0
    total_blocks = 0
    teaching_without_code: list[str] = []
    for member in context.names:
        if not member.endswith(".md"):
            continue
        if member.endswith("agent-metadata/README.md"):
            # Counted by its own inventory row; counting it here too let
            # one generated README stand in for the teaching docs.
            continue
        if not _is_teaching_doc(member):
            # An internal note is not a teaching document. miri-py ships
            # `features/analyze/engine/integrations/README.md`, an aside whose
            # snippets elide their typing imports, and judging the docs
            # row on it graded a file no consumer was ever meant to read.
            continue
        files += 1
        text = context.read_text(member) or ""
        total_bytes += len(text)
        words = set(IDENTIFIER.findall(text))
        doc_words_before = set(doc_words)
        doc_words.update(words)
        blocks = len(FENCED_PYTHON.findall(text))
        blocks_total += blocks
        total_blocks += blocks
        unbound_ordinals += len({ordinal for ordinal, _ in unbound_local_names(text)})
        mentions = len(surface.names & words)
        name = member.rsplit("/", 1)[-1]
        label = _distinct_labels([member])[0] if "/" in member else name
        contribution = len((surface.names & words) - doc_words_before)
        rows.append(
            (
                mentions,
                f"{label}: {len(text) // 1024}KB · {blocks} code block(s) · "
                f"mentions {mentions} symbols ({contribution} new to the union)",
            )
        )
        if "/docs/" in member:
            teaching_total += 1
            if blocks == 0:
                teaching_without_code.append(name)
    details = [
        line for _, line in sorted(rows, key=lambda row: -row[0])[:DOC_DETAIL_CAP]
    ]
    if len(rows) > DOC_DETAIL_CAP:
        details.append(f"+ {len(rows) - DOC_DETAIL_CAP} more file(s)")
    return DocsLens(
        files=files,
        total_bytes=total_bytes,
        words=frozenset(doc_words),
        mentioned=len(surface.names & doc_words),
        code_blocks=blocks_total,
        teaching_total=teaching_total,
        teaching_without_code=tuple(teaching_without_code),
        self_contained_blocks=total_blocks - unbound_ordinals,
        unbound_blocks=unbound_ordinals,
        details=tuple(details),
    )


@dataclass(frozen=True)
class PatternsLens:
    """The usage-patterns document, joined against the surface.

    Attributes:
        total: Declared patterns.
        naming_real: Patterns whose text names at least one surface
            symbol — the difference between guidance and filler.
    """

    total: int
    naming_real: int


def patterns_lens(context: WheelContext, surface: SurfaceLens) -> PatternsLens:
    """Measure the usage-patterns document.

    Args:
        context: The wheel under analysis.
        surface: The surface to join against.

    Returns:
        The lens; zero patterns when the wheel ships no document, or one
        that isn't a JSON object.
    """
    document = context.shipped.usage_patterns
    if document is None:
        return PatternsLens(total=0, naming_real=0)
    return PatternsLens(
        total=document.written_count(), naming_real=document.naming(surface.names)
    )


def suggest_symbols(surface: SurfaceLens, used: frozenset[str]) -> str:
    """The symbols a thin wheel should teach first.

    quick_reference's headline symbols not yet exercised; when those
    are covered (or absent), the uncovered surface alphabetically.

    Args:
        surface: The surface with its headline symbols.
        used: Identifiers the examples exercise, or the docs name.

    Returns:
        A comma-joined shortlist, or "(surface covered)".
    """
    uncovered = [name for name in surface.headline_symbols if name not in used]
    if not uncovered:
        uncovered = sorted(surface.names - used)
    return ", ".join(uncovered[:SUGGESTED_SYMBOLS]) or "(surface covered)"
