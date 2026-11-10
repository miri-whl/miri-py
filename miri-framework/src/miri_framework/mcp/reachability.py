"""How a caller reaches one class from another.

A signature says how to CALL something. It does not say how to get
hold of the thing you are calling it on, and for an SDK that hangs its
resources off attributes those are different questions with different
answers. An agent reported knowing that `create_tenant_alert` existed
on `TypedAlertResource` and still not knowing whether to write
`client.typed.alerts`, `TypedAlertResource(client)`, or something
else. It found the answer in the package's markdown changelog
(reported as C3).

Read from assignments in `__init__`. `self.alerts = AlertResource(self)`
inside `Client` says that a `Client` reaches an `AlertResource` as
`.alerts`, and chaining those edges gives `client.typed.alerts`. This
is the shape `openapi-python-client` and most hand-written SDK layers
produce, which is why it is worth reading rather than guessing.

Only assignments whose value is a direct call of a NAME are taken. A
factory, a conditional or a dict lookup is not a path this can state,
and inventing one would be worse than saying nothing.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Mapping
from typing import Final

from .bases import classes_in

#: How deep a reach path is followed. `client.typed.alerts` is three
#: names; a chain longer than this is a cycle or a design nobody
#: writes.
MAX_REACH_DEPTH: Final[int] = 6

#: How the root of a path is written. Not `()`, which is a complete
#: call and was read as one: `ModularClient()` raises `TypeError`,
#: because that client takes `base_url` and `api_key` with no
#: defaults. An agent copying the line wrote the failing call that
#: W1 to AA4 spent four rounds removing from signatures (reported as
#: C16). The ellipsis says "an instance of this, built somehow", and
#: the brief names the constructor beside it.
ROOT_CALL: Final[str] = "(...)"

#: The receiver whose attributes form a reach path.
_SELF: Final[str] = "self"

#: The method whose body is read. A resource attached anywhere else is
#: attached conditionally, and this does not guess.
_INIT: Final[str] = "__init__"


def attribute_edges(tree: ast.Module) -> Iterator[tuple[str, str, str]]:
    """Which class reaches which, under which attribute name.

    Args:
        tree: The parsed module.

    Yields:
        (owner class, attribute name, constructed class) for each
        `self.x = Cls(...)` in an `__init__`.
    """
    for owner, node in classes_in(tree):
        for member in node.body:
            if not isinstance(member, ast.FunctionDef) or member.name != _INIT:
                continue
            for statement in member.body:
                edge = _edge(statement)
                if edge is not None:
                    yield owner, edge[0], edge[1]


def _edge(statement: ast.stmt) -> tuple[str, str] | None:
    """One `self.x = Cls(...)` assignment, as an attribute and a class.

    Args:
        statement: A statement from an `__init__` body.

    Returns:
        (attribute name, constructed class), or None.
    """
    # Annotated too. A type-checked SDK writes
    # `self.typed: _TypedNamespace = _TypedNamespace(...)`, and one
    # real client annotates 54 of its attributes: read as plain
    # assignments only, it yielded 13 edges and the path started at a
    # private namespace class. With annotations read it yields 59 and
    # the path is the one a caller writes (reported as C9).
    if isinstance(statement, ast.AnnAssign):
        target: ast.expr | None = statement.target
        value = statement.value
    elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
        target, value = statement.targets[0], statement.value
    else:
        return None
    if value is None or not isinstance(target, ast.Attribute):
        return None
    if not isinstance(target.value, ast.Name) or target.value.id != _SELF:
        return None
    if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Name):
        # A dotted constructor (`pkg.Cls(...)`) is deliberately not
        # read: the prefix would have to be placed the way a base is,
        # and a path stated from a guess is worse than none.
        return None
    return target.attr, value.func.id


def reach_paths(
    target: str,
    edges: Mapping[str, tuple[tuple[str, str], ...]],
    seen: frozenset[str] = frozenset(),
) -> tuple[str, ...]:
    """Every attribute path that reaches one class from a root.

    A root is a class nothing else constructs, which for an SDK is its
    client. The root is written as `Client(...)`, which says "an
    instance of this" without claiming its constructor takes nothing.

    Args:
        target: The class to reach.
        edges: Owner class to its (attribute, constructed class) pairs.
        seen: Classes already on this walk, so a construction cycle
            terminates. Two classes constructing each other is not a
            shape anyone writes deliberately, and recursing forever
            is still the wrong answer.

    Returns:
        Dotted paths, shortest first, empty when nothing constructs
        the target, when every chain to it loops or runs too deep, or
        when every chain passes through a private attribute (C17).
    """
    if target in seen or len(seen) >= MAX_REACH_DEPTH:
        return ()
    walked = seen | {target}
    constructed = {made for pairs in edges.values() for _, made in pairs}
    found: list[str] = []
    for owner, pairs in edges.items():
        for attribute, made in pairs:
            if made != target:
                continue
            if attribute.startswith("_"):
                # A private attribute is not a way in. 14 of the 73
                # paths one SDK produced went through one, such as
                # `BaseResource()._url_builder`, and a path a reader
                # is not meant to use invites code that breaks on the
                # next release (reported as C17). The class is still
                # resolved and still carries its signature; what it
                # loses is a route nobody supports.
                continue
            if owner not in constructed:
                # The ROOT is named, not lowercased into a variable.
                # `modularclient.typed.alerts` left a reader guessing
                # what the first name was; `ModularClient(...).typed`
                # says it (reported as C9).
                found.append(f"{owner.rpartition('.')[2]}{ROOT_CALL}.{attribute}")
                continue
            # Reached through something that is itself reached. Walk
            # outwards until a root, which is how `client.typed.alerts`
            # is three names rather than two.
            for upstream in reach_paths(owner, edges, walked):
                found.append(f"{upstream}.{attribute}")
    return tuple(sorted(set(found), key=lambda path: (path.count("."), path)))
