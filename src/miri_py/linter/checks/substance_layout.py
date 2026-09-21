"""The layout narrative: HAVE vs TARGET, and where pip puts each file.

The substance report's "layout vs PEP 427 / canonical" row carries a
story, not just a score: the tree the wheel ships (annotated with each
root's real install destination), the canonical target tree, the moves
between them, what the misplaced content contains measured in place,
and whether the AGENT_EXAMPLES.json pointers land inside a shipped
import package. Every line is a pure function of the wheel bytes.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass
from typing import Final

from miri_framework.json_types import JsonValue
from miri_framework.reporting.lint_report import LayoutNode, WheelLayout

from .constants import FILE_AGENT_EXAMPLES
from .context import WheelContext

FIX_MOVE_CHANGELOG: Final[str] = "move_changelog"
FIX_MOVE_MIGRATION: Final[str] = "move_migration"
FIX_MOVE_EXAMPLES_DIR: Final[str] = "move_examples_dir"
FIX_MOVE_GUIDES_DIR: Final[str] = "move_guides_dir"
FIX_MOVE_DOCS_DIR: Final[str] = "move_docs_dir"
FIX_TARGET_EXAMPLES_NOTE: Final[str] = "target_examples_note"


def fix_texts() -> dict[str, str]:
    """The what-to-do texts, from policy data.

    Returns:
        Fix template per situation key.
    """
    from importlib import resources

    import yaml

    text = (
        resources.files("miri_py") / "linter" / "checks" / "policy" / "substance.yaml"
    ).read_text()
    loaded = yaml.safe_load(text)
    return {str(key): str(value) for key, value in loaded.items()}


FENCED_PYTHON: Final[re.Pattern[str]] = re.compile(r"```python\b")
CONTENT_HINT: Final[re.Pattern[str]] = re.compile(
    r"(examples?|samples?|demos?|tutorials?|guides?|docs?)/", re.IGNORECASE
)
# Misplaced roots given their own MOVES line before counts speak alone.
_MAPPING_ROOT_CAP: Final[int] = 6

# HAVE lines list the largest misplaced roots; past this many the
# mapping lines already name the rest.
_HAVE_ROOT_CAP: Final[int] = 4
# Stray pointers named in the audit line before the count speaks alone.
_STRAY_POINTER_CAP: Final[int] = 5
# The AGENT_EXAMPLES index admits three spellings of the file locator;
# `path` is the resolvable one, so it is tried first.
_POINTER_KEYS: Final[tuple[str, ...]] = ("path", "file", "filename")


def _misplaced_python_stats(
    context: WheelContext, members: list[str]
) -> tuple[int, int, int]:
    """What the misplaced examples are worth, measured where they lie.

    Args:
        context: The open wheel.
        members: The misplaced `.py` member paths.

    Returns:
        (files that compile, files showing try/except, worst radon
        cyclomatic complexity seen).
    """
    compiling = 0
    with_handling = 0
    worst_complexity = 0
    for member in members:
        source = context.read_text(member) or ""
        try:
            compile(source, member, "exec")
            compiling += 1
        except SyntaxError:
            continue
        with_handling += "except" in source
        try:
            from radon.complexity import cc_visit  # type: ignore[import-untyped]

            worst_complexity = max(
                worst_complexity,
                max((block.complexity for block in cc_visit(source)), default=1),
            )
        except (ImportError, SyntaxError):
            pass
    return compiling, with_handling, worst_complexity


def _have_line(root: str, count: int, package: str) -> str:
    """One shipped root with its real install destination.

    Args:
        root: The misplaced root as the scan bucketed it.
        count: Files under it.
        package: The main import package name.

    Returns:
        The HAVE line. A `.data` root lands at the venv root itself
        (PEP 427's data category) — orphaned, and the installed RECORD
        writes those paths as `../../` escapes from site-packages. Any
        other root lands under site-packages as a plain directory:
        attached to nothing importable.
    """
    if ".data/" in root:
        tail = root.split(".data/", 1)[-1].rstrip("/")
        leaf = tail.rsplit("/", 1)[-1]
        return (
            f"  {tail}/ ({count} files) → <venv>/{leaf}/ — ORPHANED: "
            "installed detached from the package (the venv RECORD "
            "lists these as ../../ escapes)"
        )
    tail = root.rstrip("/")
    return (
        f"  {tail}/ ({count} files) → site-packages/{tail}/ — detached: "
        f"not importable, invisible to importlib.resources on {package}"
    )


def pointer_lines(context: WheelContext, package: str) -> list[str]:
    """The AGENT_EXAMPLES.json pointer audit, one detail line per verdict.

    A producer's index is only useful if every pointer lands on a real
    member inside a shipped import package — an entry that climbs out
    with `../` or names a `.data` path points at content pip installs
    detached from the package.

    Args:
        context: The open wheel.
        package: The main import package name (for the absence advice).

    Returns:
        Detail lines: absence, unparsability, or the resolved tally
        with the stray pointers named.
    """
    raw = context.dist_info_text(FILE_AGENT_EXAMPLES)
    if raw is None:
        return [
            f"dist-info carries no {FILE_AGENT_EXAMPLES} - miri build "
            "generates it once examples live in-package"
        ]
    try:
        document = json.loads(raw)
    except json.JSONDecodeError:
        return [f"{FILE_AGENT_EXAMPLES} present but is not valid JSON"]
    entries = document.get(FIELD_EXAMPLES) if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return [f"{FILE_AGENT_EXAMPLES} present but declares no examples list"]
    members = set(context.names)
    resolved = 0
    strays: list[str] = []
    for entry in entries:
        pointer = _entry_pointer(entry)
        if not pointer:
            continue
        clean = posixpath.normpath(pointer)
        in_package = any(
            clean.startswith(f"{root}/") for root in context.import_name_candidates
        )
        if clean.startswith(("..", "/")) or (clean in members and not in_package):
            strays.append(f"{pointer} - points outside the import package")
        elif clean not in members:
            strays.append(f"{pointer} - no such member in the wheel")
        else:
            resolved += 1
    lines = [
        f"{FILE_AGENT_EXAMPLES}: {resolved}/{len(entries)} pointer(s) "
        "resolve inside the import package"
    ]
    lines.extend(f"  {stray}" for stray in strays[:_STRAY_POINTER_CAP])
    return lines


def _entry_pointer(entry: JsonValue) -> str:
    """The file locator an index entry carries, raw.

    Args:
        entry: One `examples` entry, of whatever JSON shape.

    Returns:
        The locator string, or "" when the entry names no file.
    """
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        for key in _POINTER_KEYS:
            value = entry.get(key)
            if isinstance(value, str) and value:
                return value
    return ""


def layout_narrative(
    context: WheelContext,
    package: str,
    misplaced: dict[str, int],
    mapping_lines: list[str],
    misplaced_python: list[str],
    misplaced_markdown: list[str],
) -> list[str]:
    """The layout row's detail lines: HAVE, TARGET, MOVES, contents, pointers.

    The content is judged where it lies, wrong address or not: the
    producer deserves to know both that the location orphans it AND
    that what they wrote is good.

    Args:
        context: The open wheel.
        package: The main import package name.
        misplaced: Misplaced root → file count, from the layout scan.
        mapping_lines: The per-root correction lines already built.
        misplaced_python: Misplaced `.py` member paths.
        misplaced_markdown: Misplaced `.md` member paths.

    Returns:
        The detail lines, pointer audit last; just the pointer audit
        when nothing is misplaced.
    """
    details: list[str] = []
    if misplaced:
        details.append("HAVE (and where pip installs it):")
        details.append(f"  {package}/ → site-packages/{package}/ (code; attached)")
        largest = sorted(misplaced.items(), key=lambda item: -item[1])
        details.extend(
            _have_line(root, count, package) for root, count in largest[:_HAVE_ROOT_CAP]
        )
        details.append(
            f"TARGET: everything inside {package}/ — "
            f"{package}/{{agent-metadata, examples, docs}}/ ships in "
            "purelib and stays attached under every install mode"
        )
        details.append("MOVES:")
        details.extend(f"  {line}" for line in mapping_lines)
        details.append("WHAT THE MISPLACED CONTENT CONTAINS (measured in place):")
        if misplaced_python:
            compiling, with_handling, worst = _misplaced_python_stats(
                context, misplaced_python
            )
            details.append(
                f"  examples: {len(misplaced_python)} .py under the tree "
                f"({len(context.example_files)} match the examples pattern "
                "- the examples row measures those) · "
                f"{compiling} compile · {with_handling} show try/except · "
                f"max radon complexity {worst} — compiles as Python; "
                "imports are verified once discoverable"
            )
        if misplaced_markdown:
            blocks = sum(
                len(FENCED_PYTHON.findall(context.read_text(member) or ""))
                for member in misplaced_markdown
            )
            details.append(
                f"  docs: {len(misplaced_markdown)} .md · "
                f"{blocks} fenced python block(s)"
            )
    details.extend(pointer_lines(context, package))
    return details


@dataclass(frozen=True)
class LayoutLens:
    """Where the wheel's teaching content lies versus where it belongs.

    Attributes:
        misplaced: Misplaced content root → file count.
        misplaced_bytes: Their combined size.
        python: Misplaced `.py` member paths.
        markdown: Misplaced `.md` member paths.
        canonical_count: Teaching files already importlib-reachable.
        discoverable_examples: How many of those are examples.
        canonical_docs: How many are documents. Reported separately
            because "8 file(s), all canonical" in a wheel of 82 files
            leaves a reader guessing which 8.
        misplaced_total: Files everywhere else.
        score: canonical over everything found; None when the wheel
            carries no teaching content at all.
        details: The full narrative — HAVE, TARGET, MOVES, what the
            misplaced content contains, the pointer audit.
    """

    misplaced: dict[str, int]
    misplaced_bytes: int
    python: tuple[str, ...]
    markdown: tuple[str, ...]
    canonical_count: int
    discoverable_examples: int
    canonical_docs: int
    misplaced_total: int
    score: float | None
    details: tuple[str, ...]


def _mapping_line(root: str, package: str, fixes: dict[str, str]) -> str:
    """One misplaced root's correction.

    Args:
        root: The misplaced root as the scan bucketed it.
        package: The main import package name.
        fixes: The policy texts — the check ids these lines cite are
            the committee's vocabulary, read from data, never spoken
            by this module.

    Returns:
        The move, with the check ids that then verify the content.
    """
    tail = root.split(".data/", 1)[-1].rstrip("/")
    leaf = tail.rsplit("/", 1)[-1].lower()
    if "example" in leaf:
        return fixes[FIX_MOVE_EXAMPLES_DIR].format(tail=tail, package=package)
    if "guide" in leaf:
        return fixes[FIX_MOVE_GUIDES_DIR].format(tail=tail, package=package)
    return fixes[FIX_MOVE_DOCS_DIR].format(tail=tail, package=package)


def layout_lens(
    context: WheelContext,
    package: str,
    discoverable_example_count: int,
    fixes: dict[str, str],
) -> LayoutLens:
    """Scan the wheel for teaching content outside canonical locations.

    How close the layout is to canonical: teaching files already in
    importlib-reachable package locations vs the same content classes
    found anywhere else. 1.0 means every discovered teaching file is
    where an agent can read it.

    Args:
        context: The open wheel.
        package: The main import package name.
        discoverable_example_count: Examples already discoverable, from
            the examples lens — they count canonical here.
        fixes: The policy texts the mapping lines cite check ids from.

    Returns:
        The lens, narrative details included.
    """
    canonical_roots = (f"{package}/", "agent-metadata/")
    import_roots = set(context.import_name_candidates)
    misplaced: dict[str, int] = {}
    misplaced_bytes = 0
    python: list[str] = []
    markdown: list[str] = []
    for member in context.names:
        if not member.endswith((".md", ".py", ".ipynb", ".rst", ".txt")):
            continue
        if any(root in member for root in canonical_roots):
            continue
        if ".dist-info/" in member:
            continue
        if member.split("/", 1)[0] in import_roots:
            continue
        if not CONTENT_HINT.search(member):
            continue
        # Bucket by the deepest content root, not the wheel's .data
        # wrapper: data/docs and data/examples are different
        # remediation targets and the breakdown must say so.
        parts = member.split("/")
        depth = 3 if ".data" in parts[0] and len(parts) > 3 else 2
        key = "/".join(parts[:depth])
        misplaced[key] = misplaced.get(key, 0) + 1
        if member.endswith(".py"):
            python.append(member)
        elif member.endswith(".md"):
            markdown.append(member)
        archive = context.archive
        if archive is not None:
            misplaced_bytes += archive.getinfo(member).file_size

    canonical_docs = sum(
        1
        for member in context.names
        if member.endswith(".md") and any(r in member for r in canonical_roots)
    )
    canonical_count = discoverable_example_count + canonical_docs
    misplaced_total = sum(misplaced.values())
    score = (
        round(canonical_count / (canonical_count + misplaced_total), 2)
        if (canonical_count + misplaced_total)
        else None
    )

    mapping_lines = [
        f"{_mapping_line(root, package, fixes)}  ({count} file(s))"
        for root, count in sorted(misplaced.items(), key=lambda item: -item[1])[
            :_MAPPING_ROOT_CAP
        ]
    ]
    for member in context.names:
        name = member.rsplit("/", 1)[-1]
        if any(r in member for r in canonical_roots):
            continue
        if name == FILE_CHANGELOG_MD:
            mapping_lines.append(fixes[FIX_MOVE_CHANGELOG].format(name=name))
        elif name.upper().startswith("MIGRATION"):
            mapping_lines.append(fixes[FIX_MOVE_MIGRATION].format(name=name))

    details = layout_narrative(
        context, package, misplaced, mapping_lines, python, markdown
    )
    return LayoutLens(
        misplaced=misplaced,
        misplaced_bytes=misplaced_bytes,
        python=tuple(python),
        markdown=tuple(markdown),
        canonical_count=canonical_count,
        discoverable_examples=discoverable_example_count,
        canonical_docs=canonical_docs,
        misplaced_total=misplaced_total,
        score=score,
        details=tuple(details),
    )


#: HAVE-side statuses (the wheel as shipped).
LAYOUT_ATTACHED: Final[str] = "attached"
LAYOUT_ORPHANED: Final[str] = "orphaned"
LAYOUT_DETACHED: Final[str] = "detached"
#: TARGET-side statuses (the canonical slot's state).
LAYOUT_PRESENT: Final[str] = "present"
LAYOUT_PARTIAL: Final[str] = "partial"
LAYOUT_INCOMING: Final[str] = "incoming"
LAYOUT_MISSING: Final[str] = "missing"
#: The key AGENT_EXAMPLES.json lists its entries under.
FIELD_EXAMPLES: Final[str] = "examples"
#: Markdown sources that convert into an agent-metadata document.
FILE_CHANGELOG_MD: Final[str] = "CHANGELOG.md"
#: The special package subdirectories the canonical layout names.
_CANONICAL_DIRS: Final[tuple[str, ...]] = ("agent-metadata", "examples", "docs")


def wheel_layout(
    context: WheelContext,
    package: str,
    lens: LayoutLens,
    discoverable_example_count: int,
    orphaned_example_count: int,
    metadata_present: tuple[str, ...],
    metadata_missing: tuple[str, ...],
    fixes: dict[str, str],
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

    Returns:
        The HAVE and TARGET trees with per-node status.
    """
    have: list[LayoutNode] = []
    for root in context.import_name_candidates:
        files = [name for name in context.names if name.startswith(f"{root}/")]
        special = {
            directory: sum(
                1 for name in files if name.startswith(f"{root}/{directory}/")
            )
            for directory in _CANONICAL_DIRS
        }
        code = len(files) - sum(special.values())
        have.append(
            LayoutNode(
                label=f"{root}/",
                count=code,
                status=LAYOUT_ATTACHED,
                note="importable code — installs attached",
            )
        )
        have.extend(
            LayoutNode(label=f"  {directory}/", count=count, status=LAYOUT_ATTACHED)
            for directory, count in special.items()
            if count
        )
    dist_info = context.dist_info
    if dist_info is not None:
        indexed = context.dist_info_text(FILE_AGENT_EXAMPLES) is not None
        have.append(
            LayoutNode(
                label=f"{dist_info}/",
                status=LAYOUT_ATTACHED if indexed else LAYOUT_PARTIAL,
                note=(
                    f"{FILE_AGENT_EXAMPLES} ✓"
                    if indexed
                    else f"no {FILE_AGENT_EXAMPLES}"
                ),
            )
        )
    for root, count in sorted(lens.misplaced.items(), key=lambda item: -item[1]):
        if ".data/" in root:
            tail = root.split(".data/", 1)[-1].rstrip("/")
            leaf = tail.rsplit("/", 1)[-1]
            have.append(
                LayoutNode(
                    label=f".data/{tail}/",
                    count=count,
                    status=LAYOUT_ORPHANED,
                    note=f"→ installs to <venv>/{leaf}/ — ORPHANED",
                )
            )
            continue
        tail = root.rstrip("/")
        have.append(
            LayoutNode(
                label=f"{tail}/",
                count=count,
                status=LAYOUT_DETACHED,
                note=f"→ site-packages/{tail}/ — importable by nothing",
            )
        )

    canonical_docs = sum(
        1
        for name in context.names
        if name.endswith(".md")
        and (name.startswith(f"{package}/") or "agent-metadata/" in name)
    )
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
        LayoutNode(
            label=f"  dist-info/{FILE_AGENT_EXAMPLES}",
            status=(
                LAYOUT_PRESENT
                if context.dist_info is not None
                and context.dist_info_text(FILE_AGENT_EXAMPLES) is not None
                else LAYOUT_INCOMING
            ),
            note="generated by miri build once examples are in-package",
        ),
    ]
    return WheelLayout(have=have, target=target)


def _target_slot(
    label: str, present: int, missing: list[str], note_when_full: str
) -> LayoutNode:
    """One TARGET slot judged by which core documents fill it.

    Args:
        label: The slot's display path.
        present: Documents shipped.
        missing: Documents owed, by name.
        note_when_full: The note when nothing is owed.

    Returns:
        The node: present, partial (with the owed names), or missing.
    """
    total = present + len(missing)
    if not missing:
        return LayoutNode(
            label=label,
            count=present,
            unit=f"of {total} core document(s)",
            status=LAYOUT_PRESENT,
            note=note_when_full,
        )
    status = LAYOUT_PARTIAL if present else LAYOUT_MISSING
    return LayoutNode(
        label=label,
        count=present,
        unit=f"of {total} core document(s)",
        status=status,
        # Not the word "missing": the legend gives that a status of its
        # own ("nothing ships"), and a reader scanning a PARTIAL slot
        # read agent-metadata as absent when five files were right
        # there on the other side of the card.
        note=f"still owed: {', '.join(missing)}",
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
