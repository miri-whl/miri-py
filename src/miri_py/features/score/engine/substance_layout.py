"""The layout card: the canonical tree, slot by slot.

The HAVE/TARGET graphic and the per-slot verdicts. The scan half lives
in `substance_scan`; this imports from it and never the other way.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping
from typing import Final

from miri_framework.reporting.lint_report import LayoutNode, WheelLayout

from ....constants.files import DIR_DOCS
from .constants import (
    FILE_AGENT_EXAMPLES,
    SBOMS_DIR_NAME,
    DocumentCondition,
)
from .context import WheelContext
from .substance_scan import (
    FENCED_PYTHON,
    FIX_TARGET_EXAMPLES_NOTE,
    LayoutLens,
    fix_texts,
    layout_lens,
    layout_narrative,
    pointer_lines,
)

__all__ = [
    "FENCED_PYTHON",
    "FIX_TARGET_EXAMPLES_NOTE",
    "LayoutLens",
    "fix_texts",
    "layout_lens",
    "layout_narrative",
    "pointer_lines",
    "wheel_layout",
]

#: HAVE-side statuses (the wheel as shipped).
LAYOUT_ATTACHED: Final[str] = "attached"
LAYOUT_ORPHANED: Final[str] = "orphaned"
LAYOUT_DETACHED: Final[str] = "detached"
#: TARGET-side statuses (the canonical slot's state).
LAYOUT_PRESENT: Final[str] = "present"
LAYOUT_PARTIAL: Final[str] = "partial"
LAYOUT_INCOMING: Final[str] = "incoming"
LAYOUT_MISSING: Final[str] = "missing"
#: The file exists in the wheel, at a path nothing reads. Distinct from
#: INCOMING (not built yet) because the producer's next move is a move,
#: not a build, and from MISSING because the content is right there.
LAYOUT_MISPLACED: Final[str] = "misplaced"
#: The special package subdirectories the canonical layout names.
_CANONICAL_DIRS: Final[tuple[str, ...]] = ("agent-metadata", "examples", "docs")

#: What marks a path as inside the wheel's data scheme folder.
_DATA_MARKER: Final[str] = ".data/"

#: What a teaching document is, for the slot that counts them.
MARKDOWN_SUFFIX: Final[str] = ".md"

#: What the TARGET side counts in each canonical directory, so the
#: HAVE side can say what its own larger number includes.
_COUNTED_NOUNS: Final[Mapping[str, str]] = {
    "agent-metadata": "core",
    "examples": "runnable",
    "docs": MARKDOWN_SUFFIX,
}

#: Named where the extras are always the same files; omitted where
#: they vary by wheel and naming them would be a guess.
_COUNTED_EXTRAS: Final[Mapping[str, str]] = {
    "agent-metadata": "api-graph, README",
}


def _canonical_doc_count(context: WheelContext, package: str) -> int:
    """How many teaching documents lie in the package's `docs/`.

    Only what the slot's own label claims. This counted every `.md`
    under the package plus anything in an `agent-metadata/` directory,
    so a wheel carrying `agent-metadata/README.md` beside three teaching
    docs drew "docs/*.md  4 file(s)" while the substance row said "3 .md
    in the wheel" — both true of different sets, and irreconcilable to a
    reader given only the labels. The broader count is still the right
    one for the layout SCORE, where a canonically placed agent README is
    canonical content; it is the wrong one for a slot that says where
    teaching documents go.

    Args:
        context: The open wheel.
        package: The main import package name.

    Returns:
        The number of `.md` files there.
    """
    docs_root = f"{package}/{DIR_DOCS}/"
    return sum(
        name.endswith(MARKDOWN_SUFFIX) and name.startswith(docs_root)
        for name in context.names
    )


def _package_nodes(
    context: WheelContext, root: str, counted: Mapping[str, int]
) -> list[LayoutNode]:
    """One shipped import package: its code, then its special folders.

    Args:
        context: The open wheel.
        root: The import package's name.
        counted: What the TARGET side counts in each special folder.

    Returns:
        The package's node, and one per special folder that holds files.
    """
    files = [name for name in context.names if name.startswith(f"{root}/")]
    special = {
        directory: sum(name.startswith(f"{root}/{directory}/") for name in files)
        for directory in _CANONICAL_DIRS
    }
    package_node = LayoutNode(
        label=f"{root}/",
        count=len(files) - sum(special.values()),
        status=LAYOUT_ATTACHED,
        note="importable code — installs attached",
    )
    folders = [
        LayoutNode(
            label=f"  {directory}/",
            count=count,
            status=LAYOUT_ATTACHED,
            note=_have_note(directory, count, counted[directory]),
        )
        for directory, count in special.items()
        if count
    ]
    return [package_node, *folders]


def _dist_info_node(context: WheelContext, dist_info: str) -> LayoutNode:
    """The dist-info folder, judged by whether it holds the examples index.

    Args:
        context: The open wheel.
        dist_info: The folder's name.

    Returns:
        The node: attached, or partial without the index.
    """
    if context.dist_info_text(FILE_AGENT_EXAMPLES) is None:
        return LayoutNode(
            label=f"{dist_info}/",
            status=LAYOUT_PARTIAL,
            note=f"no {FILE_AGENT_EXAMPLES}",
        )
    return LayoutNode(
        label=f"{dist_info}/", status=LAYOUT_ATTACHED, note=f"{FILE_AGENT_EXAMPLES} ✓"
    )


def _data_tail(root: str) -> str:
    """A root's path inside the wheel's `.data` folder.

    Args:
        root: The root as the scan bucketed it.

    Returns:
        What follows `.data/`, or the root itself when it isn't in one.
    """
    if _DATA_MARKER not in root:
        return root
    return root.split(_DATA_MARKER, 1)[-1].rstrip("/")


def _payload_node(root: str, count: int) -> LayoutNode:
    """Package data the data scheme detached.

    Args:
        root: The payload's root.
        count: Files under it.

    Returns:
        The orphaned node, with what it costs a user.
    """
    tail = _data_tail(root)
    return LayoutNode(
        label=f".data/{tail}/",
        count=count,
        status=LAYOUT_ORPHANED,
        note=(
            f"→ <venv>/{posixpath.basename(tail)}/ — ORPHANED: package data, not "
            "teaching content. Code that opens it raises FileNotFoundError "
            "after a clean install"
        ),
    )


def _misplaced_node(root: str, count: int) -> LayoutNode:
    """Teaching content that installs where nothing reads it.

    Args:
        root: The misplaced root.
        count: Files under it.

    Returns:
        The node: orphaned from a `.data` folder, detached otherwise.
    """
    if _DATA_MARKER in root:
        tail = _data_tail(root)
        return LayoutNode(
            label=f".data/{tail}/",
            count=count,
            status=LAYOUT_ORPHANED,
            note=f"→ installs to <venv>/{posixpath.basename(tail)}/ — ORPHANED",
        )
    tail = root.rstrip("/")
    return LayoutNode(
        label=f"{tail}/",
        count=count,
        status=LAYOUT_DETACHED,
        note=f"→ site-packages/{tail}/ — importable by nothing",
    )


def _largest_first(counts: Mapping[str, int]) -> list[tuple[str, int]]:
    """Roots with their file counts, the largest first.

    Args:
        counts: Root to file count.

    Returns:
        The pairs; roots of one size keep their order.
    """
    return sorted(counts.items(), key=lambda item: -item[1])


def _have_nodes(
    context: WheelContext, lens: LayoutLens, counted: Mapping[str, int]
) -> list[LayoutNode]:
    """The HAVE side: the wheel as shipped.

    Args:
        context: The open wheel.
        lens: The layout scan.
        counted: What the TARGET side counts in each special folder.

    Returns:
        The packages, dist-info, detached package data, then misplaced
        teaching content.
    """
    have = [
        node
        for root in context.import_name_candidates
        for node in _package_nodes(context, root, counted)
    ]
    if context.dist_info is not None:
        have.append(_dist_info_node(context, context.dist_info))
    # Package data comes before the teaching content deliberately: a
    # misplaced doc is unread, and a misplaced data file is a
    # FileNotFoundError the first time a user calls the function that
    # opens it.
    have.extend(
        _payload_node(root, count)
        for root, count in _largest_first(lens.orphaned_payload)
    )
    have.extend(
        _misplaced_node(root, count) for root, count in _largest_first(lens.misplaced)
    )
    return have


def wheel_layout(
    context: WheelContext,
    package: str,
    lens: LayoutLens,
    discoverable_example_count: int,
    orphaned_example_count: int,
    metadata_present: tuple[str, ...],
    metadata_missing: tuple[str, ...],
    fixes: dict[str, str],
    conditions: dict[str, DocumentCondition] | None = None,
) -> WheelLayout:
    """The drift graphic data: the shipped tree vs the canonical one.

    Every node is a pure function of the wheel bytes; the renderers
    only color what this says.

    Args:
        context: The open wheel.
        package: The main import package name.
        lens: The layout scan (misplaced roots and their sizes).
        discoverable_example_count: Examples under a shipped import
            package.
        orphaned_example_count: Examples anywhere else.
        metadata_present: agent-metadata documents the wheel ships.
        metadata_missing: The core documents it does not.
        fixes: The policy texts for id-citing slot notes.
        conditions: Document name to its governing check's verdict, so
            a document the standard does not ask this release for is
            not reported as owed.

    Returns:
        The HAVE and TARGET trees with per-node status.
    """
    canonical_docs = _canonical_doc_count(context, package)
    #: What the TARGET side asks for in each canonical directory. The
    #: HAVE side counts files, so it needs these to say what the
    #: difference is instead of leaving two numbers side by side.
    counted = {
        "agent-metadata": len(metadata_present),
        "examples": discoverable_example_count,
        "docs": canonical_docs,
    }
    target = [
        LayoutNode(
            label=f"{package}/",
            status=LAYOUT_PRESENT if package else LAYOUT_MISSING,
            note="the import package — everything below survives install",
        ),
        _target_slot(
            "  agent-metadata/",
            len(metadata_present),
            missing=list(metadata_missing),
            note_when_full="core documents shipped",
            conditions=conditions,
        ),
        _content_slot(
            "  examples/*.py",
            discoverable_example_count,
            orphaned_example_count,
            fixes[FIX_TARGET_EXAMPLES_NOTE],
        ),
        _content_slot(
            "  docs/*.md",
            canonical_docs,
            len(lens.markdown),
            "in the package, where agents read them",
        ),
        _index_slot(context),
    ]
    sboms = _sbom_slot(context)
    if sboms is not None:
        target.append(sboms)
    return WheelLayout(have=_have_nodes(context, lens, counted), target=target)


def _sbom_slot(context: WheelContext) -> LayoutNode | None:
    """The PEP 770 slot, shown only for a wheel that bundles binaries.

    The card is the shape a producer reads before the table, and for a
    wheel with vendored native code it was drawing an incomplete one:
    MIRI-PY-024 is a MUST worth 4 points for a missing
    `.dist-info/sboms/`, and the tree that is supposed to show what the
    wheel owes never mentioned it. A pure-Python wheel owes nothing
    here, so the slot is absent rather than satisfied — the same
    condition the check itself uses.

    Args:
        context: The open wheel.

    Returns:
        The node, or None when PEP 770 does not apply to this wheel.
    """
    if not context.has_binary_components:
        return None
    shipped = len(context.sbom_files)
    if shipped:
        return LayoutNode(
            label=f"  dist-info/{SBOMS_DIR_NAME}/",
            count=shipped,
            status=LAYOUT_PRESENT,
            note="bundled components are declared, so scanners can see them",
        )
    return LayoutNode(
        label=f"  dist-info/{SBOMS_DIR_NAME}/",
        status=LAYOUT_MISSING,
        note=(
            "binary components ship here undeclared - `auditwheel repair` "
            "writes this, and without it no scanner sees them"
        ),
    )


def _index_slot(context: WheelContext) -> LayoutNode:
    """The AGENT_EXAMPLES.json slot, told apart from a misplaced copy.

    A wheel that writes the index to the package root has done the work
    and put it where no consumer looks. Reporting that as "generated by
    miri build once examples are in-package" names a cause that is not
    the producer's and sends them to look at their examples, which are
    fine. Misplaced is its own state and reads as a move.

    Args:
        context: The open wheel.

    Returns:
        The node: present, misplaced (a move away), or not yet built.
    """
    if (
        context.dist_info is not None
        and context.dist_info_text(FILE_AGENT_EXAMPLES) is not None
    ):
        return LayoutNode(
            label=f"  dist-info/{FILE_AGENT_EXAMPLES}",
            status=LAYOUT_PRESENT,
            note="generated by miri build once examples are in-package",
        )
    stray = next(
        (
            name
            for name in context.names
            if posixpath.basename(name) == FILE_AGENT_EXAMPLES
        ),
        None,
    )
    if stray is not None:
        return LayoutNode(
            label=f"  dist-info/{FILE_AGENT_EXAMPLES}",
            status=LAYOUT_MISPLACED,
            note=f"ships at {stray} - move it into dist-info, where readers look",
        )
    return LayoutNode(
        label=f"  dist-info/{FILE_AGENT_EXAMPLES}",
        status=LAYOUT_INCOMING,
        note="generated by miri build once examples are in-package",
    )


def _have_note(directory: str, shipped: int, counted: int) -> str:
    """What to say beside a shipped directory's file count.

    Every one of these needs it, for the same reason: this side counts
    FILES and the TARGET side counts the subset it asks for, so the two
    numbers differ over the same directory with nothing relating them.
    A wheel shipping five agent-metadata files opposite "3 of 4 core
    document(s)" reads as two documents having gone missing — they have
    not, the extras are api-graph.json and the generated README, which
    are not core.

    This note existed for agent-metadata alone, so `examples/ 10` beside
    `examples/*.py 9` and `docs/ 4` beside `docs/*.md 3` were left to be
    reconciled by a reader who cannot see which file the gap is. A review
    panel read both pairs as the report contradicting itself, which is
    exactly what an unexplained gap looks like from outside.

    Args:
        directory: The special directory being described.
        shipped: How many files it holds.
        counted: How many the target side counts — core documents,
            runnable examples, teaching documents.

    Returns:
        The note, or empty when the two sides agree and nothing is owed
        an explanation.
    """
    noun = _COUNTED_NOUNS.get(directory)
    if noun is None or shipped <= counted:
        return ""
    extra = shipped - counted
    detail = _COUNTED_EXTRAS.get(directory, "")
    suffix = f" ({detail})" if detail else ""
    return f"{counted} {noun} + {extra} other{suffix}"


def _target_slot(
    label: str,
    present: int,
    missing: list[str],
    note_when_full: str,
    conditions: dict[str, DocumentCondition] | None = None,
) -> LayoutNode:
    """One TARGET slot judged by which core documents fill it.

    An absent document is not automatically owed. A conditional check
    decides whether its document applies to THIS release, and the slot
    reads that verdict rather than re-deciding it: the report used to
    say `condition_not_applicable` in the check table and "still owed"
    in this card, for the same document in the same run. A producer
    acts on the advice, not the verdict — and the advice here was to
    ship a migration guide for a first release, which validates while
    saying nothing. Reported by the standards team, who tested that the
    empty guide passes.

    Args:
        label: The slot's display path.
        present: Documents shipped.
        missing: Documents absent, by name — owed or not.
        note_when_full: The note when nothing is outstanding.
        conditions: Document name to its governing check's verdict.

    Returns:
        The node: present, partial (with what is outstanding and why),
        or missing.
    """
    verdicts = conditions or {}
    owed = [name for name in missing if name not in verdicts]
    undetermined = [
        name for name in missing if verdicts.get(name) == DocumentCondition.UNDETERMINED
    ]
    excused = [
        name
        for name in missing
        if verdicts.get(name) == DocumentCondition.NOT_APPLICABLE
    ]

    # A document the standard does not ask this release for leaves the
    # denominator, exactly as its check leaves the conformance one.
    total = present + len(owed) + len(undetermined)
    outstanding = owed + undetermined

    notes: list[str] = []
    if owed:
        # Not the word "missing": the legend gives that a status of its
        # own ("nothing ships"), and a reader scanning a PARTIAL slot
        # read agent-metadata as absent when five files were right
        # there on the other side of the card.
        notes.append(f"still owed: {', '.join(owed)}")
    if undetermined:
        notes.append(f"undetermined this run: {', '.join(undetermined)}")
    if excused:
        notes.append(f"not owed by this release: {', '.join(excused)}")

    if not outstanding:
        return LayoutNode(
            label=label,
            count=present,
            unit=f"of {total} core document(s)",
            status=LAYOUT_PRESENT,
            note="; ".join(notes) if notes else note_when_full,
        )
    return LayoutNode(
        label=label,
        count=present,
        unit=f"of {total} core document(s)",
        status=LAYOUT_PARTIAL if present else LAYOUT_MISSING,
        note="; ".join(notes),
    )


def _content_slot(
    label: str, in_place: int, elsewhere: int, note_when_full: str
) -> LayoutNode:
    """One TARGET content slot: filled, fillable by a move, or empty.

    Args:
        label: The slot's display path.
        in_place: Files already canonical.
        elsewhere: The same content class found misplaced.
        note_when_full: The note when the slot is filled.

    Returns:
        The node: present, incoming (a move fills it), or missing.
    """
    if in_place and elsewhere:
        return LayoutNode(
            label=label,
            count=in_place,
            status=LAYOUT_PARTIAL,
            note=f"← {elsewhere} more misplaced file(s) to move here",
        )
    if in_place:
        return LayoutNode(
            label=label, count=in_place, status=LAYOUT_PRESENT, note=note_when_full
        )
    if elsewhere:
        return LayoutNode(
            label=label,
            status=LAYOUT_INCOMING,
            note=f"← move the {elsewhere} misplaced file(s) here",
        )
    return LayoutNode(label=label, status=LAYOUT_MISSING, note="nothing shipped")
