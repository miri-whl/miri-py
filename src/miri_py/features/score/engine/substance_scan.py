"""The layout scan: what the wheel ships, and where it went instead.

Split from `substance_layout`, which crossed the 700-line cap when the
TARGET slots learned to read a check's condition verdict. This half
answers "what is in the wheel and is it reachable"; the other half turns
that into the HAVE/TARGET card. The dependency runs one way — the tree
imports the scan — and `substance_layout` re-exports everything here, so
existing dotted paths keep working.
"""

from __future__ import annotations

import json
import posixpath
import re
from collections import Counter
from dataclasses import dataclass
from typing import Final

from .constants import (
    FILE_AGENT_EXAMPLES,
)
from .context import WheelContext

#: The key AGENT_EXAMPLES.json lists its entries under.
#: Markdown sources that convert into an agent-metadata document.
FILE_CHANGELOG_MD: Final[str] = "CHANGELOG.md"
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
        resources.files("miri_py")
        / "features"
        / "score"
        / "engine"
        / "policy"
        / "substance.yaml"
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


#: Shown where radon measured nothing, instead of a complexity of 0.
COMPLEXITY_NOT_MEASURED: Final[str] = "not measured"


@dataclass(frozen=True)
class MisplacedPythonStats:
    """What the misplaced examples are worth, measured where they lie.

    Was `tuple[int, int, int]`, unpacked positionally by its one caller,
    and the third member started at 0: with radon missing, the report
    said "max radon complexity 0" about code nobody measured.

    Attributes:
        compiling: Files that byte-compile.
        with_handling: Compiling files that show try/except.
        worst_complexity: The worst radon cyclomatic complexity seen,
            None when radon measured no file.
    """

    compiling: int
    with_handling: int
    worst_complexity: int | None

    def complexity_label(self) -> str:
        """The worst complexity as the report prints it.

        Returns:
            The number, or `COMPLEXITY_NOT_MEASURED`.
        """
        if self.worst_complexity is None:
            return COMPLEXITY_NOT_MEASURED
        return str(self.worst_complexity)


def _misplaced_python_stats(
    context: WheelContext, members: list[str]
) -> MisplacedPythonStats:
    """What the misplaced examples are worth, measured where they lie.

    Args:
        context: The open wheel.
        members: The misplaced `.py` member paths.

    Returns:
        The counts, with complexity absent when radon measured nothing.
    """
    compiling = 0
    with_handling = 0
    worst_complexity: int | None = None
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

            measured = max((block.complexity for block in cc_visit(source)), default=1)
        except (ImportError, SyntaxError):
            continue
        worst_complexity = (
            measured if worst_complexity is None else max(worst_complexity, measured)
        )
    return MisplacedPythonStats(
        compiling=compiling,
        with_handling=with_handling,
        worst_complexity=worst_complexity,
    )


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
        # Absent from dist-info is not the same as absent from the
        # wheel. A producer who wrote it to the package root has done
        # the work and put it where no consumer looks, and the old
        # advice - "miri build generates it once examples live
        # in-package" - named a cause that was not theirs and sent them
        # looking at their examples. Reported by the standards team,
        # who shipped exactly this and read past it.
        elsewhere = [
            name
            for name in context.names
            if posixpath.basename(name) == FILE_AGENT_EXAMPLES
        ]
        if elsewhere:
            return [
                f"{FILE_AGENT_EXAMPLES} ships at {elsewhere[0]}, not in "
                "dist-info where the extensions spec puts it - no "
                "consumer reads the copy that is there"
            ]
        return [
            f"dist-info carries no {FILE_AGENT_EXAMPLES} - miri build "
            "generates it once examples live in-package"
        ]
    index = context.shipped.example_index
    if index is None and not _parses(raw):
        return [f"{FILE_AGENT_EXAMPLES} present but is not valid JSON"]
    if index is None or not index.lists_examples():
        return [f"{FILE_AGENT_EXAMPLES} present but declares no examples list"]
    members = set(context.names)
    resolved = 0
    strays: list[str] = []
    for pointer in index.pointers():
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
        f"{FILE_AGENT_EXAMPLES}: {resolved}/{index.written_count()} pointer(s) "
        "resolve inside the import package"
    ]
    lines.extend(f"  {stray}" for stray in strays[:_STRAY_POINTER_CAP])
    return lines


