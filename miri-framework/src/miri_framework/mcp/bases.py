"""Reading what a class says it extends.

Split out of `construction.py` for the 700-line cap. A base is read
three ways and they are not interchangeable: the bare name, which a
name-keyed table wants; the name after an import alias is resolved,
which a table of known bases wants; and the expression the source
actually wrote, which is the only one that can say WHICH definition of
a name was meant.

Losing the third produced two defects in one release: a dotted base was
placed in the importing file whenever that file defined the same name,
and a class extending its own name from another module was placed as
itself.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator


def _class_bases(
    tree: ast.Module, aliases: dict[str, str] | None = None
) -> Iterator[tuple[str, tuple[str, ...]]]:
    """What each top-level class in one module says it extends.

    Only the base's NAME is taken, never where it was imported from.
    This scan is keyed by bare qualified name throughout, so a base is
    matched the same way every other symbol is.

    Args:
        tree: The parsed module.

    Yields:
        (class name, base names) for each class that declares one.
    """
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        # Through the import alias too: `from pydantic import BaseModel
        # as _Base` makes `_Base` the name at the use site, and the
        # keyword-constructed table knows only `BaseModel`.
        resolved = aliases or {}
        declared = tuple(
            resolved.get(name, name)
            for name in (_base_name(base) for base in node.bases)
            if name
        )
        if declared:
            yield node.name, declared


def _written_name(node: ast.expr) -> str:
    """One base-class expression as the source wrote it.

    `_base_name` takes the tail, which is what a bare-name table wants
    and is exactly the information placing a base needs: `base.Base`
    and a local `Base` reduce to the same thing, so a dotted base was
    placed in the importing file whenever that file defined the name
    (reported as Y1).

    Args:
        node: A single entry from a class's base list.

    Returns:
        `base.Base` for `base.Base`, `_B` for `_B`, and the same for a
        subscripted generic's own name. "" where there is no name.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _written_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Subscript):
        return _written_name(node.value)
    return ""


def _base_name(node: ast.expr) -> str:
    """The bare name one base-class expression refers to.

    Args:
        node: A single entry from a class's base list.

    Returns:
        `Base` for `Base`, `pkg.Base` and `Base[T]`; "" for anything
        with no name to take, such as a keyword-built metaclass.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    return ""
