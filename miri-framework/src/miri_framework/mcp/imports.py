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
) -> dict[str, str]:
    """Which module each imported name in this file came from.

    `import_aliases` answers what a name was called at its source;
    this answers where it came from, which is what tells two classes
    sharing a bare name apart. `from .models.error_response import
    ErrorResponse` says exactly which `ErrorResponse` this file means,
    and a package may define the name several times.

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
        Local name to the dotted module that defines it, for the names
        this file imports from a named module.
    """
    sources: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        origin = _absolute_module(node, package, parts)
        if not origin:
            continue
        for imported in node.names:
            sources[imported.asname or imported.name] = origin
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
        Local name to the name it was imported under, for the names
        this module binds through an import.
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
    return aliases
