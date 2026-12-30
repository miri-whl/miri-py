"""The substance scanners: one lens, one frozen result, no side effects.

Each lens walks the wheel once and returns everything its report row
needs — counts, joins, and capped per-file evidence lines. The surface
they join against comes from `substance_surface`. The row
construction in `substance.py` only formats; it never re-scans. Every
number is a pure function of the wheel bytes.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Final

from miri_framework.reporting.substance_models import TARGET_EXAMPLE_COVERAGE

from .context import WheelContext
from .doc_blocks import unbound_local_names
from .substance_layout import FENCED_PYTHON
from .substance_surface import (
    DOCSTRING_EVIDENCE_CAP,
    LABEL_SEGMENTS,
    DocstringAudit,
    SurfaceLens,
    docstring_coverage,
    surface_lens,
)

__all__ = [
    "DOCSTRING_EVIDENCE_CAP",
    "DocsLens",
    "DocstringAudit",
    "ExamplesLens",
    "PatternsLens",
    "SurfaceLens",
    "docs_lens",
    "docstring_coverage",
    "examples_lens",
    "patterns_lens",
    "suggest_symbols",
    "surface_lens",
]

IDENTIFIER: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
SUGGESTED_SYMBOLS: Final[int] = 5
#: Fewer declared patterns than this and the row prescribes a fix.
PATTERNS_FLOOR: Final[int] = 3
# Per-row evidence caps: the top contributors carry the story; a
# 155-file wheel must not print 155 sub-lines.
EXAMPLE_DETAIL_CAP: Final[int] = 10
DOC_DETAIL_CAP: Final[int] = 12
#: The package-root document a reader is expected to find.
FILE_README: Final[str] = "README.md"
#: `<package>/README.md` is two segments; anything deeper is internal.
_ROOT_README_DEPTH: Final[int] = 2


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

    def all_orphaned(self) -> bool:
        """Whether examples ship, and none installs inside the package.

        Returns:
            True when every example is detached at install.
        """
        return bool(self.orphaned) and not self.discoverable

    def symbols_owed(self, surface: SurfaceLens) -> int:
        """How many more symbols the examples must exercise.

        Args:
            surface: The surface they were joined against.

        Returns:
            The symbols still missing, 0 once the target is met.
        """
        return surface.short_of(TARGET_EXAMPLE_COVERAGE, self.exercised)

    def files_owed(self, surface: SurfaceLens) -> int:
        """How many more examples this package's own density implies.

        Args:
            surface: The surface they were joined against.

        Returns:
            Example files still owed: 0 when the target is met, and 1
            when no example adds a symbol yet, because something must be
            written before there is a median to divide by.
        """
        owed = self.symbols_owed(surface)
        if not owed:
            return 0
        density = self.median_new()
        return -(-owed // density) if density else 1


def _example_detail(source: str, member: str, surface: SurfaceLens) -> str:
    """One example's quality line: size, complexity, error handling.

    Args:
        source: The example's text.
        member: Its member path.
        surface: The surface to join against.

    Returns:
        The per-file evidence line (radon complexity when available).
    """
    lines = source.count("\n") + 1
    used = len(surface.named_in(set(IDENTIFIER.findall(source))))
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
        contribution = len(surface.named_in(words) - used)
        rows.append(
            (
                contribution,
                _example_detail(source, member, surface)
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
        exercised=len(surface.named_in(used)),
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

    def silent_files(self) -> list[str]:
        """The teaching docs without runnable code, each name once.

        Returns:
            Their file names, in wheel order.
        """
        return list(dict.fromkeys(self.teaching_without_code))

    def teaching_share(self) -> float:
        """The share of teaching docs that show runnable code.

        Returns:
            0..1, and 1 when the wheel ships no docs/ file.
        """
        return 1.0 - len(self.teaching_without_code) / max(self.teaching_total, 1)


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
        unbound_ordinals += len({ordinal for ordinal, _ in unbound_local_names(text)})
        named = surface.named_in(words)
        mentions = len(named)
        name = member.rsplit("/", 1)[-1]
        label = "/".join(member.split("/")[-LABEL_SEGMENTS:])
        contribution = len(named - doc_words_before)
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
        mentioned=len(surface.named_in(doc_words)),
        code_blocks=blocks_total,
        teaching_total=teaching_total,
        teaching_without_code=tuple(teaching_without_code),
        self_contained_blocks=blocks_total - unbound_ordinals,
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

    def is_thin(self) -> bool:
        """Whether the document declares too few patterns.

        Returns:
            True below the floor, also when no document ships.
        """
        return self.total < PATTERNS_FLOOR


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
    uncovered = surface.to_teach_first(used)
    return ", ".join(uncovered[:SUGGESTED_SYMBOLS]) or "(surface covered)"
