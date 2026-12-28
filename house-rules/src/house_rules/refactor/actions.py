"""The three questions, and their results as frozen dataclasses.

- `find_uses` lists every use of a function, class or method.
- `find_family` lists the classes built on a class.
- `plan_move` works out what moving a file changes, and `Move.apply` does it.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from house_rules.config import Settings
from house_rules.constants import TEXT_ENCODING
from house_rules.refactor.server import running
from house_rules.refactor.source import (
    PACKAGE_FILE,
    first_definition,
    from_imports,
    last_name,
    module_name,
    position_of,
    read,
    with_edits,
)
from house_rules.refactor.wire import (
    AtPosition,
    Below,
    Document,
    FileEdits,
    Method,
    Place,
    RefactorError,
    Rename,
    Renames,
    TextEdit,
    TypeItem,
    UsesOf,
)

PYTHON_SUFFIX: Final[str] = ".py"
#: git grep exits 0 with a match and 1 with none.
_GREP_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 1})
_GREP_LINE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<path>[^\0]+)\0(?P<line>\d+)[:\0](?P<text>.*)$"
)


@dataclass(frozen=True)
class Family:
    """A class and the classes built directly on it.

    Attributes:
        item: The class.
        children: Each class one step below, with its own children.
    """

    item: TypeItem
    children: tuple[Family, ...] = ()


@dataclass(frozen=True)
class Mention:
    """A line that names a module as text.

    Attributes:
        place: The line.
        text: What it says.
    """

    place: Place
    text: str


@dataclass(frozen=True)
class Move:
    """What moving a file changes.

    Attributes:
        old: The file today.
        new: Where it goes.
        fixes: The files whose imports change.
        mentions: Lines that still name the old module, for a person to check.
    """

    old: Path
    new: Path
    fixes: tuple[FileEdits, ...]
    mentions: tuple[Mention, ...]

    def apply(self) -> None:
        """Fix the imports, then move the file.

        Every new text is worked out before the first write, so a bad edit
        leaves the repo as it was.
        """
        changed = [
            (fix.path, with_edits(read(fix.path), fix.edits)) for fix in self.fixes
        ]
        self.new.parent.mkdir(parents=True, exist_ok=True)
        for path, text in changed:
            path.write_bytes(text.encode(TEXT_ENCODING))
        self.old.rename(self.new)


@dataclass(frozen=True)
class _Left:
    """The imports of a moved module that Pyrefly doesn't fix."""

    fixes: tuple[FileEdits, ...]
    mentions: tuple[Mention, ...]


@dataclass(frozen=True)
class _Kin:
    """A class and every class below it, at any depth."""

    item: TypeItem
    below: frozenset[TypeItem]


async def find_uses(root: Path, path: Path, name: str) -> tuple[Place, ...]:
    """Find every use of a name.

    Args:
        root: The repo's root.
        path: The file that defines it.
        name: The name, or `Class/method`.

    Returns:
        Each line that uses it, sorted.

    Raises:
        RefactorError: The file defines no such name, or Pyrefly failed.
    """
    place = position_of(read(path), name)
    async with running(root) as server:
        await server.open(path, last_name(name))
        answer = await server.ask(
            Method.REFERENCES, UsesOf(Document(path.as_uri()), place)
        )
    return tuple(sorted({Place.read(one) for one in answer.each()}))


async def find_family(root: Path, path: Path, name: str) -> Family:
    """Find the classes built on a class.

    Args:
        root: The repo's root.
        path: The file that defines the class.
        name: The class.

    Returns:
        The class, with the classes below it.

    Raises:
        RefactorError: The file defines no such class, or Pyrefly failed.
    """
    place = position_of(read(path), name)
    async with running(root) as server:
        await server.open(path, last_name(name))
        answer = await server.ask(
            Method.PREPARE_TREE, AtPosition(Document(path.as_uri()), place)
        )
        roots = [TypeItem.read(one) for one in answer.each()]
        if not roots:
            raise RefactorError(f"{name} is not a class")
        waiting, seen, kin = [roots[0]], {roots[0]}, list[_Kin]()
        while waiting:
            item = waiting.pop()
            answer = await server.ask(Method.SUBTYPES, Below(item.sent))
            below = frozenset(TypeItem.read(one) for one in answer.each())
            kin.append(_Kin(item, below))
            waiting.extend(below - seen)
            seen |= below
    return _family(roots[0], kin)


def _family(item: TypeItem, kin: list[_Kin]) -> Family:
    """Arrange classes by generation.

    Pyrefly lists every descendant of a class, so a child is a descendant that
    no other descendant stands above.

    Args:
        item: The class at the top.
        kin: Every class in the tree with its descendants.

    Returns:
        The tree.
    """
    below = next(one.below for one in kin if one.item == item)
    lower = {deep for one in kin if one.item in below for deep in one.below}
    children = sorted(below - lower, key=lambda child: child.place)
    return Family(item, tuple(_family(child, kin) for child in children))


