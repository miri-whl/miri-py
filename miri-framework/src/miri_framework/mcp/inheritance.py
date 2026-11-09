"""What a class gets from the classes it extends.

Split out of `construction.py` for the 700-line cap. That module reads
one class body; this works out what a class inherits from the others,
which needs the whole package in view and therefore runs as a pass over
the finished scan rather than during the parse.

Two things are inherited here and they are separate questions. A
constructor is inherited whole, from the nearest ancestor that declares
one. A member is inherited one at a time, and reported against the
base's file because that is where it is written.

The walk is keyed by bare name, which is all a static read of one
package can offer. Where the caller knows which definition of a name it
means, it says so, and only the first hop is then exact.
"""

from __future__ import annotations

from .construction import DefinitionKind, _ancestors, _Definition


def _inherit_constructors(
    definitions: dict[str, list[_Definition]], bases: dict[str, tuple[str, ...]]
) -> None:
    """Give a class the constructor it inherits from a base it declares.

    An inherited FIELD is followed, and an inherited `__init__` was
    not, so a class whose base takes required arguments answered "how
    do I call this" with nothing. One SDK had 49: 44 resource classes
    inheriting `BaseResource(client)`, and five exceptions inheriting
    their package's own error base. `NotFoundError` is the one a
    caller catches most and an agent asks about most (reported as W2).

    Only classes that still have no signature are touched, so an
    explicit `__init__` and a field-built constructor both win. The
    nearest ancestor that has one provides it, renamed to the
    subclass, which is what a caller writes.

    Args:
        definitions: Every parsed definition, modified in place.
        bases: Class name to the names of its declared bases.
    """
    for subclass in bases:
        sites = definitions.get(subclass, [])
        if not sites or any(
            site.kind is DefinitionKind.CLASS and site.signature for site in sites
        ):
            continue
        inherited = _nearest_constructor(subclass, bases, definitions)
        if not inherited:
            continue
        definitions[subclass] = [
            site.model_copy(update={"signature": f"{subclass}{inherited}"})
            if site.kind is DefinitionKind.CLASS and not site.signature
            else site
            for site in sites
        ]


def _nearest_constructor(
    subclass: str,
    bases: dict[str, tuple[str, ...]],
    definitions: dict[str, list[_Definition]],
) -> str:
    """The parameter list of the closest ancestor that declares one.

    Args:
        subclass: Where to start.
        bases: Class name to the names of its declared bases.
        definitions: Every parsed definition.

    Returns:
        The text from the opening parenthesis onward, or "" when no
        ancestor in this package declares a constructor.
    """
    for ancestor in _ancestors(subclass, bases):
        for site in definitions.get(ancestor, ()):
            if site.kind is DefinitionKind.CLASS and site.signature:
                return site.signature[site.signature.index("(") :]
    return ""


def _inherit_members(
    definitions: dict[str, list[_Definition]], bases: dict[str, tuple[str, ...]]
) -> None:
    """Register each class's inherited members under its own name.

    A consumer asking about `Cell.landcover_class` is asking about a
    field the class HAS, and whether the class body happens to declare
    it is an implementation detail of the hierarchy. The scan read only
    the body, so every inherited field answered `not-in-source` — the
    same answer a name that does not exist gets — on exactly the
    packages where inheritance carries the surface (reported against
    0.8.7).

    The registered file and line are the BASE's, truthfully: that is
    where the member is written. The kind says it was inherited, so a
    caller can tell that from a direct declaration.

    Args:
        definitions: Every parsed definition, modified in place.
        bases: Class name to the names of its declared bases.
    """
    # Indexed by owner once, rather than rescanned per (subclass, base)
    # pair. The inner loop used to walk every definition in the package
    # for every ancestor of every class, which on a 1,860-module SDK
    # was 4.1 of the 6.2 seconds one `consume` run took, all of it to
    # settle twelve symbols (reported as V8).
    members: dict[str, list[tuple[str, list[_Definition]]]] = {}
    for qualified, sites in definitions.items():
        owner, dot, suffix = qualified.partition(".")
        if dot and sites:
            members.setdefault(owner, []).append((suffix, sites))

    for subclass in bases:
        for base in _ancestors(subclass, bases):
            for suffix, sites in members.get(base, ()):
                member = f"{subclass}.{suffix}"
                if member in definitions:
                    continue
                definitions[member] = [
                    site.model_copy(update={"kind": site.kind.as_inherited()})
                    for site in sites
                ]