def _parses(text: str) -> bool:
    """Whether a document is JSON at all, to tell a reader why it didn't read.

    Args:
        text: The document as shipped.

    Returns:
        True when it parses, whatever its shape.
    """
    try:
        json.loads(text)
    except json.JSONDecodeError:
        return False
    return True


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
            stats = _misplaced_python_stats(context, misplaced_python)
            details.append(
                f"  examples: {len(misplaced_python)} .py under the tree "
                f"({len(context.example_files)} match the examples pattern "
                "- the examples row measures those) · "
                f"{stats.compiling} compile · {stats.with_handling} show try/except"
                f" · max radon complexity {stats.complexity_label()} — compiles "
                "as Python; "
                "imports are verified once discoverable"
            )
        if misplaced_markdown:
            blocks = sum(
                len(FENCED_PYTHON.findall(context.read_text(member) or ""))
                for member in misplaced_markdown
            )
            # Named sets, like the examples line above. This said
            # "docs: 155 .md" beside a docs row reading "154 .md in the
            # wheel", and both were right: this counts every misplaced
            # `.md` under the tree, the row counts the subset that is a
            # doc member (under a `docs/` directory, or a root README).
            # Two true numbers one apart, with nothing to tell a reader
            # which was which, reads as the report contradicting itself
            # — a review panel duly read it that way. The subset is not
            # recomputed here: this module is upstream of the lens that
            # defines a doc member, and importing it back would be a
            # cycle, so the line says where the difference comes from
            # rather than asserting a second count.
            details.append(
                f"  docs: {len(misplaced_markdown)} .md under the tree "
                "(the docs row measures the subset under a docs/ "
                f"directory) · {blocks} fenced python block(s)"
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
        orphaned_payload: Non-teaching files the data scheme detached
            from the package, root → count. Kept apart from `misplaced`
            because it is a different defect with a worse consequence:
            teaching content that installs elsewhere is unread, while a
            data file the package OPENS at runtime is a FileNotFoundError
            the first time a user calls the function that needs it. The
            teaching lens measures value and must stay clean; this one
            only has to be visible, because it was not.
        index_misplaced: Whether AGENT_EXAMPLES.json ships somewhere
            other than dist-info. Counted apart from the teaching
            files: it is metadata, so it does not belong in `score`,
            but it is still a move a producer owes.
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
    orphaned_payload: dict[str, int]
    index_misplaced: bool
    score: float | None
    details: tuple[str, ...]

    @property
    def orphaned_files(self) -> int:
        """How many package data files the data scheme detached."""
        return sum(self.orphaned_payload.values())

    def installs_outside(self) -> bool:
        """Whether any file installs where the package can't reach it.

        Returns:
            True for a misplaced teaching file or detached package data.
        """
        return bool(self.misplaced or self.orphaned_payload)

    def files_to_move(self) -> int:
        """How many files the producer has to move.

        Returns:
            Teaching files, detached package data and a misplaced
            example index.
        """
        return self.misplaced_total + self.orphaned_files + int(self.index_misplaced)


#: What the data scheme's `data/` key is legitimately for: files whose
#: consumer is the ENVIRONMENT, not the package. A man page, a shell
#: completion, a systemd unit, an icon. Anything else under there is a
#: file the package itself most likely wants to open, and cannot.
_ENVIRONMENT_DIRS: Final[frozenset[str]] = frozenset(
    {"share", "etc", "man", "bin", "sbin", "lib", "include", "var", "completions"}
)

#: The folder a package's agent metadata lies in, wherever it ships.
_METADATA_ROOT: Final[str] = "agent-metadata/"

#: Extensions the teaching lens already measures. A payload finding for
#: one of these would double-report a file the MOVES list names.
_TEACHING_SUFFIXES: Final[tuple[str, ...]] = (".md", ".py", ".ipynb", ".rst", ".txt")


def _is_orphaned_payload(member: str, import_roots: set[str]) -> bool:
    """Whether a member is package data the data scheme detached.

    The teaching lens filters on extension first and a docs/examples
    hint second, so a wheel shipping its lookup table through
    `.data/data/` had the one file whose loss breaks the library absent
    from the misplaced count AND from the first-page summary. Found by a
    review panel reading two reports of the same library side by side.

    The `data/` key has a real use and this must not cry wolf over it:
    a path under a recognised environment directory is a man page or a
    completion doing exactly what the scheme is for.

    Args:
        member: An archive member path.
        import_roots: Shipped import package names.

    Returns:
        True for a non-teaching file routed through the data scheme and
        not bound for the environment.
    """
    parts = member.split("/")
    if len(parts) < 3 or ".data" not in parts[0] or parts[1] != "data":
        return False
    if member.endswith("/") or member.endswith(_TEACHING_SUFFIXES):
        return False
    if CONTENT_HINT.search(member):
        return False
    if parts[2] in _ENVIRONMENT_DIRS:
        return False
    return bool(import_roots)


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


def _is_canonical(member: str, package: str) -> bool:
    """Whether a member lies where importlib.resources can reach it.

    Args:
        member: An archive member path.
        package: The main import package name.

    Returns:
        True inside the import package or an agent-metadata folder.
    """
    return f"{package}/" in member or _METADATA_ROOT in member


def _is_misplaced(member: str, package: str, import_roots: set[str]) -> bool:
    """Whether a member is teaching content an agent can't reach.

    Args:
        member: An archive member path.
        package: The main import package name.
        import_roots: Shipped import package names.

    Returns:
        True for a teaching file under a docs or examples folder that is
        outside every import package and the wheel's own metadata.
    """
    return (
        member.endswith(_TEACHING_SUFFIXES)
        and not _is_canonical(member, package)
        and ".dist-info/" not in member
        and member.split("/", 1)[0] not in import_roots
        and CONTENT_HINT.search(member) is not None
    )


def _content_root(member: str) -> str:
    """The folder a misplaced file is counted under.

    The deepest content root, not the wheel's .data wrapper: data/docs
    and data/examples are different remediation targets and the
    breakdown must say so. The file's own name is never part of it:
    `docs/a.md` counts under `docs`, where it used to be reported as a
    folder called `docs/a.md`.

    Args:
        member: A misplaced member path, always inside a folder.

    Returns:
        Its first two folders, or three inside a `.data` folder.
    """
    folders = member.split("/")[:-1]
    depth = 3 if ".data" in folders[0] else 2
    return "/".join(folders[:depth])


def _total_bytes(context: WheelContext, members: list[str]) -> int:
    """The combined size of some members.

    Args:
        context: The open wheel.
        members: Their paths.

    Returns:
        Their uncompressed bytes, 0 when the archive can't be read.
    """
    archive = context.archive
    if archive is None:
        return 0
    return sum(archive.getinfo(member).file_size for member in members)


def _document_move(member: str, fixes: dict[str, str]) -> str | None:
    """The move a changelog or migration guide owes.

    Args:
        member: A member path outside the canonical roots.
        fixes: The policy texts.

    Returns:
        The mapping line, or None for any other file.
    """
    name = posixpath.basename(member)
    if name == FILE_CHANGELOG_MD:
        return fixes[FIX_MOVE_CHANGELOG].format(name=name)
    if name.upper().startswith("MIGRATION"):
        return fixes[FIX_MOVE_MIGRATION].format(name=name)
    return None


def _mapping_lines(
    context: WheelContext,
    package: str,
    misplaced: dict[str, int],
    fixes: dict[str, str],
) -> list[str]:
    """Every correction the layout owes, the largest roots first.

    Args:
        context: The open wheel.
        package: The main import package name.
        misplaced: Misplaced content root to file count.
        fixes: The policy texts.

    Returns:
        A line per misplaced root up to the cap, then one per document
        that converts into agent metadata.
    """
    largest = sorted(misplaced.items(), key=lambda item: -item[1])
    roots = [
        f"{_mapping_line(root, package, fixes)}  ({count} file(s))"
        for root, count in largest[:_MAPPING_ROOT_CAP]
    ]
    moves = (
        _document_move(member, fixes)
        for member in context.names
        if not _is_canonical(member, package)
    )
    return roots + [move for move in moves if move is not None]


def _index_is_misplaced(context: WheelContext) -> bool:
    """Whether AGENT_EXAMPLES.json ships only outside dist-info.

    Args:
        context: The open wheel.

    Returns:
        True when the wheel has the index somewhere an agent won't look.
    """
    return context.dist_info_text(FILE_AGENT_EXAMPLES) is None and any(
        posixpath.basename(name) == FILE_AGENT_EXAMPLES for name in context.names
    )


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
    import_roots = set(context.import_name_candidates)
    strays = [
        member
        for member in context.names
        if _is_misplaced(member, package, import_roots)
    ]
    misplaced = dict(Counter(_content_root(member) for member in strays))
    python = [member for member in strays if member.endswith(".py")]
    markdown = [member for member in strays if member.endswith(".md")]
    orphaned_payload = Counter(
        "/".join(member.split("/")[:3])
        for member in context.names
        if _is_orphaned_payload(member, import_roots)
    )

    canonical_docs = sum(
        member.endswith(".md") and _is_canonical(member, package)
        for member in context.names
    )
    canonical_count = discoverable_example_count + canonical_docs
    found = canonical_count + len(strays)

    mapping_lines = _mapping_lines(context, package, misplaced, fixes)
    details = layout_narrative(
        context, package, misplaced, mapping_lines, python, markdown
    )
    return LayoutLens(
        misplaced=misplaced,
        misplaced_bytes=_total_bytes(context, strays),
        python=tuple(python),
        markdown=tuple(markdown),
        canonical_count=canonical_count,
        discoverable_examples=discoverable_example_count,
        canonical_docs=canonical_docs,
        misplaced_total=len(strays),
        orphaned_payload=dict(orphaned_payload),
        index_misplaced=_index_is_misplaced(context),
        score=round(canonical_count / found, 2) if found else None,
        details=tuple(details),
    )
