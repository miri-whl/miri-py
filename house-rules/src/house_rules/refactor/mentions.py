"""Where a repo's files write a name, in code and as text.

`WordIndex` reads every file git lists once and keeps where each wanted word
stands. `CodeFile` sorts the places in one Python file: an identifier in the
code, an entry in `__all__`, a word in a comment or a docstring, or a string
that may name code, such as a patched test path.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from itertools import accumulate
from pathlib import Path
from typing import Final

from house_rules.config import Settings
from house_rules.constants import PYTHON_SUFFIX, TEXT_ENCODING
from house_rules.refactor.git import repo_files
from house_rules.refactor.names import is_test
from house_rules.refactor.source import MODULE_SEPARATOR, lines, utf16_units
from house_rules.refactor.wire import Position, Spot

_WORD: Final[re.Pattern[str]] = re.compile(r"[^\W\d]\w*")
_EXPORTS: Final[str] = "__all__"
#: Files people read. A name in one is not a use of it.
_PROSE_SUFFIXES: Final[frozenset[str]] = frozenset(
    {".adoc", ".md", ".mdc", ".mdx", ".rst", ".txt"}
)
_NUL: Final[bytes] = b"\0"


class Form(IntEnum):
    """How a place writes a name, the likeliest use first.

    `EXCLUDED` is any place in a file the repo's settings exclude, such as a
    folder of old code.
    """

    CODE = 0
    BINDING = 1
    EXPORT = 2
    PROSE = 3
    EXCLUDED = 4


@dataclass(frozen=True, order=True)
class Mention:
    """One place that writes a name.

    Attributes:
        form: How it is written there.
        spot: The place.
    """

    form: Form
    spot: Spot


@dataclass(frozen=True)
class WordPlace:
    """One place in a file that writes a word.

    Attributes:
        offset: Where it starts in the file's text.
        spot: The same place, by file and line.
    """

    offset: int
    spot: Spot


@dataclass(frozen=True)
class Stretch:
    """A piece of one file.

    Attributes:
        start: Where it starts.
        end: The place after it.
    """

    start: Position
    end: Position

    @classmethod
    def from_token(cls, rows: list[str], token: tokenize.TokenInfo) -> Stretch:
        """The piece a token covers.

        Args:
            rows: The file's lines.
            token: The token.

        Returns:
            The piece.
        """
        return cls(_place(rows, *token.start), _place(rows, *token.end))

    def holds(self, place: Position) -> bool:
        """Whether a place lies inside.

        Args:
            place: The place.

        Returns:
            True from the start up to, and not including, the end.
        """
        return self.start <= place < self.end


@dataclass(frozen=True)
class ImportedName:
    """One name in an import statement.

    Attributes:
        rows: The statement's lines, from 0.
        name: What it imports.
        bound: The name the file then knows it by.
        package: The top package it comes from; empty for a relative import.
        used: Whether the file writes that name anywhere else.
    """

    rows: range
    name: str
    bound: str
    package: str
    used: bool

    @property
    def is_used_under_another_name(self) -> bool:
        """Whether its uses are written differently, which hides them.

        Returns:
            True for `import a as b` in a file that goes on to use `b`.
        """
        return self.used and self.bound != self.name

    def brings_in(self, word: str, row: int) -> bool:
        """Whether the statement on a line imports a name.

        Args:
            word: The name.
            row: The line, from 0.

        Returns:
            True when it does.
        """
        return row in self.rows and self.name == word

    def is_use_of(self, word: str, package: str) -> bool:
        """Whether the file imports a name from a package and goes on to use it.

        Args:
            word: The name.
            package: The top package that defines it.

        Returns:
            True when it does; a relative import can only mean its own package.
        """
        return self.name == word and self.used and self.package in ("", package)


@dataclass(frozen=True)
class CodeFile:
    """What the places in one Python file are.

    Attributes:
        identifiers: Where a name stands in the code itself.
        strings: The strings on one line with no space in them; each may name
            code.
        exports: The lines of `__all__`, from 0.
        imports: The names it imports.
    """

    identifiers: frozenset[Position] = frozenset()
    strings: tuple[Stretch, ...] = ()
    exports: frozenset[int] = frozenset()
    imports: tuple[ImportedName, ...] = ()

    @classmethod
    def read(cls, source: str) -> CodeFile:
        """Sort a file's names.

        Args:
            source: Its text.

        Returns:
            The places; none when Python can't read the file.
        """
        try:
            tokens = tuple(tokenize.generate_tokens(io.StringIO(source).readline))
            module = ast.parse(source)
        except (SyntaxError, tokenize.TokenError, ValueError):
            return cls()
        rows = lines(source)
        names = [one for one in tokens if one.type == tokenize.NAME]
        strings = [one for one in tokens if one.type == tokenize.STRING]
        return cls(
            identifiers=frozenset(_place(rows, *one.start) for one in names),
            strings=tuple(
                Stretch.from_token(rows, one)
                for one in strings
                if not re.search(r"\s", one.string)
            ),
            exports=frozenset(_export_rows(module)),
            imports=tuple(_imports(module, names)),
        )

    def form_of(self, place: Position) -> Form:
        """How a place writes its name.

        Args:
            place: Where the name starts.

        Returns:
            The form.
        """
        if place in self.identifiers:
            return Form.CODE
        if place.line in self.exports:
            return Form.EXPORT
        if any(one.holds(place) for one in self.strings):
            return Form.BINDING
        return Form.PROSE

    def imported(self, place: Position, word: str) -> ImportedName | None:
        """The import a place belongs to.

        Args:
            place: Where a name starts.
            word: The name.

        Returns:
            The import that brings it in, or None anywhere else.
        """
        return next(
            (one for one in self.imports if one.brings_in(word, place.line)), None
        )


@dataclass
class WordIndex:
    """Every place the repo's files write one of some words.

    Attributes:
        texts: The files read as text, each with its content.
        offsets: For each word, its files and where in each it starts.
        excluded: The files the repo's settings exclude.
        tests: The files that hold tests.
    """

    texts: Mapping[Path, str]
    offsets: Mapping[str, Mapping[Path, tuple[int, ...]]]
    excluded: frozenset[Path]
    tests: frozenset[Path]
    _code: dict[Path, CodeFile] = field(default_factory=dict)
    _begins: dict[Path, list[int]] = field(default_factory=dict)

    @classmethod
    def build(cls, settings: Settings, words: Iterable[str]) -> WordIndex:
        """Read the repo.

        Args:
            settings: The repo's settings, for its root.
            words: The words to look for.

        Returns:
            The index, of every file git doesn't ignore.

        Raises:
            RefactorError: git failed.
        """
        wanted = frozenset(words)
        texts: dict[Path, str] = {}
        found: dict[str, dict[Path, list[int]]] = defaultdict(lambda: defaultdict(list))
        for path in repo_files(settings):
            body = path.read_bytes()
            if _NUL in body:
                continue
            texts[path] = text = body.decode(TEXT_ENCODING, errors="replace")
            for match in _WORD.finditer(text):
                if match[0] in wanted:
                    found[match[0]][path].append(match.start())
        offsets = {
            word: {path: tuple(starts) for path, starts in places.items()}
            for word, places in found.items()
        }
        inside = {path: path.relative_to(settings.root) for path in texts}
        return cls(
            texts,
            offsets,
            excluded=frozenset(
                path for path in texts if settings.is_excluded(inside[path].as_posix())
            ),
            tests=frozenset(
                path for path, text in texts.items() if is_test(inside[path], text)
            ),
        )

    def count(self, word: str) -> int:
        """How often the repo writes a word.

        Args:
            word: The word.

        Returns:
            The number of places.
        """
        return sum(map(len, self.offsets.get(word, {}).values()))

    def mentions(self, word: str) -> tuple[Mention, ...]:
        """Every place that writes a word.

        Args:
            word: The word.

        Returns:
            The places, the likeliest uses first.
        """
        return tuple(
            sorted(
                Mention(self.form_of(place.spot), place.spot)
                for path in self.offsets.get(word, {})
                for place in self.placed(path, word)
            )
        )

    def code(self, path: Path) -> CodeFile:
        """What the places in a Python file are.

        Args:
            path: The file.

        Returns:
            Its places, read once.
        """
        if path not in self._code:
            self._code[path] = CodeFile.read(self.texts.get(path, ""))
        return self._code[path]

    def form_of(self, spot: Spot) -> Form:
        """How one place writes a name.

        Args:
            spot: The place.

        Returns:
            The form.
        """
        if spot.path in self.excluded:
            return Form.EXCLUDED
        if spot.path.suffix == PYTHON_SUFFIX:
            return self.code(spot.path).form_of(spot.position)
        return Form.PROSE if spot.path.suffix in _PROSE_SUFFIXES else Form.BINDING

    def has_read(self, path: Path) -> bool:
        """Whether a file is one of the repo's.

        Args:
            path: The file.

        Returns:
            False for a library's file.
        """
        return path in self.texts

    def is_in_tests(self, spot: Spot) -> bool:
        """Whether a place is in a test file.

        Args:
            spot: The place.

        Returns:
            True when it is.
        """
        return spot.path in self.tests

    def is_live_code(self, path: Path) -> bool:
        """Whether a file is Python that counts as a use.

        Args:
            path: The file.

        Returns:
            False for a test, and for a file the settings exclude.
        """
        is_left_out = path in self.tests or path in self.excluded
        return path.suffix == PYTHON_SUFFIX and not is_left_out

    def placed(self, path: Path, word: str) -> tuple[WordPlace, ...]:
        """Where one file writes a word.

        Args:
            path: The file.
            word: The word.

        Returns:
            Each place.
        """
        starts = self.offsets.get(word, {}).get(path, ())
        begins = self._begins_of(path)
        text = self.texts[path]
        rows = [bisect_right(begins, start) - 1 for start in starts]
        return tuple(
            WordPlace(
                start,
                Spot(path, Position(row, utf16_units(text[begins[row] : start]))),
            )
            for start, row in zip(starts, rows, strict=True)
        )

    def _begins_of(self, path: Path) -> list[int]:
        """Where each line of a file begins.

        Args:
            path: The file.

        Returns:
            The offsets, worked out once.
        """
        if path not in self._begins:
            sizes = map(len, lines(self.texts[path]))
            self._begins[path] = list(accumulate(sizes, initial=0))
        return self._begins[path]


def _place(rows: list[str], row: int, column: int) -> Position:
    """A token's place as the protocol counts it.

    Args:
        rows: The file's lines.
        row: Its line, from 1.
        column: Its column, from 0.

    Returns:
        The place.
    """
    before = rows[row - 1][:column] if row <= len(rows) else ""
    return Position(row - 1, utf16_units(before))


def _export_rows(module: ast.Module) -> Iterable[int]:
    """The lines that `__all__` is written on.

    Args:
        module: The file.

    Yields:
        Each line, from 0.
    """
    for node in module.body:
        if not isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if any(isinstance(one, ast.Name) and one.id == _EXPORTS for one in targets):
            yield from range(node.lineno - 1, node.end_lineno or node.lineno)


def _imports(
    code: ast.Module, names: list[tokenize.TokenInfo]
) -> Iterable[ImportedName]:
    """The names a file imports.

    Args:
        code: The file.
        names: Its name tokens.

    Yields:
        One entry for each name, wherever the import stands.
    """
    rows_of: dict[str, set[int]] = defaultdict(set)
    for token in names:
        rows_of[token.string].add(token.start[0] - 1)
    for node in ast.walk(code):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        rows = range(node.lineno - 1, node.end_lineno or node.lineno)
        relative = isinstance(node, ast.ImportFrom) and node.level > 0
        module = node.module if isinstance(node, ast.ImportFrom) else None
        for alias in node.names:
            bound = alias.asname or alias.name
            used = any(row not in rows for row in rows_of[bound])
            package = (module or alias.name).partition(MODULE_SEPARATOR)[0]
            yield ImportedName(
                rows, alias.name, bound, "" if relative else package, used
            )
