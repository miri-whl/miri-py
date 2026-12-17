"""The public surface a wheel's own sources declare.

`MIRI-PY-036` compares `api_index` against the installed package in both
directions, and `MIRI-PY-043` asks whether that index can see the whole
package at all. Both need the same population — what the standard calls
a public definition — so it is walked once here rather than re-derived
in each check. The same reachability question was answered four
different ways in this codebase before `WheelContext` became its single
reader; this module is that lesson applied to the surface.

The walk is a pure function of the artifact. A wheel carries its own
sources, so the population needs no import and no execution, which is
what lets a linter with neither capability still settle coverage
(MIRI-PY-043's long description says so explicitly).

It DETECTS, and never establishes an absence. A file that will not parse
is recorded as unread rather than guessed at, so `definitions` is a
floor and `fully_read` is what a caller must consult before reading a
clean result as proof.
"""

from __future__ import annotations

import ast
import zipfile
from collections.abc import Iterable
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ....constants.metadata import RESERVED_DATA_DIRS

#: Dunders that are callable surface rather than private machinery
#: (Agent Metadata §5.4: "except `__init__` and `__call__`").
PUBLIC_DUNDERS: Final[frozenset[str]] = frozenset({"__init__", "__call__"})

#: The module filename whose definitions belong to the package itself.
PACKAGE_INIT: Final[str] = "__init__.py"

#: Directories the standard requires a package to SHIP rather than to
#: EXPOSE. MIRI-PY-036's own remediation names all four as package data
#: ("declare `examples/`, `docs/`, `templates/`, and `agent-metadata/`
#: as package data"), and `api_index` is the importable surface a
#: consumer resolves names against. A shipped `examples/quickstart.py`
#: defining `main()` is demonstration code, not an interface anyone may
#: import against, and counting it would make every conforming package
#: fail the reverse-direction clause for carrying the examples the
#: standard obliges it to carry.
#: One tuple, read by both halves: the generator skips these and
#: this walk leaves them out, so neither can drift from the other.
RESERVED_DATA: Final[frozenset[str]] = frozenset(RESERVED_DATA_DIRS)

_PRIVATE_PREFIX: Final[str] = "_"
_ALL_NAME: Final[str] = "__all__"
_PY_SUFFIX: Final[str] = ".py"

Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


