"""A signature declares the type parameters it goes on to use.

`class Box[T: int]` was published as `Box(item: T)`, and
`def first[T](items: list[T]) -> T` as `first(items: list[T]) -> T`, so a
reader met a `T` that nothing introduced. The schema defines `signature`
as the call signature "as it appears in source", and the source says
`[T: int]`.

The generator and the consumer each render signatures from the same
source, so both are held to one text here. A wheel built before this
change publishes the shorter text, and that alone is not a dispute.

The syntax is Python 3.12's. An older interpreter can't parse a module
that uses it, so the cases that need such a module are skipped there.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Final

import pytest

from miri_framework.mcp.signatures import (
    declared_type_parameters,
    signatures_agree,
    without_type_parameters,
)
from miri_framework.mcp.source import _SCANS, _scan_source
from miri_py.features.generate.engine.api_index import ApiIndexEntry
from miri_py.features.generate.engine.generation.entries import ApiEntryBuilder
from miri_py.features.generate.engine.parsers.analysis.definitions import (
    analyze_class,
    analyze_function,
)

MODULE: Final[str] = "shapes.py"

SOURCE: Final[str] = """
from dataclasses import dataclass


class Box[T: int]:
    def __init__(self, item: T) -> None:
        self.item = item


class Either[T: (int, str)]:
    def __init__(self, item: T, *, strict: bool = False) -> None:
        self.item = item


class Empty[T]:
    pass


@dataclass
class Pair[A, B]:
    left: A
    right: B


class IntBox(Box[int]):
    pass


class Renamed[S: (int, bool)](Either[S]):
    pass


class Plain:
    def __init__(self, item: int) -> None:
        self.item = item


def first[T](items: list[T]) -> T:
    return items[0]


async def call[**P, *Ts, R](run: R) -> R:
    return run


def plain(item: int) -> int:
    return item
"""

#: Each definition, and the one text both halves give for it.
EXPECTED: Final[dict[str, str]] = {
    "Box": "Box[T: int](item: T)",
    "Either": "Either[T: (int, str)](item: T, *, strict: bool = False)",
    "Empty": "Empty[T]()",
    "Pair": "Pair[A, B](left: A, right: B)",
    # A subclass has the type parameters it declares, never its base's.
    "IntBox": "IntBox(item: T)",
    "Renamed": "Renamed[S: (int, bool)](item: T, *, strict: bool = False)",
    "Plain": "Plain(item: int)",
    "first": "first[T](items: list[T]) -> T",
    "call": "call[**P, *Ts, R](run: R) -> R",
    "plain": "plain(item: int) -> int",
}

needs_the_syntax = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="type parameter syntax is Python 3.12's"
)


def _package(root: Path) -> Path:
    """A package whose one module holds `SOURCE`.

    Args:
        root: Where to build it.

    Returns:
        The package's directory.
    """
    package = root / "shapes_pkg"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / MODULE).write_text(SOURCE)
    _SCANS.clear()
    return package


def _entry(package: Path, name: str) -> ApiIndexEntry:
    """The index entry the generator builds for one definition.

    Args:
        package: The package's directory.
        name: The definition.

    Returns:
        Its entry.
    """
    builder = ApiEntryBuilder(package_dir=package)
    node = next(
        statement
        for statement in ast.parse(SOURCE).body
        if isinstance(statement, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and statement.name == name
    )
    if isinstance(node, ast.ClassDef):
        return builder.build_class(name, analyze_class(node), package / MODULE, False)
    return builder.build_function(name, analyze_function(node), package / MODULE, False)


@pytest.mark.unit
@needs_the_syntax
class TestBothHalvesDeclareThem:
    """The generator and the consumer give one text, type parameters in it."""

    @pytest.mark.parametrize(("name", "expected"), EXPECTED.items())
    def test_the_generator_publishes_them(
        self, name: str, expected: str, tmp_path: Path
    ) -> None:
        """What `miri generate` writes to the index.

        Args:
            name: The definition.
            expected: Its signature.
            tmp_path: Pytest's temporary directory.
        """
        assert _entry(_package(tmp_path), name).signature == expected

    @pytest.mark.parametrize(("name", "expected"), EXPECTED.items())
    def test_the_consumer_reads_them(
        self, name: str, expected: str, tmp_path: Path
    ) -> None:
        """What `miri consume` settles from the installed source.

        Args:
            name: The definition.
            expected: Its signature.
            tmp_path: Pytest's temporary directory.
        """
        scan = _scan_source(_package(tmp_path))

        assert scan.resolve(name, MODULE).known_signature() == expected

    def test_a_method_declares_its_own(self) -> None:
        """A generic method's analysis carries what the method declares."""
        node = ast.parse("class A:\n    def to[R](self, kind: R) -> R: ...").body[0]
        assert isinstance(node, ast.ClassDef)

        assert analyze_class(node).methods["to"].type_parameters == ["R"]


@pytest.mark.unit
class TestAnInterpreterWithoutThem:
    """Python 3.11's nodes have no `type_params` at all."""

    def test_a_node_without_the_field_declares_none(self) -> None:
        """The field is missing, which is not an error."""
        node = ast.parse("class A: ...").body[0]
        assert isinstance(node, ast.ClassDef)
        if hasattr(node, "type_params"):
            del node.type_params

        assert declared_type_parameters(node) == []


@pytest.mark.unit
class TestComparingWithAnOlderWheel:
    """An index written before this names no type parameters."""

    @pytest.mark.parametrize(
        ("signature", "expected"),
        [
            ("Box[T: int](item: T)", "Box(item: T)"),
            ("Either[T: (int, str)](item: T)", "Either(item: T)"),
            ("Deep[T: dict[str, list[int]]](item: T)", "Deep(item: T)"),
            ("Odd[T: Literal[']', '(']](item: T)", "Odd(item: T)"),
            ("first(items: list[T]) -> T", "first(items: list[T]) -> T"),
            ("Broken[T(item: T)", "Broken[T(item: T)"),
            ("LIMIT", "LIMIT"),
        ],
    )
    def test_the_list_comes_off_whole(self, signature: str, expected: str) -> None:
        """Only the list after the name goes, brackets inside it included.

        Args:
            signature: The full text.
            expected: It without the list.
        """
        assert without_type_parameters(signature) == expected

    def test_a_missing_list_is_not_a_dispute(self) -> None:
        """The older wheel's text describes the same call."""
        assert signatures_agree("Box(item: T)", "Box[T: int](item: T)")

    def test_two_different_lists_are(self) -> None:
        """Where both sides name them, they have to match."""
        assert not signatures_agree("Box[T: str](item: T)", "Box[T: int](item: T)")

    def test_different_parameters_still_are(self) -> None:
        """Leaving the list out doesn't hide a different call."""
        assert not signatures_agree("Box(other: T)", "Box[T: int](item: T)")
