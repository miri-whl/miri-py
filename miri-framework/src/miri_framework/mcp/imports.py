"""Reading a module's import statements.

Split out of `construction.py` for the 700-line cap, along the seam
that was already there: the rest of that module reads definitions, and
this reads the lines above them.

Imports answer two questions nothing else can. What a name was called
at its source, which is how `@_attrs_define` is recognised as attrs;
and which module a name came from, which is how two classes sharing a
bare name are told apart.
"""

from __future__ import annotations

import ast


def import_sources(
    tree: ast.Module, package: str, parts: tuple[str, ...]
) -> dict[str, list[tuple[int, str, str]]]:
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
        Local name to its bindings, each (line, dotted module, name
        at the source), in source order. The third is "" where the
        module is already complete, and otherwise is what the name
        was called before any `as`: `from pkg import mod as m` has to
        try `pkg.mod`, not `pkg.m`.
    """
    sources: dict[str, list[tuple[int, str, str]]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            origin = _absolute_module(node, package, parts)
            if not origin:
                continue
            for imported in node.names:
                local = imported.asname or imported.name
                sources.setdefault(local, []).append(
                    (node.lineno, origin, imported.name)
                )
        elif isinstance(node, ast.Import):
            for imported in node.names:
                # `import a.b` binds `a`; `import a.b as c` binds `c`
                # to the module `a.b` itself. Either way the module is
                # complete, so there is no source name to append.
                local = imported.asname or imported.name.partition(".")[0]
                module = imported.name if imported.asname else local
                sources.setdefault(local, []).append((node.lineno, module, ""))
    return sources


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


def import_aliases(tree: ast.Module) -> dict[str, str]:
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

    Yields nothing; returns:
        Local name to the name it stands for, for the names this
        module binds through an import or a module-level alias.
    """
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for imported in node.names:
                aliases[imported.asname or imported.name] = imported.name
        elif isinstance(node, ast.Import):
            for imported in node.names:
                if imported.asname:
                    aliases[imported.asname] = imported.name.rpartition(".")[2]
    # A module-level `Alias = Base` renames a class exactly as `as`
    # does, and a class extending the alias had no signature at all
    # (reported as Z3). Read from the module body rather than the
    # walk: an assignment inside a function or a class renames
    # nothing a base can refer to.
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Name) and isinstance(node.value, ast.Name):
            aliases.setdefault(target.id, node.value.id)
    return aliases