class PublicDefinition(BaseModel):
    """One public definition the package's own sources carry.

    Attributes:
        name: The bare name, as `api_index` and `members` key it.
        module: The dotted module path relative to the import package,
            empty for the package's own `__init__.py`. `formatting` for
            `greetlib/formatting.py`.
        owner: The enclosing class, empty for a module-level
            definition. A method is reached through its class's
            `key_methods`, never by a top-level key of its own.
        member: The archive member the definition was read from, kept so
            a finding can name a file a reader can open.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    module: str = Field(default="")
    owner: str = Field(default="")
    member: str = Field(default="")

    @property
    def dotted(self) -> str:
        """The qualified name this definition answers to.

        0.8.0 keys `api_index` by dotted qualified name, so a name
        defined in several modules keeps one entry per module. This is
        the key a complete index would carry for it.

        Returns:
            `render`, `formatting.render`, or `client.Client.close`.
        """
        parts = [part for part in (self.module, self.owner, self.name) if part]
        return ".".join(parts)

    @property
    def is_module_level(self) -> bool:
        """Whether the definition sits at a module's top level.

        Returns:
            True for a function or class, False for a method.
        """
        return not self.owner


class PublicSurface(BaseModel):
    """Every public definition a package ships, and what went unread.

    Attributes:
        definitions: The definitions found, in archive-member order.
        unread: Members that would not parse. A non-empty tuple is why
            a caller may not read an absence as proof.
    """

    model_config = ConfigDict(frozen=True)

    definitions: tuple[PublicDefinition, ...] = Field(default=())
    unread: tuple[str, ...] = Field(default=())

    @property
    def fully_read(self) -> bool:
        """Whether every source file in the package parsed.

        Returns:
            True when nothing was skipped, so a clean comparison means
            what it says.
        """
        return not self.unread

    @property
    def shadowed_count(self) -> int:
        """Module-level definitions a bare-name index cannot reach.

        `api_index` keyed by bare name keeps one entry for a name
        defined in several modules; the rest are unreachable through
        it, and nothing in the document records that they exist. Only
        module-level definitions are counted, because a method is
        reached through its class rather than by a key of its own.

        Returns:
            How many definitions are shadowed by a same-named one
            elsewhere in the package.
        """
        seen: dict[str, int] = {}
        for definition in self.definitions:
            if not definition.is_module_level:
                continue
            seen[definition.name] = seen.get(definition.name, 0) + 1
        return sum(count - 1 for count in seen.values() if count > 1)


def _declared_all(tree: ast.Module) -> frozenset[str] | None:
    """The names a module's `__all__` declares, when it declares one.

    §5.4 makes `__all__` govern where present: it is the author stating
    the module's public surface in the language's own terms, and an
    index that ignores it describes something the author did not claim.
    A computed `__all__` (a concatenation, a comprehension) states
    nothing a static read can honour, so it is treated as absent rather
    than as empty — the second would silently empty the population.

    Args:
        tree: The parsed module.

    Returns:
        The declared names, or None when the module declares none this
        walk can read.
    """
    for node in tree.body:
        if not isinstance(node, ast.Assign | ast.AnnAssign):
            continue
        targets = list(node.targets) if isinstance(node, ast.Assign) else [node.target]
        if not any(
            isinstance(target, ast.Name) and target.id == _ALL_NAME
            for target in targets
        ):
            continue
        value = node.value
        if not isinstance(value, ast.List | ast.Tuple):
            return None
        names = {
            element.value
            for element in value.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        }
        if len(names) != len(value.elts):
            return None
        return frozenset(names)
    return None


def _is_public(name: str, declared: frozenset[str] | None) -> bool:
    """Whether one name belongs to the module's public surface.

    Args:
        name: The defined name.
        declared: The module's `__all__`, or None where it has none.

    Returns:
        True when `__all__` names it, or — with no `__all__` — when the
        name does not begin with an underscore.
    """
    if declared is not None:
        return name in declared
    return not name.startswith(_PRIVATE_PREFIX) or name in PUBLIC_DUNDERS


def _methods_of(node: ast.ClassDef, module: str, member: str) -> list[PublicDefinition]:
    """The public methods a class itself defines.

    Inherited methods are out of scope by §5.4: a class entry's
    `key_methods` holds what that class defines, and `resolve` rather
    than the index settles whether an inherited member exists.

    Args:
        node: The class.
        module: Its dotted module path.
        member: The archive member it was read from.

    Returns:
        One definition per public method, in source order.
    """
    found: list[PublicDefinition] = []
    for child in node.body:
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if child.name.startswith(_PRIVATE_PREFIX) and child.name not in PUBLIC_DUNDERS:
            continue
        found.append(
            PublicDefinition(
                name=child.name, module=module, owner=node.name, member=member
            )
        )
    return found


def is_reserved_data(member: str, root: str) -> bool:
    """Whether a member sits in a directory the package ships as data.

    Args:
        member: An archive member path, POSIX-spelled.
        root: The import package prefix (`greetlib/`).

    Returns:
        True when the first segment under the package is one of the
        standard's reserved data directories.
    """
    relative = member[len(root) :]
    head, separator, _ = relative.partition("/")
    return bool(separator) and head in RESERVED_DATA


def module_path(member: str, root: str) -> str:
    """The dotted module path a member installs as.

    Args:
        member: An archive member path, POSIX-spelled.
        root: The import package prefix it sits under (`greetlib/`).

    Returns:
        `formatting` for `greetlib/formatting.py`, and the empty string
        for `greetlib/__init__.py`, whose definitions are the package's
        own.
    """
    relative = member[len(root) :]
    if relative == PACKAGE_INIT:
        return ""
    stem = relative[: -len(_PY_SUFFIX)]
    if stem.endswith(f"/{PACKAGE_INIT[: -len(_PY_SUFFIX)]}"):
        stem = stem[: -len(PACKAGE_INIT) - 1 + len(_PY_SUFFIX)]
    return stem.replace("/", ".")


def of_archive(
    archive: zipfile.ZipFile, members: Iterable[str], root: str
) -> PublicSurface:
    """The public surface a wheel archive's own sources declare.

    The read and the walk are one responsibility and live together, so
    `WheelContext` holds a property rather than a second copy of "which
    members are this package's source".

    Args:
        archive: The open wheel.
        members: Every member path in it.
        root: The import package prefix (`greetlib/`).

    Returns:
        The surface, empty when the package ships no readable source.
    """
    sources: dict[str, str] = {}
    for member in members:
        if not member.endswith(_PY_SUFFIX) or not member.startswith(root):
            continue
        try:
            sources[member] = archive.read(member).decode("utf-8", "replace")
        except (KeyError, OSError):
            continue
    return walk(sources, root)


def walk(sources: dict[str, str], root: str) -> PublicSurface:
    """Every public definition the package's sources declare.

    Args:
        sources: Archive member path to its decoded text, for every
            `.py` file inside the import package.
        root: The import package prefix (`greetlib/`).

    Returns:
        The surface, with the members that would not parse recorded
        rather than guessed at.
    """
    definitions: list[PublicDefinition] = []
    unread: list[str] = []
    for member in sorted(sources):
        if is_reserved_data(member, root):
            continue
        try:
            tree = ast.parse(sources[member])
        except (SyntaxError, ValueError):
            unread.append(member)
            continue
        module = module_path(member, root)
        declared = _declared_all(tree)
        for node in tree.body:
            if not isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            ):
                continue
            if not _is_public(node.name, declared):
                continue
            definitions.append(
                PublicDefinition(name=node.name, module=module, member=member)
            )
            if isinstance(node, ast.ClassDef):
                definitions.extend(_methods_of(node, module, member))
    return PublicSurface(definitions=tuple(definitions), unread=tuple(unread))
