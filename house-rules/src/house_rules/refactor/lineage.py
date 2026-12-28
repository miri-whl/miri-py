"""Why a method nothing calls can still be needed: what its class is built on.

A method that overrides a library's, such as `handle_data`, is called from code
the repo doesn't hold. A method a protocol asks for is called through the
protocol, and the class may never name it.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Final

from house_rules.refactor.mentions import PYTHON_SUFFIX, WordIndex
from house_rules.refactor.names import (
    PROTOCOL,
    Definition,
    Excuse,
    Kind,
    base_names,
    is_protocol,
    members,
    protocol_methods,
)
from house_rules.refactor.server import Pyrefly
from house_rules.refactor.source import NAME_SEPARATOR, read
from house_rules.refactor.wire import (
    AtPosition,
    Below,
    Document,
    Method,
    RefactorError,
    TypeItem,
)

_STUB_SUFFIX: Final[str] = ".pyi"
_STUB_PACKAGE: Final[str] = "__init__.pyi"
#: Bases that are part of the language, which Pyrefly doesn't list as classes.
_SPECIAL_BASES: Final[frozenset[str]] = frozenset(
    {"Generic", "NamedTuple", "TypedDict", PROTOCOL, "object"}
)


@dataclass(frozen=True)
class _Chain:
    """A class and every class it is built on.

    Attributes:
        nodes: Their code, the class itself first.
        libraries: The files outside the repo that define some of them.
    """

    nodes: tuple[ast.ClassDef, ...]
    libraries: frozenset[Path]


class Lineage:
    """Knows what each class is built on."""

    def __init__(
        self, defined: Iterable[Definition], index: WordIndex, server: Pyrefly
    ) -> None:
        """Take what the repo defines.

        Args:
            defined: Every name the scanned files define.
            index: The repo's text, which must have looked for `Protocol`.
            server: Pyrefly, with every file open that defines a name.
        """
        self._classes = {
            (one.path, one.name): one for one in defined if one.kind is Kind.CLASS
        }
        self._index = index
        self._server = server
        self._shapes = self._read_shapes()
        self._chains: dict[Definition, _Chain | None] = {}

    async def excuse(self, one: Definition) -> Excuse | None:
        """Why a method's class may need it.

        Args:
            one: The method, or any other name, which has no such excuse.

        Returns:
            The reason, or None when its class doesn't explain it.
        """
        owner = self._classes.get((one.path, one.name.rpartition(NAME_SEPARATOR)[0]))
        if one.kind is not Kind.METHOD or owner is None:
            return None
        if owner not in self._chains:
            self._chains[owner] = await self._chain(owner)
        chain = self._chains[owner]
        if chain is None:
            return Excuse.UNKNOWN_BASE
        above = next(
            (node for node in chain.nodes[1:] if one.word in members(node)), None
        )
        if above is not None:
            return Excuse.PROTOCOL if is_protocol(above) else Excuse.OVERRIDE
        held = frozenset[str]().union(*map(members, chain.nodes))
        if any(one.word in shape and shape <= held for shape in self._shapes):
            return Excuse.PROTOCOL
        if any(_library_names(path, one.word) for path in chain.libraries):
            return Excuse.LIBRARY
        return None

    async def _chain(self, owner: Definition) -> _Chain | None:
        """A class and every class it is built on.

        Args:
            owner: The class.

        Returns:
            Them all, the class itself first; None when a base can't be found.
        """
        question = AtPosition(Document(owner.path.as_uri()), owner.positions[0])
        answer = await self._server.ask(Method.PREPARE_TREE, question)
        items = [TypeItem.read(one) for one in answer.each()][:1]
        for item in tuple(items):
            above = await self._server.ask(Method.SUPERTYPES, Below(item.sent))
            items += [TypeItem.read(one) for one in above.each()]
        nodes = tuple(_class_at(item) for item in items)
        chain = _Chain(
            nodes=tuple(node for node in nodes if node is not None),
            libraries=frozenset(
                item.place.path
                for item in items
                if item.place.path not in self._index.texts
            ),
        )
        known = _SPECIAL_BASES | {node.name for node in chain.nodes}
        named = (
            base
            for item, node in zip(items, nodes, strict=True)
            if node is not None and item.place.path in self._index.texts
            for base in base_names(node)
        )
        if not items or len(chain.nodes) < len(items) or not known.issuperset(named):
            return None
        return chain

    def _read_shapes(self) -> tuple[frozenset[str], ...]:
        """The methods each protocol in the repo asks for.

        Returns:
            One set for each protocol.
        """
        found: list[frozenset[str]] = []
        for path in self._index.offsets.get(PROTOCOL, {}):
            if path.suffix != PYTHON_SUFFIX:
                continue
            try:
                found += protocol_methods(self._index.texts[path])
            except RefactorError:
                continue
        return tuple(found)


def _class_at(item: TypeItem) -> ast.ClassDef | None:
    """The code of a class Pyrefly names.

    Args:
        item: The class.

    Returns:
        Its code, or None when it isn't where Pyrefly says.
    """
    path: Path = item.place.path
    try:
        module = ast.parse(read(path))
    except (OSError, SyntaxError, ValueError):
        return None
    found = (
        node
        for node in ast.walk(module)
        if isinstance(node, ast.ClassDef) and node.name == item.name
    )
    return min(found, key=lambda node: abs(node.lineno - item.place.line), default=None)


@cache
def _library_names(path: Path, word: str) -> bool:
    """Whether a library's type stubs define a method, beside a base class.

    A library may call a method its base class doesn't list. `runpy` asks any
    import loader for `get_code`, which only a subclass in the same package
    declares.

    Args:
        path: The stub file of the base class.
        word: The method.

    Returns:
        True when the stub, or another in its package, defines the name. A
        library that ships its own code is only read as far as that file.
    """
    files = [path]
    if path.suffix == _STUB_SUFFIX and (path.parent / _STUB_PACKAGE).is_file():
        files = sorted(path.parent.glob(f"*{_STUB_SUFFIX}"))
    written = re.compile(rf"^\s+(?:async\s+)?def\s+{re.escape(word)}\b", re.MULTILINE)
    return any(written.search(read(one)) for one in files)
