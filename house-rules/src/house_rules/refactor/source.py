"""Reading and rewriting a Python file's text.

Pyrefly fixes most imports of a module that moves. It leaves the module's own
relative imports, and imports inside a function, so `from_imports` finds every
`from ... import ...` with the module it really names.
"""

from __future__ import annotations

import ast
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypeAlias

from house_rules.constants import TEXT_ENCODING
from house_rules.refactor.wire import Position, RefactorError, Span, TextEdit

NAME_SEPARATOR: Final[str] = "/"
MODULE_SEPARATOR: Final[str] = "."
PACKAGE_FILE: Final[str] = "__init__.py"
_UTF16: Final[str] = "utf-16-le"
_UTF16_UNIT: Final[int] = 2
#: An import up to the word `import`: `from ..a.b `.
_FROM: Final[re.Pattern[str]] = re.compile(r"from\s*[\w.]+?\s*(?=\bimport\b)")

DefinitionNode: TypeAlias = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class FromImport:
    """One `from module import names`.

    Attributes:
        module: The module it names, always in full.
        names: What it imports.
        is_relative: Whether it is written with leading dots.
        line: Its line, from 1.
        span: The text before the word `import`; None when it is spread over
            lines.
    """

    module: str
    names: tuple[str, ...]
    is_relative: bool
    line: int
    span: Span | None

    def renamed(self, module: str) -> TextEdit:
        """The edit that makes it name another module, in full.

        Args:
            module: The module's dotted name.

        Returns:
            The edit.

        Raises:
            RefactorError: The import is spread over lines.
        """
        if self.span is None:
            raise RefactorError(f"can't rewrite the import on line {self.line}")
        return TextEdit(self.span, f"from {module} ")

    def brings_in(self, module: str) -> bool:
        """Whether one of the imported names is a module itself.

        Args:
            module: The module's dotted name.

        Returns:
            True for `from a import b` when asked about `a.b`.
        """
        return any(
            f"{self.module}{MODULE_SEPARATOR}{name}" == module for name in self.names
        )


def from_imports(source: str, module: str) -> tuple[FromImport, ...]:
    """Every `from ... import ...` in a file, wherever it stands.

    Args:
        source: The file's text.
        module: Its own dotted name, which relative imports start from.

    Returns:
        The imports.

    Raises:
        RefactorError: The file doesn't parse, or an import reaches above the
            outermost package.
    """
    text = lines(source)
    parents = module.split(MODULE_SEPARATOR)[:-1]
    found: list[FromImport] = []
    for node in ast.walk(parse(source)):
        if not isinstance(node, ast.ImportFrom):
            continue
        base = parents[: len(parents) - node.level + 1] if node.level else []
        if node.level and not base:
            raise RefactorError(f"line {node.lineno} imports from above the package")
        row = node.lineno - 1
        match = _FROM.match(text[row], node.col_offset)
        found.append(
            FromImport(
                module=MODULE_SEPARATOR.join([*base, *filter(None, [node.module])]),
                names=tuple(alias.name for alias in node.names),
                is_relative=node.level > 0,
                line=node.lineno,
                span=match
                and Span(Position(row, match.start()), Position(row, match.end())),
            )
        )
    return tuple(found)


def module_name(path: Path) -> str:
    """The dotted name a file is imported by.

    Args:
        path: A module's file.

    Returns:
        Its name, from the outermost folder that holds an `__init__.py`.
    """
    parts = [path.stem]
    folder = path.parent
    while (folder / PACKAGE_FILE).is_file():
        parts.append(folder.name)
        folder = folder.parent
    return ".".join(reversed(parts))


def position_of(source: str, name_path: str) -> Position:
    """Where a file defines a function, a class or a method.

    Args:
        source: The file's text.
        name_path: `name`, or `Class/method`.

    Returns:
        The place its name starts.

    Raises:
        RefactorError: The file doesn't parse, or defines no such name.
    """
    body = parse(source).body
    found: DefinitionNode | None = None
    for part in name_path.split(NAME_SEPARATOR):
        found = next((one for one in _definitions(body) if one.name == part), None)
        if found is None:
            raise RefactorError(f"the file defines no {name_path}")
        body = found.body
    if found is None:
        raise RefactorError("no name given")
    return position_of_node(found, lines(source))


