"""The surface every substance lens joins against, and its docstrings.

One walk over the wheel's own modules finds the public definitions and
which of them open with a docstring. The surface is what the
sdk-manifest declares, or those definitions when it declares nothing.
The lenses in `substance_lenses` ask it what an example or a document
covers.
"""

from __future__ import annotations

import ast
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Final

from miri_framework.documents import ShippedQuickReference
from miri_framework.documents.manifest import ApiEntry, ShippedManifest
from miri_framework.reporting.substance_models import (
    TARGET_DOCSTRING_COVERAGE,
    symbols_to_reach,
)

from .context import WheelContext

DOCSTRING_EVIDENCE_CAP: Final[int] = 5
#: How many trailing path segments name a file in an evidence line.
LABEL_SEGMENTS: Final[int] = 3
#: The subsystem of a symbol whose entry names no folder.
_ROOT_MODULE: Final[str] = "(root)"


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

    def coverage(self) -> float:
        """The share of public definitions that carry a docstring.

        Returns:
            0..1, and 0 when the wheel defines nothing public.
        """
        return self.documented / self.total if self.total else 0.0

    def is_thin(self) -> bool:
        """Whether the wheel owes docstrings.

        Returns:
            True below the target; False when nothing public is defined.
        """
        return self.total > 0 and self.coverage() < TARGET_DOCSTRING_COVERAGE


def _distinct_labels(members: list[str], segments: int = LABEL_SEGMENTS) -> list[str]:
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


@dataclass(frozen=True, order=True)
class _ModuleDocstrings:
    """What one module documents, ordered by its counts, then its path.

    Attributes:
        documented: Its public definitions that open with a docstring.
        total: All its public definitions, at least one.
        member: The module's path in the wheel.
    """

    documented: int
    total: int
    member: str

    def coverage(self) -> float:
        """The share of its public definitions that carry a docstring.

        Returns:
            0..1.
        """
        return self.documented / self.total

    def is_complete(self) -> bool:
        """Whether every public definition carries a docstring.

        Returns:
            True when nothing is left to document.
        """
        return self.documented == self.total

    def evidence(self, label: str) -> str:
        """The module's line under the docstrings row.

        Args:
            label: The short name to print for it.

        Returns:
            The label with both counts.
        """
        return f"{label}: {self.documented}/{self.total} documented"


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
    names: set[str] = set()
    modules: list[_ModuleDocstrings] = []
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
            modules.append(_ModuleDocstrings(file_documented, file_total, member))
    # The sort is stable, so modules with the same share keep their own order.
    ranked = sorted(sorted(modules), key=_ModuleDocstrings.coverage)
    worst = ranked[:DOCSTRING_EVIDENCE_CAP]
    labels = _distinct_labels([module.member for module in worst])
    thinnest = tuple(
        module.evidence(label)
        for module, label in zip(worst, labels, strict=True)
        if not module.is_complete()
    )
    return DocstringAudit(
        documented=sum(module.documented for module in modules),
        total=sum(module.total for module in modules),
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

    @property
    def size(self) -> int:
        """How many symbols the surface has."""
        return len(self.names)

    def named_in(self, words: AbstractSet[str]) -> frozenset[str]:
        """The surface symbols among some identifiers.

        Args:
            words: Identifiers read from an example or a document.

        Returns:
            Those that belong to the surface.
        """
        return self.names & words

    def share(self, count: int) -> float:
        """What part of the surface a number of symbols is.

        Args:
            count: How many surface symbols are covered.

        Returns:
            0..1, and 0 when the surface is empty.
        """
        return count / self.size if self.names else 0.0

    def short_of(self, target: float, count: int) -> int:
        """How many more symbols a coverage target asks for.

        Args:
            target: The share to reach, 0..1.
            count: How many surface symbols are covered.

        Returns:
            The symbols still missing, 0 once the target is met.
        """
        return max(symbols_to_reach(target, self.size) - count, 0)

    def to_teach_first(self, known: AbstractSet[str]) -> list[str]:
        """The symbols to cover next, the most important first.

        Args:
            known: Identifiers the examples exercise, or the docs name.

        Returns:
            The headline symbols not yet known. When none are left, the
            rest of the surface in alphabetical order.
        """
        headline = [name for name in self.headline_symbols if name not in known]
        return headline or sorted(self.names - known)

    def untouched_modules(self, used: AbstractSet[str]) -> list[str]:
        """The subsystems no example reaches.

        Args:
            used: Identifiers the examples exercise.

        Returns:
            Their names, the one with the most symbols first.
        """
        untouched = [
            module for module, symbols in self.by_module.items() if not symbols & used
        ]
        return sorted(untouched, key=lambda module: -len(self.by_module[module]))


def _module_of(entry: ApiEntry | None) -> str:
    """The subsystem an api_index entry belongs to.

    Args:
        entry: The entry, or None when it didn't read.

    Returns:
        The folder of the entry's file, or `(root)` when it names none.
    """
    source = "" if entry is None else entry.file or ""
    return source.rpartition("/")[0] or _ROOT_MODULE


def _symbols_by_module(manifest: ShippedManifest | None) -> dict[str, frozenset[str]]:
    """The public symbols an api_index declares, by subsystem.

    Args:
        manifest: The wheel's sdk-manifest, or None when it ships none.

    Returns:
        Subsystem to its symbols. A method's key counts as its class.
    """
    if manifest is None:
        return {}
    grouped: dict[str, set[str]] = {}
    for key, entry in manifest.entries():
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
    by_module = _symbols_by_module(manifest)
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
