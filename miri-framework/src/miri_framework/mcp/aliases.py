"""What a name in one module stands for.

Split out of `imports.py` for the 700-line cap, along the seam that
module's own docstring already drew: reading which MODULE a name came
from is one job, and reading what the name STANDS FOR is another.

The second is where this package has repeatedly got things wrong. A
name at its source and a name in this file were mixed together (AB1).
An assignment below a class rebound its base (AC1). A star import
bound whatever the other module defined rather than what it exported
(AC3). Each is the same question asked about a different statement
kind, which is why they now live together.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Annotated, Final, NamedTuple, TypeAlias

from pydantic import PlainSerializer

from .imports import STAR_IMPORT, _module_body

#: How many assignments deep an alias chain is followed. `A = Base`
#: then `B = A` is ordinary; a hundred links is a loop.
MAX_ALIAS_DEPTH: Final[int] = 16

#: The name a module declares its star-export list under.
DUNDER_ALL: Final[str] = "__all__"

#: The two list methods a module uses to grow its `__all__`.
ALL_EXTEND: Final[str] = "extend"
ALL_APPEND: Final[str] = "append"

#: Names in no order, written sorted: a set's own order changes from run to
#: run, and a stored scan should not.
ExportedNames: TypeAlias = Annotated[
    frozenset[str],
    PlainSerializer(sorted, return_type=list[str], when_used="json"),
]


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


class AliasWrite(NamedTuple):
    """One module-level assignment of a name to another name.

    Attributes:
        line: The assignment's line.
        name: The name it was given, dotted where it was written so.
    """

    line: int
    name: str


class StarExport(NamedTuple):
    """What `from a module import *` binds, as far as we can tell.

    Three outcomes, and the middle one was missing. A module may
    declare no `__all__`, in which case a star binds every name not
    beginning with an underscore. It may declare one we can read. Or
    it may declare one built in a way a static read cannot follow,
    and that case is NOT the first: Python will use the list, so
    applying the underscore rule is a confident answer from a rule
    that does not apply (reported as AD3).

    Attributes:
        names: The exported names, or None where the module declares
            no `__all__`.
        readable: False when it declares one we could not fold. The
            caller must then place nothing, as it does for a branch
            it cannot settle.
    """

    names: ExportedNames | None = None
    readable: bool = True


def exported_names(tree: ast.Module) -> StarExport:
    """What `from this import *` binds, folded in source order.

    Python uses `__all__` as it stands at the END of the module, so
    every statement touching it has to be folded in order. Reading
    only the first assignment got four cases wrong at once: a list
    extended with `+=` read as unextended (AD2), one built by
    concatenation fell back to a rule that does not apply (AD3), and
    a reassigned list kept its first value where Python keeps its
    last (AD4).

    Args:
        tree: The parsed module.

    Returns:
        What a star from this module binds.
    """
    names: set[str] | None = None
    for statement in tree.body:
        touches, value, extending = _touches_all(statement)
        if not touches:
            continue
        if names is None:
            names = set()
        listed = _literal_strings(value)
        if listed is None:
            # A value we cannot fold. The module HAS an `__all__`, so
            # the underscore rule is not what Python will use.
            return StarExport(names=None, readable=False)
        names = (names | listed) if extending else set(listed)
    return StarExport(names=None if names is None else frozenset(names))


def _touches_all(statement: ast.stmt) -> tuple[bool, ast.expr | None, bool]:
    """Whether one statement writes `__all__`, and how.

    Args:
        statement: A module-level statement.

    Returns:
        (touches it, the value written, whether it extends rather
        than replaces).
    """
    if isinstance(statement, ast.Assign):
        named = any(
            isinstance(target, ast.Name) and target.id == DUNDER_ALL
            for target in statement.targets
        )
        return named, statement.value, False
    if isinstance(statement, ast.AnnAssign):
        named = isinstance(statement.target, ast.Name) and (
            statement.target.id == DUNDER_ALL
        )
        return named, statement.value, False
    if isinstance(statement, ast.AugAssign):
        named = isinstance(statement.target, ast.Name) and (
            statement.target.id == DUNDER_ALL
        )
        return named, statement.value, True
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return False, None, False
    # `__all__.extend([...])` and `__all__.append("x")`.
    call = statement.value
    if not isinstance(call.func, ast.Attribute):
        return False, None, False
    owner = call.func.value
    if not isinstance(owner, ast.Name) or owner.id != DUNDER_ALL:
        return False, None, False
    if call.func.attr == ALL_EXTEND and len(call.args) == 1:
        return True, call.args[0], True
    if call.func.attr == ALL_APPEND and len(call.args) == 1:
        return True, ast.List(elts=[call.args[0]]), True
    # Some other method on `__all__`. We cannot fold it.
    return True, None, True


def _literal_strings(value: ast.expr | None) -> set[str] | None:
    """The strings a literal list or tuple holds.

    Args:
        value: The written value.

    Returns:
        The strings, or None when the value is not a literal sequence
        of them.
    """
    if not isinstance(value, ast.List | ast.Tuple):
        return None
    found: set[str] = set()
    for element in value.elts:
        if not isinstance(element, ast.Constant) or not isinstance(element.value, str):
            return None
        found.add(element.value)
    return found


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
    renames = _imported_names(tree)
    assigned = _assigned_names(tree)
    imported_as = AliasTable(renames)
    # The import-only renames, kept apart before the assignment
    # chains are folded in. A caller that knows WHICH LINE is asking
    # follows the chain itself and then needs this map and not the
    # folded one, because the folded one already chose a write
    # (reported as AD7).
    direct = dict(renames)
    last = {name: writes[-1].name for name, writes in assigned.items()}
    for name in assigned:
        renames.setdefault(name, _chased(name, last, imported_as))
    return AliasTable(renames, assigned, direct)


def _imported_names(tree: ast.Module) -> dict[str, str]:
    """What each import in one module renames.

    Args:
        tree: The parsed module.

    Returns:
        Local name to the name at its source.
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
    return renames


