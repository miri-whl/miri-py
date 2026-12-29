"""The names a file defines, and why some are never called unused.

`definitions` reads one file with `ast`: its functions, classes, methods and
module constants. A name that something outside the code calls, such as a
dunder method or a decorated function, carries an `Excuse`, and the scan in
`unused` leaves it alone.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePath
from typing import Final, TypeAlias

from house_rules.refactor.source import (
    MODULE_SEPARATOR,
    NAME_SEPARATOR,
    column_of,
    last_name,
    lines,
    parse,
    position_of_node,
)
from house_rules.refactor.wire import Landmark, Position, Spot

_Function: TypeAlias = ast.FunctionDef | ast.AsyncFunctionDef
_Block: TypeAlias = ast.If | ast.Try | ast.TryStar | ast.With

_PRIVATE: Final[str] = "_"
_CALL: Final[str] = "("
_DUNDER: Final[re.Pattern[str]] = re.compile(r"__\w+__")
_CONSTANT: Final[re.Pattern[str]] = re.compile(r"_*[A-Z][A-Z0-9_]*")
#: Methods a visitor's base class calls by building their names.
_VISITOR_PREFIXES: Final[tuple[str, ...]] = ("visit_", "leave_", "depart_")
#: What pytest calls by name: its hooks anywhere, the rest in test files.
_PYTEST_HOOK: Final[str] = "pytest_"
_TEST_PREFIXES: Final[tuple[str, ...]] = ("test", "Test", "setup_", "teardown_")
_TEST_FOLDERS: Final[frozenset[str]] = frozenset({"test", "tests"})
_TEST_FILES: Final[tuple[str, ...]] = ("test_*.py", "*_test.py")
_CONFTEST: Final[str] = "conftest.py"
_DEFINES_A_TEST: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?:(?:async\s+)?def\s+test|class\s+Test)", re.MULTILINE
)
PROTOCOL: Final[str] = "Protocol"
#: Decorators that hand a function to no one. Any other may register it.
_PLAIN_DECORATORS: Final[frozenset[str]] = frozenset(
    {
        "abstractmethod",
        "asynccontextmanager",
        "cache",
        "cached_property",
        "classmethod",
        "contextmanager",
        "dataclass",
        "final",
        "lru_cache",
        "overload",
        "override",
        "property",
        "runtime_checkable",
        "singledispatch",
        "singledispatchmethod",
        "staticmethod",
        "total_ordering",
        "unique",
        "wraps",
    }
)
#: The rest of a property: `@name.setter`.
_PROPERTY_PARTS: Final[frozenset[str]] = frozenset({"setter", "getter", "deleter"})


class Kind(StrEnum):
    """What a name stands for."""

    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    CONSTANT = "constant"


class Excuse(StrEnum):
    """Why a name isn't judged, though nothing here may use it."""

    DUNDER = "dunder"
    DECORATED = "decorated"
    VISITOR = "visitor"
    TEST = "test"
    PROTOCOL = "protocol"
    OVERRIDE = "override"
    LIBRARY = "library"
    UNKNOWN_BASE = "unknown-base"


@dataclass(frozen=True)
class Definition:
    """A name one file defines.

    A name written twice, as a property's getter and setter are, is one
    definition with two places.

    Attributes:
        path: The file.
        name: The name, or `Class/method`.
        kind: What it stands for.
        positions: Where each writing of the name starts.
        extents: The lines each one spans, from 1, decorators included.
        excuse: Why it isn't judged, or None when it is.
    """

    path: Path
    name: str
    kind: Kind
    positions: tuple[Position, ...]
    extents: tuple[range, ...]
    excuse: Excuse | None = None

    @property
    def word(self) -> str:
        """The name as other code writes it.

        Returns:
            The name without its class.
        """
        return last_name(self.name)

    @property
    def line(self) -> int:
        """The line that defines it.

        Returns:
            The line, from 1.
        """
        return self.positions[0].line + 1

    @property
    def class_name(self) -> str:
        """The class it is written in.

        Returns:
            The class's name; empty for a name that stands on its own.
        """
        return self.name.rpartition(NAME_SEPARATOR)[0]

    @property
    def is_judged(self) -> bool:
        """Whether the scan has to conclude something about it.

        Returns:
            False for a name with an excuse.
        """
        return self.excuse is None

    @property
    def is_class(self) -> bool:
        """Whether it is a class.

        Returns:
            True when it is.
        """
        return self.kind is Kind.CLASS

    @property
    def is_method(self) -> bool:
        """Whether it is a method.

        Returns:
            True when it is, for a property too.
        """
        return self.kind is Kind.METHOD

    @property
    def is_constant(self) -> bool:
        """Whether it is a constant.

        Returns:
            True when it is.
        """
        return self.kind is Kind.CONSTANT

    def owns(self, other: Definition) -> bool:
        """Whether it is a class that another definition is written in.

        Args:
            other: The other definition.

        Returns:
            True for its methods, and for what a class inside it holds.
        """
        if not self.is_class or other.path != self.path:
            return False
        return other.name.startswith(f"{self.name}{NAME_SEPARATOR}")

    def is_only_defined(self, places: int) -> bool:
        """Whether nothing but the definition itself writes the name.

        Args:
            places: How many places in the repo write it.

        Returns:
            True when they are all its own.
        """
        return places == len(self.positions)

    @property
    def landmark(self) -> Landmark:
        """The name as Pyrefly's finished index must hold it.

        Returns:
            The file and the name.
        """
        return Landmark(self.path, self.word)

    @property
    def is_private(self) -> bool:
        """Whether an underscore marks it, or a class it belongs to, as private.

        Returns:
            True when one of its names starts with `_`.
        """
        return any(
            part.startswith(_PRIVATE) for part in self.name.split(NAME_SEPARATOR)
        )

    def holds(self, spot: Spot) -> bool:
        """Whether a place lies inside the definition itself.

        Args:
            spot: The place.

        Returns:
            True for a line of its own body, where a use is only recursion.
        """
        inside = any(spot.line in extent for extent in self.extents)
        return spot.path == self.path and inside

    def is_used_by(self, text: str, end: int) -> bool:
        """Whether a place that writes the name uses it.

        Args:
            text: The file's text.
            end: Where the name ends in it.

        Returns:
            True for any name but a function that isn't called there: a local
            variable often has a function's name.
        """
        return self.kind is not Kind.FUNCTION or text.startswith(_CALL, end)

    def joined(self, other: Definition) -> Definition:
        """This definition and a second writing of the same name.

        Args:
            other: The second one.

        Returns:
            One definition, excused when either is.
        """
        return Definition(
            self.path,
            self.name,
            self.kind,
            (*self.positions, *other.positions),
            (*self.extents, *other.extents),
            self.excuse or other.excuse,
        )