async def plan_move(settings: Settings, old: Path, new: Path) -> Move:
    """Work out what moving a file changes, without changing anything.

    Args:
        settings: The repo's settings, for its root and the files it excludes.
        old: The file today.
        new: Where it goes.

    Returns:
        The move.

    Raises:
        RefactorError: The move isn't one this command can make, or Pyrefly
            failed.
    """
    root = settings.root
    if new.suffix != PYTHON_SUFFIX or not new.is_relative_to(root):
        raise RefactorError(f"not a Python file in this repo: {new}")
    if new.exists():
        raise RefactorError(f"{new.relative_to(root)} exists already")
    if PACKAGE_FILE in (old.name, new.name):
        raise RefactorError(f"can't move a package's {PACKAGE_FILE}")
    if (old.parent / PACKAGE_FILE).is_file() and not (
        new.parent / PACKAGE_FILE
    ).is_file():
        # Without it the module's new name is a guess, and a built wheel can
        # leave the folder out.
        raise RefactorError(
            f"{new.parent.relative_to(root)} is not a package; add its "
            f"{PACKAGE_FILE} first"
        )
    async with running(root) as server:
        await server.open(old, first_definition(read(old)))
        answer = await server.ask(
            Method.WILL_RENAME, Renames((Rename(old.as_uri(), new.as_uri()),))
        )
    fixes = FileEdits.read_all(answer)
    outside = [fix.path for fix in fixes if not fix.path.is_relative_to(root)]
    if outside:
        raise RefactorError(f"the move would edit {outside[0]}, outside this repo")
    left = _left_by_pyrefly(settings, old, new, _lines_of(fixes))
    fixes = _merged((*fixes, *left.fixes))
    fixed = _lines_of(fixes)
    named = {one.place: one for one in (*_mentions(settings, old), *left.mentions)}
    mentions = tuple(named[place] for place in sorted(named) if place not in fixed)
    return Move(old, new, fixes, mentions)


def _lines_of(fixes: tuple[FileEdits, ...]) -> frozenset[Place]:
    """The lines that edits touch.

    Args:
        fixes: The edits.

    Returns:
        Each line.
    """
    return frozenset(
        Place(fix.path, line + 1)
        for fix in fixes
        for edit in fix.edits
        for line in range(edit.span.start.line, edit.span.end.line + 1)
    )


def _merged(fixes: tuple[FileEdits, ...]) -> tuple[FileEdits, ...]:
    """Bring each file's edits together.

    Args:
        fixes: The edits, a file possibly more than once.

    Returns:
        One entry for each file, sorted.
    """
    return tuple(
        FileEdits(
            path, tuple(edit for fix in fixes if fix.path == path for edit in fix.edits)
        )
        for path in sorted({fix.path for fix in fixes})
    )


def _left_by_pyrefly(
    settings: Settings, old: Path, new: Path, fixed: frozenset[Place]
) -> _Left:
    """Find the imports that Pyrefly doesn't fix.

    It leaves an import inside a function, and the moved file's own relative
    imports, which mean something else from another folder.

    Args:
        settings: The repo's settings.
        old: The file today.
        new: Where it goes.
        fixed: The lines Pyrefly fixes.

    Returns:
        The edits it left out, and the imports that need a person.
    """
    before, after = module_name(old), module_name(new)
    fixes: list[FileEdits] = []
    mentions: list[Mention] = []
    for path in _python_files_naming(settings, old):
        source = read(path)
        edits: list[TextEdit] = []
        for one in from_imports(source, module_name(path)):
            place = Place(path, one.line)
            if place in fixed:
                continue
            if one.module == before:
                edits.append(one.renamed(after))
            elif path == old and one.is_relative and old.parent != new.parent:
                edits.append(one.renamed(one.module))
            elif one.brings_in(before):
                text = source.splitlines()[one.line - 1]
                mentions.append(Mention(place, text))
        if edits:
            fixes.append(FileEdits(path, tuple(edits)))
    return _Left(tuple(fixes), tuple(mentions))


def _python_files_naming(settings: Settings, module: Path) -> tuple[Path, ...]:
    """The Python files that hold a module's own name, and the module itself.

    Args:
        settings: The repo's settings.
        module: The module's file.

    Returns:
        The files, except those the repo excludes.
    """
    pattern = f"*{PYTHON_SUFFIX}"
    found = _git_grep(settings, "-lz", "-e", module.stem, "--", pattern).split("\0")
    named = {
        settings.root / path
        for path in found
        if path and not settings.is_excluded(path)
    }
    return tuple(sorted(named | {module}))


def _mentions(settings: Settings, module: Path) -> tuple[Mention, ...]:
    """Find lines that name a module by its dotted name or its path.

    Args:
        settings: The repo's settings.
        module: The module's file.

    Returns:
        The lines, except those in files the repo excludes.

    Raises:
        RefactorError: git failed.
    """
    path = module.relative_to(settings.root).as_posix()
    found = _git_grep(settings, "-nz", "-e", module_name(module), "-e", path)
    matches = (_GREP_LINE.match(line) for line in found.split("\n"))
    return tuple(
        Mention(Place(settings.root / match["path"], int(match["line"])), match["text"])
        for match in matches
        if match is not None and not settings.is_excluded(match["path"])
    )


def _git_grep(settings: Settings, *arguments: str) -> str:
    """Search the repo's own files for whole words.

    Args:
        settings: The repo's settings.
        *arguments: The output's form and the words.

    Returns:
        What git printed, empty when nothing matches.

    Raises:
        RefactorError: git failed.
    """
    done = subprocess.run(  # noqa: S603 - our own arguments
        ["git", "grep", "-IwF", "--untracked", *arguments],  # noqa: S607
        cwd=settings.root,
        capture_output=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )
    if done.returncode not in _GREP_EXIT_CODES:
        raise RefactorError(f"git grep failed: {done.stderr.strip()}")
    return done.stdout