def _assigned_names(tree: ast.Module) -> dict[str, list[AliasWrite]]:
    """Every module-level assignment that names something else.

    Args:
        tree: The parsed module.

    Returns:
        Local name to each write of it, in source order.
    """
    # A module-level `Alias = Base` renames a class exactly as `as`
    # does, and a class extending the alias had no signature at all
    # (reported as Z3). Read from the module body rather than the
    # walk: an assignment inside a function or a class renames
    # nothing a base can refer to.
    assigned: dict[str, list[AliasWrite]] = {}
    for statement in tree.body:
        # `X = Alt` and `X: type = Alt` are the same statement with an
        # annotation on it, and taking only the first kind left the
        # annotated form naming nothing, so a class extending it had
        # no constructor (reported as AD6). `exported_names` above
        # reads both forms of a write to `__all__`; this reader was
        # one statement kind short of the same list.
        target, value = _assigned_target(statement)
        if target is None or value is None:
            continue
        # A plain name, or a dotted one: `X = alt.Base` names a class
        # through a module and is as much an alias as `X = Base`
        # (reported as AB6). The dotted form is kept whole, because
        # the prefix is what says WHICH `Base`, exactly as it does for
        # a base written that way.
        named = _assigned_name(value)
        if named:
            # Later assignments shadow earlier ones, so no setdefault:
            # `X = Base` then `X = Alt` leaves `X` naming `Alt`.
            # EVERY assignment, with its line. Keeping only the last
            # one let `X = Alt` on the file's last line decide a class
            # defined above it, while imports were already read by
            # line (reported as AC1). Same rule, one statement kind
            # late.
            write = AliasWrite(statement.lineno, named)
            assigned.setdefault(target.id, []).append(write)
    return assigned


def _assigned_target(statement: ast.stmt) -> tuple[ast.Name | None, ast.expr | None]:
    """The single name one module-level statement assigns, and to what.

    Args:
        statement: A module-level statement.

    Returns:
        (the assigned name, the value), or (None, None) when the
        statement is not a single-name assignment. An `AnnAssign`
        with no value is a declaration and binds nothing.
    """
    if isinstance(statement, ast.Assign):
        if len(statement.targets) != 1:
            return None, None
        target = statement.targets[0]
        return (target if isinstance(target, ast.Name) else None), statement.value
    if isinstance(statement, ast.AnnAssign) and statement.value is not None:
        target = statement.target
        return (target if isinstance(target, ast.Name) else None), statement.value
    return None, None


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
    chains: dict[str, list[AliasWrite]] = field(default_factory=dict)
    #: What this module\'s IMPORTS rename, without the assignment
    #: chains folded in. `names` has them folded at their last write,
    #: which is the answer for a reader with no line to go on and the
    #: wrong one for a reader that has one (AD7).
    direct: dict[str, str] = field(default_factory=dict)

    def chain_for(self, name: str, before: int = 0) -> AliasChain | None:
        """Where a module-level assignment chain ends, as of one line.

        Every write is kept, not just the last, because a name may be
        assigned above a class and again below it. Python uses the
        write that came last BEFORE the reading line, which is how
        imports were already read and how this was not (reported as
        AC1).

        Args:
            name: The name at the use site.
            before: The line reading it. Zero means no limit.

        Returns:
            The chain's local endpoint and the line that set it, or
            None when nothing assigns this name in scope.
        """
        seen: set[str] = set()
        current = name
        line = 0
        for _ in range(MAX_ALIAS_DEPTH):
            written = self._last_write(current, before)
            if written is None or current in seen:
                break
            seen.add(current)
            line = line or written.line
            current = written.name
        if current == name:
            return None
        return AliasChain(current, line)

    def _last_write(self, name: str, before: int) -> AliasWrite | None:
        """The assignment to one name in scope at a line.

        Args:
            name: The assigned name.
            before: The line reading it. Zero means no limit.

        Returns:
            The write, or None when none applies.
        """
        writes = [
            write
            for write in self.chains.get(name, ())
            if not before or write.line < before
        ]
        return max(writes, default=None)

    def resolve(self, name: str, before: int = 0) -> str:
        """The name one local spelling stands for, as of one line.

        `M = BaseModel`, a class extending `M`, then `M = Alt` below
        it. Placing the base already read the write in force at the
        class\'s line, while this read the last write in the file, so
        the same base was placed in `alt.py` and named `Base` there
        (reported as AD7). The two answers came from adjacent lines of
        one function. Pass the reading line and they cannot disagree.

        Args:
            name: The spelling at the use site.
            before: The line reading it. Zero means no limit, which is
                what a caller with no line to go on passes.

        Returns:
            The source name, or the spelling itself when this module
            binds nothing by that name. Returning the input is what
            every caller wants: `@_attrs_define` resolves to `define`
            and a plain `BaseModel` resolves to itself.
        """
        if not before:
            return self.names.get(name, name)
        imports = self.direct or self.names
        chain = self.chain_for(name, before)
        if chain is not None:
            local = chain.local
            return imports.get(local, local)
        if name in self.chains:
            # Assigned in this module, but not above the reading line,
            # so no assignment applies and only an import can rename
            # it. Falling back to `names` here would hand back a write
            # from below, which is the defect this parameter exists
            # for.
            return imports.get(name, name)
        return self.names.get(name, name)
