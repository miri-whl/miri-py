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
from typing import Final, NamedTuple

from .imports import STAR_IMPORT, _module_body

#: How many assignments deep an alias chain is followed. `A = Base`
#: then `B = A` is ordinary; a hundred links is a loop.
MAX_ALIAS_DEPTH: Final[int] = 16

#: The name a module declares its star-export list under.
DUNDER_ALL: Final[str] = "__all__"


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


def exported_names(tree: ast.Module) -> frozenset[str] | None:
    """What `from this import *` binds, when the module says.

    A star import binds the names in `__all__` when the module
    declares one, and otherwise every name not starting with an
    underscore. Nothing here read `__all__`, so a star placed any
    name the other module merely DEFINED: a module exporting only
    `Unrelated` still shadowed an explicit import of `Base`
    (reported as AC3).

    Args:
        tree: The parsed module.

    Returns:
        The exported names, or None where the module declares no
        `__all__` and the underscore rule applies instead.
    """
    for statement in tree.body:
        # The value is captured in the branch that narrowed the
        # statement, not read back afterwards: reading it afterwards
        # is a node whose type nothing established.
        if isinstance(statement, ast.Assign):
            targets: list[ast.expr] = list(statement.targets)
            value: ast.expr | None = statement.value
        elif isinstance(statement, ast.AnnAssign):
            targets, value = [statement.target], statement.value
        else:
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == DUNDER_ALL
            for target in targets
        ):
            continue
        if not isinstance(value, ast.List | ast.Tuple):
            # Built by concatenation or a comprehension. We cannot say
            # what it holds, and guessing would be worse than applying
            # the underscore rule.
            return None
        return frozenset(
            element.value
            for element in value.elts
            if isinstance(element, ast.Constant) and isinstance(element.value, str)
        )
    return None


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
    assigned: dict[str, list[tuple[int, str]]] = {}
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
            # EVERY assignment, with its line. Keeping only the last
            # one let `X = Alt` on the file's last line decide a class
            # defined above it, while imports were already read by
            # line (reported as AC1). Same rule, one statement kind
            # late.
            assigned.setdefault(target.id, []).append((statement.lineno, named))
    imported_as = AliasTable(renames)
    last = {name: writes[-1][1] for name, writes in assigned.items()}
    for name in assigned:
        renames.setdefault(name, _chased(name, last, imported_as))
    return AliasTable(renames, assigned)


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
    chains: dict[str, list[tuple[int, str]]] = field(default_factory=dict)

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
            line = line or written[0]
            current = written[1]
        if current == name:
            return None
        return AliasChain(current, line)

    def _last_write(self, name: str, before: int) -> tuple[int, str] | None:
        """The assignment to one name in scope at a line.

        Args:
            name: The assigned name.
            before: The line reading it. Zero means no limit.

        Returns:
            (line, assigned name), or None when none applies.
        """
        writes = [
            write
            for write in self.chains.get(name, ())
            if not before or write[0] < before
        ]
        return max(writes, default=None)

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