def position_of_node(node: DefinitionNode, rows: list[str]) -> Position:
    """Where a function's or a class's name starts.

    Args:
        node: The function or class.
        rows: Its file's lines.

    Returns:
        The place.

    Raises:
        RefactorError: The name is not on the line of its `def` or `class`.
    """
    line = rows[node.lineno - 1]
    start = re.search(rf"\b(?:class|def)\s+(?={re.escape(node.name)}\b)", line)
    if start is None:
        raise RefactorError(f"{node.name} is not on the line that defines it")
    return Position(node.lineno - 1, utf16_units(line[: start.end()]))


def column_of(row: str, offset: int) -> int:
    """A column as the protocol counts it, from the one `ast` gives.

    Args:
        row: The line.
        offset: The column in UTF-8 bytes.

    Returns:
        The column in UTF-16 units.
    """
    return utf16_units(row.encode(TEXT_ENCODING)[:offset].decode(TEXT_ENCODING))


def utf16_units(text: str) -> int:
    """How many UTF-16 units a text takes.

    Args:
        text: The text.

    Returns:
        The count.
    """
    return len(text.encode(_UTF16)) // _UTF16_UNIT


def with_edits(source: str, edits: tuple[TextEdit, ...]) -> str:
    """A file's text after its replacements.

    Args:
        source: The text now.
        edits: The replacements, in any order. They never overlap.

    Returns:
        The new text.
    """
    rows = lines(source)

    def offset(place: Position) -> int:
        if place.line >= len(rows):
            return len(source)
        units = rows[place.line].encode(_UTF16)[: place.character * _UTF16_UNIT]
        return sum(map(len, rows[: place.line])) + len(units.decode(_UTF16))

    text = source
    for edit in sorted(edits, key=lambda one: one.span, reverse=True):
        start, end = offset(edit.span.start), offset(edit.span.end)
        text = text[:start] + edit.text + text[end:]
    return text


def read(path: Path) -> str:
    """A file's text with its line endings as they are.

    Args:
        path: The file.

    Returns:
        The text.
    """
    return path.read_bytes().decode(TEXT_ENCODING)


def lines(source: str) -> list[str]:
    """Split text where Python and Pyrefly do, and nowhere else.

    `str.splitlines` also splits at a form feed, which would shift every line
    after it.

    Args:
        source: The text.

    Returns:
        The lines, each with its ending.
    """
    return list(io.StringIO(source, newline=""))


def parse(source: str) -> ast.Module:
    """Parse a file.

    Args:
        source: Its text.

    Returns:
        The module.

    Raises:
        RefactorError: It isn't valid Python.
    """
    try:
        return ast.parse(source)
    except SyntaxError as error:
        raise RefactorError(f"the file doesn't parse: {error}") from error


def _definitions(body: list[ast.stmt]) -> list[DefinitionNode]:
    """The functions and classes a block defines directly.

    Args:
        body: The block.

    Returns:
        Its definitions, in order.
    """
    return [node for node in body if isinstance(node, DefinitionNode)]


def first_definition(source: str) -> str:
    """A name the file defines, to tell when the index holds the file.

    Args:
        source: The file's text.

    Returns:
        Its first function or class.

    Raises:
        RefactorError: It defines neither.
    """
    found = _definitions(parse(source).body)
    if not found:
        raise RefactorError("the file defines no function or class to look for")
    return found[0].name


def last_name(name_path: str) -> str:
    """The name itself, without the class it belongs to.

    Args:
        name_path: `name`, or `Class/method`.

    Returns:
        The part after the last separator.
    """
    return name_path.rsplit(NAME_SEPARATOR, maxsplit=1)[-1]