class Classes:
    """The classes some files define, each found by its file and name."""

    def __init__(self, defined: Iterable[Definition]) -> None:
        """Keep the classes.

        Args:
            defined: Every name the files define.
        """
        self._found = {(one.path, one.name): one for one in defined if one.is_class}

    def owner_of(self, one: Definition) -> Definition | None:
        """The class a method is written in.

        Args:
            one: The method.

        Returns:
            Its class, or None for a name that isn't a method.
        """
        if not one.is_method:
            return None
        return self._found.get((one.path, one.class_name))


def is_test(path: PurePath, source: str) -> bool:
    """Whether a file holds tests.

    A name such as `test_coverage.py` isn't enough outside a `tests` folder: a
    package can have a module about tests.

    Args:
        path: The file, relative to the repo's root.
        source: Its text.

    Returns:
        True inside a `tests` folder, for `conftest.py`, and for a file named
        as a test that defines one.
    """
    if not _TEST_FOLDERS.isdisjoint(path.parts[:-1]) or path.name == _CONFTEST:
        return True
    named = any(path.match(pattern) for pattern in _TEST_FILES)
    return named and _DEFINES_A_TEST.search(source) is not None


def definitions(path: Path, source: str, in_tests: bool) -> tuple[Definition, ...]:
    """The functions, classes, methods and module constants of a file.

    A function inside a function is part of the outer one, and so isn't listed.

    Args:
        path: The file.
        source: Its text.
        in_tests: Whether it holds tests.

    Returns:
        Each name once, in the order they are written.

    Raises:
        RefactorError: The file doesn't parse.
    """
    found: dict[str, Definition] = {}
    module = parse(source)
    for one in _Reader(path, lines(source), in_tests).read(module.body):
        known = found.get(one.name)
        found[one.name] = known.joined(one) if known else one
    return tuple(found.values())


