"""Every name one module declares, and where.

Split out of `source.py` for the 700-line cap. The scan does two
jobs: it walks each module for the names it declares, and it answers
questions about what the walk found. This is the first.

Nesting is what the SOURCE does; it is not what the scan does. The
walk flattens it, so "the first definition of a name wins" is stated
once rather than at each depth.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from .bases import nested_classes
from .construction import DefinitionKind, _attribute_signature, _Definition


def _definitions_in(tree: ast.Module, file: str) -> Iterator[tuple[str, _Definition]]:
    """Every qualified name one module declares at its top level.

    Split out so the scan below is two loops — modules, then the names
    in one module — instead of three nested ones with `setdefault`
    written out at each depth. Nesting is what the *source* does; it is
    not what the scan does, and flattening it here means the scan can
    say "first definition of a name wins" exactly once.

    Args:
        tree: The parsed module.
        file: Package-relative module path.

    Yields:
        (qualified name, definition) pairs, in source order.
    """
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield (
                node.name,
                _Definition.of_callable(node, file, DefinitionKind.FUNCTION),
            )
            continue
        if not isinstance(node, ast.ClassDef):
            # A module-level binding is a name a consumer can ask for,
            # and these were left out when class attributes were added:
            # the identical collapse, one scope up. `DEFAULT_APP_NAME`
            # and `EXPECTED_ACTIVE_CHECKS` are plain top-level
            # AnnAssign nodes and both answered `not-in-source`, which
            # is the answer a name that does not exist gets. This
            # project's own convention puts every constant in
            # `constants/`, so nearly all of its named values were
            # unlookupable and reported absent (reported against
            # 0.8.6, by the reviewer who read the comment above).
            for binding in _attribute_names(node):
                yield (
                    binding,
                    _Definition(
                        kind=DefinitionKind.CONSTANT,
                        file=file,
                        line=node.lineno,
                        signature=_attribute_signature(binding, node),
                    ),
                )
            continue

        yield node.name, _Definition.of_class(node, file)
        yield from _methods_of(node, file)
        # Nested classes, under the name the source reaches them by.
        # They were skipped entirely, so `Outer.Inner` resolved as
        # `not-in-source` and a class extending it got the wrong
        # constructor from a top-level namesake (reported as Z3).
        for qualified, member in nested_classes(node):
            yield qualified, _Definition.of_class(member, file)
            for method, definition in _methods_of(member, file):
                yield f"{qualified.rpartition('.')[0]}.{method}", definition


def _methods_of(node: ast.ClassDef, file: str) -> Iterator[tuple[str, _Definition]]:
    """Every method one class declares directly.

    Args:
        node: The class.
        file: Package-relative module path.

    Yields:
        (qualified name, definition) pairs, in source order.
    """
    for member in node.body:
        if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
            yield (
                f"{node.name}.{member.name}",
                _Definition.of_callable(member, file, DefinitionKind.METHOD),
            )
            continue
        for attribute in _attribute_names(member):
            yield (
                f"{node.name}.{attribute}",
                _Definition(
                    kind=DefinitionKind.ATTRIBUTE,
                    file=file,
                    line=member.lineno,
                    signature=_attribute_signature(attribute, member),
                ),
            )


def _attribute_names(member: ast.stmt) -> list[str]:
    """The attribute names one class-body statement binds.

    `x: int = 3` and `x = 3` both declare an attribute; a tuple target
    declares several. Anything else binds nothing a consumer can ask
    for by name.

    Args:
        member: One statement from a class body.

    Returns:
        The bound names, in source order.
    """
    if isinstance(member, ast.AnnAssign):
        return [member.target.id] if isinstance(member.target, ast.Name) else []
    if isinstance(member, ast.Assign):
        return [target.id for target in member.targets if isinstance(target, ast.Name)]
    return []
