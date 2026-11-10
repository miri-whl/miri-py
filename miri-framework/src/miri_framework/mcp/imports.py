"""Reading a module's import statements.

Split out of `construction.py` for the 700-line cap, along the seam
that was already there: the rest of that module reads definitions, and
this reads the lines above them.

Imports answer two questions nothing else can. What a name was called
at its source, which is how `@_attrs_define` is recognised as attrs;
and which module a name came from, which is how two classes sharing a
bare name are told apart.

Scope is the hard part, and getting it wrong was reported as AA1. A
`class` statement sees the binding that RAN, which is not the same as
the binding written last in the file: a name bound inside a function,
or in the branch of a `try` that did not execute, binds nothing at
module level. Reading every `Import` node in the tree counted all of
them, and the reporter noted that this module already knew better in
one half of itself, since `import_aliases` read assignments from
`tree.body` while reading imports from a full walk.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field
from typing import Final, NamedTuple

#: The key `import_sources` files star imports under. Not a legal
#: identifier, so it cannot collide with a name a module binds.
STAR_IMPORT: Final[str] = "*"

#: How many assignments deep an alias chain is followed. `A = Base`
#: then `B = A` is ordinary; a hundred links is a loop.
MAX_ALIAS_DEPTH: Final[int] = 16

#: The name whose truth a conditional import is usually gated on. It
#: is false at run time by definition, so the branch to read is the
#: other one.
TYPE_CHECKING_NAME: Final[str] = "TYPE_CHECKING"

#: The one runtime fact a conditional import tests that this can
#: settle rather than guess, because the interpreter running the scan
#: answers it.
VERSION_INFO_NAME: Final[str] = "version_info"

#: Stands in the FILE slot of a base we know is shadowed and cannot
#: identify. Deliberately distinct from "", which means "could not
#: place it, so fall back to the only definition of that name": here
#: a fallback would be the confident wrong answer the reporter asked
#: us not to give (AA1). Not a path, so it matches no real file.
UNPLACEABLE: Final[str] = "\x00unplaceable"


class AliasChain(NamedTuple):
    """Where a module-level assignment chain ends, and on which line.

    `X = Alt` after `from .alt import Base as Alt` has two answers and
    they are not interchangeable. `resolve` gives `Base`, the name at
    the SOURCE, which is what matches a base against the
    keyword-constructed table. This gives `Alt`, the name in THIS
    file, which is what the binding table is keyed by.

    Returning the source name for both is reported as AB1: `Base` was
    then looked up as a local binding, found this file's own
    `from .base import Base`, and answered with the wrong module's
    class. A name at its source and a name in this file were mixed
    together, which is the mixup `_chased` already warned about and
    then committed.

    Attributes:
        local: The last name in the chain that this file binds.
        line: The assignment's line, so an import of the same name
            can be told whether it came before or after.
    """

    local: str
    line: int


class Binding(NamedTuple):
    """One binding of one name, and how sure we are of it.

    Bindings sharing a `line` are ALTERNATIVES in preference order,
    which is how a `try`/`except` import pair is carried: the body's
    module is tried first and the handler's is the fallback, so the
    optional-dependency idiom resolves to whichever module the
    package actually ships.

    Attributes:
        line: The statement's line, or the enclosing `try`/`if` for a
            binding inside one, since that is where the choice was
            made.
        module: The dotted module the name came from.
        source: The name at its source, before any `as`, or "" where
            the module is already complete.
        ambiguous: The name is bound here and we cannot say to what.
            Set for an `if`/`else` that binds it in both branches on
            a condition this cannot evaluate. A caller must refuse to
            place the base rather than fall back to guessing by name.
    """

    line: int
    module: str
    source: str = ""
    ambiguous: bool = False


def import_sources(
    tree: ast.Module, package: str, parts: tuple[str, ...]
) -> dict[str, list[Binding]]:
    """Where each imported name came from, and on which line.

    `import_aliases` answers what a name was called at its source;
    this answers which module it came from, which is what tells two
    classes sharing a bare name apart.

    The LINE matters because a name can be bound more than once.
    Python uses whichever binding comes last before the statement that
    reads it, so `from .base import Base` followed by
    `class Base(Base)` leaves the local class bound for everything
    below it. Reading the import table first and the file's own
    definitions second gets that backwards, and reading them the other
    way round gets the first case backwards (reported as Z2). Neither
    fixed order is right; the order the source wrote them is.

    Only MODULE-LEVEL bindings are recorded, because only those run
    (reported as AA1). `_module_body` says what counts as module
    level and how a conditional import is read.

    Both forms of import are recorded. `import a.b` binds `a` (or its
    alias), and `from a import b` binds `b`, which may be the
    submodule `a.b` rather than a name inside `a`. The caller decides
    which, because only it knows the package's module list (reported
    as Z1).

    Relative imports are resolved against the importing module, since
    a generated SDK writes almost all of its imports that way.

    Args:
        tree: The parsed module.
        package: The installed package's import name.
        parts: The parts of the package CONTAINING the importing
            module, which is what a single leading dot refers to. For
            `api/alerts.py` that is `("api",)`, and for a top-level
            module it is empty.

    Returns:
        Local name to its bindings, in source order. `from x import *`
        is filed under `STAR_IMPORT`, since the names it binds are not
        knowable from this module alone.
    """
    sources: dict[str, list[Binding]] = {}
    for node, line, ambiguous in _module_body(tree):
        if isinstance(node, ast.ImportFrom):
            origin = _absolute_module(node, package, parts)
            if not origin:
                continue
            for imported in node.names:
                if imported.name == STAR_IMPORT:
                    # Which names this binds needs the other module's
                    # public surface, so the caller resolves it.
                    sources.setdefault(STAR_IMPORT, []).append(
                        Binding(line, origin, "", ambiguous)
                    )
                    continue
                local = imported.asname or imported.name
                sources.setdefault(local, []).append(
                    Binding(line, origin, imported.name, ambiguous)
                )
            continue
        for imported in node.names:
            # `import a.b` binds `a`; `import a.b as c` binds `c`
            # to the module `a.b` itself. Either way the module is
            # complete, so there is no source name to append.
            local = imported.asname or imported.name.partition(".")[0]
            module = imported.name if imported.asname else local
            sources.setdefault(local, []).append(Binding(line, module, "", ambiguous))
    return sources


def _module_body(
    tree: ast.Module,
) -> list[tuple[ast.Import | ast.ImportFrom, int, bool]]:
    """Every import that actually runs when the module is imported.

    A full `ast.walk` reached into function bodies and into both
    branches of every conditional, so an import that never executed
    could outrank the one that did (reported as AA1). Four readings,
    in the order they matter:

    `try`/`except`: the body and each handler are ALTERNATIVES at the
    try statement's line, body first. The reporter suggested taking
    the body outright, but their own control case imports from a
    module the package does not ship and expects the handler's
    answer, so a flat preference would break a case that passes
    today. Carried as alternatives, the optional-dependency idiom
    resolves to whichever module is really there.

    `if TYPE_CHECKING:`: the runtime branch, which is `else` for a
    plain test and the body for a negated one. This is never a guess;
    the name is false at run time by definition.

    `if sys.version_info ...`: evaluated against the running
    interpreter, which is the one comparison in this family that can
    be settled rather than guessed.

    Any other conditional binding a name in both branches: recorded
    `ambiguous`, so the base goes unplaced. A missing answer beats a
    confident wrong one, and taking the body would hand a reader the
    Windows base on Linux.

    Args:
        tree: The parsed module.

    Returns:
        (node, effective line, ambiguous) for each import, in source
        order.
    """
    found: list[tuple[ast.Import | ast.ImportFrom, int, bool]] = []
    _collect(list(tree.body), found, line=0, ambiguous=False)
    return found


def _collect(
    body: list[ast.stmt],
    found: list[tuple[ast.Import | ast.ImportFrom, int, bool]],
    line: int,
    ambiguous: bool,
) -> None:
    """Walk one statement list, descending only where control reaches.

    Args:
        body: The statements.
        found: Filled in, in source order.
        line: The enclosing choice's line, or 0 at module level.
        ambiguous: Whether the enclosing choice could be settled.
    """
    for node in body:
        if isinstance(node, ast.Import | ast.ImportFrom):
            found.append((node, line or node.lineno, ambiguous))
            continue
        if isinstance(node, ast.Try):
            # Alternatives at the try's line: the body FIRST, then
            # `else`, then each handler, so a missing optional module
            # falls through to the handler.
            #
            # `else` runs only when the body raised nothing, so it
            # belongs with the body and ahead of the handlers. Queued
            # after them it lost to a handler whose module happened to
            # ship (reported as AB2).
            _collect(node.body, found, node.lineno, ambiguous)
            _collect(node.orelse, found, node.lineno, ambiguous)
            for handler in node.handlers:
                _collect(handler.body, found, node.lineno, ambiguous)
            # `finally` always runs, so it binds at its own lines.
            _collect(node.finalbody, found, line, ambiguous)
            continue
        if isinstance(node, ast.With | ast.AsyncWith):
            # A module-level `with` body DOES run at import, and
            # `with contextlib.suppress(ImportError):` is the standard
            # library's own spelling of an optional import. The
            # comment below used to claim a `with` does not bind at
            # module level, which was a claim made without checking
            # (reported as AB2). Its imports bind at their own lines,
            # because the body runs in order like any other.
            _collect(node.body, found, line, ambiguous)
            continue
        if isinstance(node, ast.If):
            taken = _branch_taken(node.test)
            if taken is True:
                _collect(node.body, found, line, ambiguous)
            elif taken is False:
                _collect(node.orelse, found, line, ambiguous)
            else:
                # Unsettleable. Both branches are recorded so the
                # caller knows the name IS bound here, and marked so
                # it refuses to choose between them.
                unknown = bool(node.body and node.orelse)
                _collect(node.body, found, node.lineno, ambiguous or unknown)
                _collect(node.orelse, found, node.lineno, ambiguous or unknown)
            continue
        # Anything else — a function, a class, a comprehension — does
        # not bind at module level, or does not bind at import time.
        # A loop or a `match` would, but neither is a place anyone
        # puts an import, and guessing how many times a loop runs is
        # not something this can settle.


def _branch_taken(test: ast.expr) -> bool | None:
    """Whether a conditional import's test can be settled statically.

    Args:
        test: The `if` test.

    Returns:
        True to take the body, False to take `else`, None when it
        cannot be settled.
    """
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        inner = _branch_taken(test.operand)
        return None if inner is None else not inner
    if _is_type_checking(test):
        # False at run time, by definition of the flag.
        return False
    return _version_test(test)


def _is_type_checking(test: ast.expr) -> bool:
    """Whether the test is `TYPE_CHECKING` however it was imported.

    Args:
        test: The `if` test.

    Returns:
        True for the bare name or any dotted spelling of it.
    """
    if isinstance(test, ast.Name):
        return test.id == TYPE_CHECKING_NAME
    return isinstance(test, ast.Attribute) and test.attr == TYPE_CHECKING_NAME


def _version_test(test: ast.expr) -> bool | None:
    """One `sys.version_info` comparison, settled on this interpreter.

    The only member of this family that can be answered rather than
    guessed, and the one a real package writes.

    Args:
        test: The `if` test.

    Returns:
        The comparison's value, or None when it is not one.
    """
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return None
    if not _is_version_info(test.left):
        return None
    try:
        against = ast.literal_eval(test.comparators[0])
    except (ValueError, TypeError, SyntaxError):
        return None
    if not isinstance(against, tuple):
        return None
    running = tuple(sys.version_info)[: len(against)]
    comparisons = {
        ast.GtE: running >= against,
        ast.Gt: running > against,
        ast.LtE: running <= against,
        ast.Lt: running < against,
        ast.Eq: running == against,
        ast.NotEq: running != against,
    }
    return comparisons.get(type(test.ops[0]))


def _is_version_info(node: ast.expr) -> bool:
    """Whether one expression names `sys.version_info`.

    Args:
        node: The comparison's left side.

    Returns:
        True for `sys.version_info` or a bare `version_info`.
    """
    if isinstance(node, ast.Attribute):
        return node.attr == VERSION_INFO_NAME
    return isinstance(node, ast.Name) and node.id == VERSION_INFO_NAME


def _absolute_module(node: ast.ImportFrom, package: str, parts: tuple[str, ...]) -> str:
    """One `from ... import` target as an absolute dotted module.

    Args:
        node: The import statement.
        package: The installed package's import name.
        parts: The parts of the package containing the module.

    Returns:
        The dotted module, or "" for an unresolvable relative one.
    """
    if not node.level:
        return node.module or ""
    # One dot is the containing package; each extra dot climbs one more
    # level. Climbing TO the package root is ordinary; climbing past it
    # names no module this package defines.
    remaining = len(parts) - (node.level - 1)
    if remaining < 0:
        return ""
    climbed = list(parts)[:remaining]
    base = ".".join([package, *climbed]) if climbed else package
    return f"{base}.{node.module}" if node.module else base


def import_aliases(tree: ast.Module) -> AliasTable:
    """What each imported name in one module was called at its source.

    Decorators and bases were matched on the spelling at the use site,
    so `@_attrs_define` was not recognised as attrs and 487 of one
    SDK's 1,259 classes got no constructor at all, 305 of them with
    required arguments (reported as W1). `openapi-python-client`
    writes `from attrs import define as _attrs_define` on every model
    it generates, so this is the normal shape of a generated SDK
    rather than an unusual one.

    `fields.py` already tolerated the same generator's
    `field as _attrs_field`, by stripping underscores. That worked for
    one name by luck. Resolving the import works for any alias.

    Args:
        tree: The parsed module.

    Returns:
        Local name to the name it stands for, for the names this
        module binds through an import or a module-level alias.
    """
    renames: dict[str, str] = {}
    # Module level only, through the same reader `import_sources`
    # uses. This half of the function kept the full `ast.walk` when
    # the other half was fixed, so a function-local alias still won:
    # `from pydantic import BaseModel as Model` at module level and
    # `from enum import StrEnum as Model` inside a function left
    # `Model` standing for `StrEnum`, and the class stopped being
    # read as keyword-constructed. The reverse order is worse: a
    # local `BaseModel` alias rendered a `StrEnum` as `Thing()`
    # where it takes `*values`. That is AA1 again, in the function
    # the reporter named as already knowing better in half of
    # itself.
    #
    # Later lines shadow earlier ones, and alternatives sharing a
    # line keep the FIRST, which is the preferred branch of a
    # `try`/`except` pair.
    set_at: dict[str, int] = {}

    def rename(local: str, source: str, line: int) -> None:
        if local in set_at and set_at[local] >= line:
            return
        renames[local] = source
        set_at[local] = line

    for node, line, _ in _module_body(tree):
        if isinstance(node, ast.ImportFrom):
            for imported in node.names:
                if imported.name == STAR_IMPORT:
                    continue
                rename(imported.asname or imported.name, imported.name, line)
            continue
        for imported in node.names:
            if imported.asname:
                rename(imported.asname, imported.name.rpartition(".")[2], line)
    # A module-level `Alias = Base` renames a class exactly as `as`
    # does, and a class extending the alias had no signature at all
    # (reported as Z3). Read from the module body rather than the
    # walk: an assignment inside a function or a class renames
    # nothing a base can refer to.
    assigned: dict[str, str] = {}
    lines: dict[str, int] = {}
    for statement in tree.body:
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
            continue
        target = statement.targets[0]
        if not isinstance(target, ast.Name):
            continue
        # A plain name, or a dotted one: `X = alt.Base` names a class
        # through a module and is as much an alias as `X = Base`
        # (reported as AB6). The dotted form is kept whole, because
        # the prefix is what says WHICH `Base`, exactly as it does for
        # a base written that way.
        named = _assigned_name(statement.value)
        if named:
            # Later assignments shadow earlier ones, so no setdefault:
            # `X = Base` then `X = Alt` leaves `X` naming `Alt`.
            assigned[target.id] = named
            lines[target.id] = statement.lineno
    imported_as = AliasTable(renames)
    chains = {
        name: AliasChain(_local_end(name, assigned), lines[name]) for name in assigned
    }
    for name in assigned:
        renames.setdefault(name, _chased(name, assigned, imported_as))
    return AliasTable(renames, chains)


def _assigned_name(value: ast.expr) -> str:
    """One assignment's right-hand side, when it names something.

    Args:
        value: The assigned expression.

    Returns:
        The dotted name, or "" for anything that is not one.
    """
    if isinstance(value, ast.Name):
        return value.id
    if isinstance(value, ast.Attribute):
        prefix = _assigned_name(value.value)
        return f"{prefix}.{value.attr}" if prefix else ""
    return ""


def _local_end(name: str, assigned: dict[str, str]) -> str:
    """The last name in an assignment chain that this file binds.

    Stops BEFORE resolving through the import table, which is the
    whole difference from `_chased` (reported as AB1).

    Args:
        name: The alias to follow.
        assigned: Module-level name-to-name assignments.

    Returns:
        The final local name, or the last link reached when the chain
        loops or runs too deep.
    """
    seen = {name}
    current = assigned[name]
    for _ in range(MAX_ALIAS_DEPTH):
        if current not in assigned or current in seen:
            break
        seen.add(current)
        current = assigned[current]
    return current


def _chased(name: str, assigned: dict[str, str], imported_as: AliasTable) -> str:
    """Follow a chain of assignments to the name at its end.

    `A = Base` then `B = A` left `B` standing for `A`, which names no
    class, so a subclass of it had no constructor (reported as AA4).

    Args:
        name: The alias to resolve.
        assigned: Module-level name-to-name assignments.
        imported_as: What this module's imports renamed, which a
            chain may end at. A different TYPE from `assigned` on
            purpose: the two were both `dict[str, str]` and adjacent,
            which is the mixup this package keeps paying for.

    Returns:
        The name at the end of the chain, or the last link reached
        when it loops or runs too deep.
    """
    seen = {name}
    current = assigned[name]
    for _ in range(MAX_ALIAS_DEPTH):
        if current not in assigned or current in seen:
            break
        seen.add(current)
        current = assigned[current]
    return imported_as.resolve(current)


def last_binding(
    bindings: tuple[Binding, ...] | list[Binding],
    before: int,
) -> Binding:
    """The binding in scope at one line.

    Args:
        bindings: Every (line, module, source name) binding.
        before: The line reading it. Zero means no limit.

    Returns:
        The binding, or (0, "", "") when none applies.
    """
    alternatives = bindings_at(bindings, before)
    return alternatives[0] if alternatives else Binding(0, "")


def bindings_at(
    bindings: tuple[Binding, ...] | list[Binding], before: int
) -> tuple[Binding, ...]:
    """Every alternative in scope at one line, in preference order.

    Bindings sharing a line are alternatives rather than rivals: a
    `try`/`except` import pair binds one name twice at the try
    statement, and which one took effect depends on whether the
    package ships the first module. Returning them all lets the
    caller try each in turn instead of picking by position.

    Args:
        bindings: Every binding of one name.
        before: The line reading it. Zero means no limit.

    Returns:
        The last line's bindings, in source order, or empty.
    """
    applicable = [entry for entry in bindings if not before or entry.line < before]
    if not applicable:
        return ()
    last = max(entry.line for entry in applicable)
    return tuple(entry for entry in applicable if entry.line == last)


@dataclass(frozen=True)
class AliasTable:
    """What each local name in one module stands for at its source.

    The other `dict[str, str]` in this package, and the reason both
    are named now: this maps a local name to a NAME, and `ModuleFiles`
    maps a dotted module to a FILE. Identical types, opposite
    meanings, so either could be passed where the other belonged and
    the lookup would simply miss.

    Attributes:
        names: Local name to the name it stands for.
    """

    names: dict[str, str] = field(default_factory=dict)
    #: Module-level assignment chains, by the name they start at.
    #: Separate from `names` because the two answer different
    #: questions and one of them was answering both (AB1).
    chains: dict[str, AliasChain] = field(default_factory=dict)

    def chain_for(self, name: str) -> AliasChain | None:
        """Where a module-level assignment chain starting here ends.

        Args:
            name: The name at the use site.

        Returns:
            The chain's local endpoint and line, or None when this
            name is not assigned at module level.
        """
        return self.chains.get(name)

    def resolve(self, name: str) -> str:
        """The name one local spelling stands for.

        Args:
            name: The spelling at the use site.

        Returns:
            The source name, or the spelling itself when this module
            binds nothing by that name. Returning the input is what
            every caller wants: `@_attrs_define` resolves to `define`
            and a plain `BaseModel` resolves to itself.
        """
        return self.names.get(name, name)