@dataclass(frozen=True)
class _Reader:
    """Reads one file's definitions."""

    path: Path
    rows: list[str]
    in_tests: bool

    def read(
        self,
        body: Iterable[ast.stmt],
        owner: ast.ClassDef | None = None,
        outer: str = "",
    ) -> Iterator[Definition]:
        """The definitions of a block, and of the classes in it.

        Args:
            body: The block.
            owner: The class it is the body of, or None.
            outer: The names around it, each ending with the separator.

        Yields:
            Each definition.
        """
        for node in _statements(body):
            if isinstance(node, ast.ClassDef):
                yield self._definition(node, Kind.CLASS, owner, outer)
                yield from self.read(
                    node.body, node, f"{outer}{node.name}{NAME_SEPARATOR}"
                )
            elif isinstance(node, _Function):
                kind = Kind.FUNCTION if owner is None else Kind.METHOD
                yield self._definition(node, kind, owner, outer)
            elif owner is None:
                yield from self._constants(node)

    def _definition(
        self,
        node: ast.ClassDef | _Function,
        kind: Kind,
        owner: ast.ClassDef | None,
        outer: str,
    ) -> Definition:
        """One function, method or class.

        Args:
            node: Where it is written.
            kind: Which of them it is.
            owner: The class it is in, or None.
            outer: The names around it.

        Returns:
            The definition.
        """
        first = min([node.lineno, *(one.lineno for one in node.decorator_list)])
        return Definition(
            self.path,
            f"{outer}{node.name}",
            kind,
            (position_of_node(node, self.rows),),
            (range(first, (node.end_lineno or node.lineno) + 1),),
            self._excuse(node, owner),
        )

    def _constants(self, node: ast.stmt) -> Iterator[Definition]:
        """The constants a module's statement sets.

        Args:
            node: The statement.

        Yields:
            A definition for each name in capitals.
        """
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        for target in targets:
            if not isinstance(target, ast.Name) or not _CONSTANT.fullmatch(target.id):
                continue
            row = target.lineno - 1
            place = Position(row, column_of(self.rows[row], target.col_offset))
            extent = range(node.lineno, (node.end_lineno or node.lineno) + 1)
            yield Definition(
                self.path, target.id, Kind.CONSTANT, (place,), (extent,), None
            )

    def _excuse(
        self, node: ast.ClassDef | _Function, owner: ast.ClassDef | None
    ) -> Excuse | None:
        """Why a function, method or class isn't judged, as far as its file shows.

        Args:
            node: Where it is written.
            owner: The class it is in, or None.

        Returns:
            The first reason that applies, or None.
        """
        name = node.name
        if _DUNDER.fullmatch(name):
            return Excuse.DUNDER
        if name.startswith(_PYTEST_HOOK):
            return Excuse.TEST
        if self.in_tests and name.startswith(_TEST_PREFIXES):
            return Excuse.TEST
        if owner is not None and name.startswith(_VISITOR_PREFIXES):
            return Excuse.VISITOR
        if owner is not None and is_protocol(owner):
            return Excuse.PROTOCOL
        if not all(map(_is_plain, node.decorator_list)):
            return Excuse.DECORATED
        return None


def _statements(body: Iterable[ast.stmt]) -> Iterator[ast.stmt]:
    """A block's statements, with those under an `if`, `try` or `with`.

    Args:
        body: The block.

    Yields:
        Each statement that isn't such a block itself.
    """
    for node in body:
        if not isinstance(node, _Block):
            yield node
            continue
        yield from _statements(node.body)
        if isinstance(node, ast.With):
            continue
        yield from _statements(node.orelse)
        if isinstance(node, ast.If):
            continue
        yield from _statements(node.finalbody)
        for handler in node.handlers:
            yield from _statements(handler.body)


def _is_plain(decorator: ast.expr) -> bool:
    """Whether a decorator hands the function to no one.

    Args:
        decorator: The decorator, called or not.

    Returns:
        True for the standard library's own, such as `property`.
    """
    name = dotted(decorator.func if isinstance(decorator, ast.Call) else decorator)
    if name is None:
        return False
    part = name.rpartition(MODULE_SEPARATOR)[-1]
    return part in _PLAIN_DECORATORS or (part != name and part in _PROPERTY_PARTS)


def dotted(node: ast.expr) -> str | None:
    """An expression's dotted name.

    Args:
        node: The expression.

    Returns:
        `a.b` for a name or an attribute of one, None for anything else.
    """
    if isinstance(node, ast.Name):
        return node.id
    if not isinstance(node, ast.Attribute):
        return None
    before = dotted(node.value)
    return before and f"{before}{MODULE_SEPARATOR}{node.attr}"


def base_names(node: ast.ClassDef) -> tuple[str | None, ...]:
    """The classes a class says it is built on, without their modules.

    Args:
        node: The class.

    Returns:
        Each base's own name; None for one that isn't a plain name.
    """
    bases = (
        base.value if isinstance(base, ast.Subscript) else base for base in node.bases
    )
    names = (dotted(base) for base in bases)
    return tuple(name and name.rpartition(MODULE_SEPARATOR)[-1] for name in names)


def is_protocol(node: ast.ClassDef) -> bool:
    """Whether a class is a protocol: a list of members others must have.

    Args:
        node: The class.

    Returns:
        True when `Protocol` is one of its bases.
    """
    return PROTOCOL in base_names(node)


def members(node: ast.ClassDef) -> frozenset[str]:
    """The names a class's own body sets.

    Args:
        node: The class.

    Returns:
        Its methods, nested classes and class attributes.
    """
    found: set[str] = set()
    for one in _statements(node.body):
        if isinstance(one, _Function | ast.ClassDef):
            found.add(one.name)
        elif isinstance(one, ast.Assign):
            found |= {name.id for name in one.targets if isinstance(name, ast.Name)}
        elif isinstance(one, ast.AnnAssign) and isinstance(one.target, ast.Name):
            found.add(one.target.id)
    return frozenset(found)


def protocol_methods(source: str) -> tuple[frozenset[str], ...]:
    """The methods each protocol in a file asks for.

    Args:
        source: The file's text.

    Returns:
        One set for each protocol that has methods.

    Raises:
        RefactorError: The file doesn't parse.
    """
    asked = (
        frozenset(
            one.name for one in _statements(node.body) if isinstance(one, _Function)
        )
        for node in ast.walk(parse(source))
        if isinstance(node, ast.ClassDef) and is_protocol(node)
    )
    return tuple(methods for methods in asked if methods)
