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
package can offer on its own. `resolve_base_sites` reads each file's
imports first, so a hop is walked against the definition the source
actually names rather than against whichever namesake was parsed
first.
"""

from __future__ import annotations

from .construction import DefinitionKind, _ancestors, _Definition, _FieldConstruction


def resolve_base_sites(
    construction: dict[tuple[str, str], _FieldConstruction],
    imports: dict[str, dict[str, list[tuple[int, str, str]]]],
    module_files: dict[str, str],
) -> dict[tuple[str, str], tuple[tuple[str, str], ...]]:
    """Each definition's bases, resolved to the files that define them.

    A bare-name table is all a package offers without reading its
    imports, and one SDK defines seventeen public class names in more
    than one module. A name-keyed walk answers for whichever was
    parsed first, so a class can be rendered against an ancestor it
    does not have.

    Placed from the base AS WRITTEN, in this order:

    1. `pkg.mod.Base` or `mod.Base`: the prefix names a module, so
       resolve the prefix and take that module's definition. Reading
       only the tail placed a dotted base in the importing file
       whenever that file defined the same name, which is a wrong
       constructor rather than a missing one (reported as Y1).
    2. A local name the file imported: the import says which module,
       so use it. This is checked BEFORE the importing file's own
       definitions, because `from .base import Base as _B` followed by
       `class Base(_B)` otherwise places the base as the subclass
       itself (reported as Y2).
    3. The importing file's own definition of that name.
    4. The only module defining that name, where exactly one does.

    Anything else stays unplaced and the walk falls back to the name.

    Args:
        construction: (class name, file) to what its body declared.
        imports: File to local name to the module it came from.
        module_files: Dotted module to the file holding it.

    Returns:
        (class name, file) to its bases as (name, file) pairs, with an
        empty file where the base could not be placed.
    """
    defined_in: dict[str, list[str]] = {}
    for name, file in construction:
        defined_in.setdefault(name, []).append(file)

    placed: dict[tuple[str, str], tuple[tuple[str, str], ...]] = {}
    for (name, file), own in construction.items():
        # Both lists come from the same `node.bases` and drop the same
        # unnamed entries, so they are the same length. `strict=True`
        # says so rather than letting a future divergence pair a base
        # with the wrong written form and misplace it silently.
        sites = [
            _place(
                text,
                resolved,
                file,
                construction,
                imports,
                module_files,
                defined_in,
                own.line,
                name,
            )
            for text, resolved in zip(own.written_bases, own.bases, strict=True)
        ]
        placed[(name, file)] = tuple(sites)
    return placed


def _place(
    written: str,
    resolved: str,
    file: str,
    construction: dict[tuple[str, str], _FieldConstruction],
    imports: dict[str, dict[str, list[tuple[int, str, str]]]],
    module_files: dict[str, str],
    defined_in: dict[str, list[str]],
    before: int = 0,
    declaring: str = "",
) -> tuple[str, str]:
    """Which definition one base refers to.

    The name is resolved the way Python resolves it: whichever binding
    comes LAST before the class statement wins. A module that imports
    a class and then rebinds the name to a subclass of it leaves the
    subclass bound for everything below, and a fixed preference for
    either imports or local definitions gets one of those two cases
    wrong whichever way it is fixed (reported as Z2).

    Args:
        written: The base as the source wrote it, prefix intact.
        resolved: The same base with any import alias resolved.
        file: The file whose class declares it.
        construction: (class name, file) to what its body declared.
        imports: File to local name to its (line, module, source name)
            bindings.
        module_files: Dotted module to the file holding it.
        defined_in: Class name to the files defining it.
        before: The declaring class's line. Bindings at or after it
            were not in scope.
        declaring: The declaring class's own qualified name, so a
            class nested in another can see its siblings.

    Returns:
        (name, file), with an empty file where it cannot be placed.
    """
    prefix, _, tail = written.rpartition(".")
    here = imports.get(file, {})

    if prefix:
        # A nested class first, because the two readings of a dotted
        # name are not distinguishable by spelling and the module
        # reading answers for both. `Outer.Inner`, where `Outer` came
        # from `base.py`, resolves that module and then takes the tail
        # `Inner` from it: in a module that also defines a top-level
        # `Inner`, that is a wrong constructor rather than a missing
        # one.
        nested = _nested_site(written, file, here, module_files, construction, before)
        if nested is not None:
            return nested
        origin = _module_file(prefix, here, module_files, before)
        if origin and (tail, origin) in construction:
            return (tail, origin)
        return _by_name(tail, file, construction, defined_in)

    # A bare name inside a nested class sees the ENCLOSING class's
    # namespace before the module's. `class Child(Sibling)` written
    # inside `class Shell` binds `Shell.Sibling`, and that shadows a
    # module-level `Sibling` entirely. Walked outwards, so a class
    # three deep can still name something one level up.
    owner = declaring.rpartition(".")[0]
    while owner:
        sibling = construction.get((f"{owner}.{written}", file))
        if sibling is not None and sibling.line < before:
            return (f"{owner}.{written}", file)
        owner = owner.rpartition(".")[0]

    # A bare name. Both an import and a local class may bind it, so
    # take whichever the source wrote last above this line.
    imported_at, module, _ = _last_binding(here.get(written, ()), before)
    # The LOCAL binding is of the WRITTEN name. `from .base import
    # Base as B` binds `B`, and a `class Base` in the same file binds
    # something else entirely, so treating the two as rival bindings
    # of one name handed the alias to the local class.
    declared = construction.get((written, file))
    declared_at = (
        declared.line if declared is not None and declared.line < before else 0
    )

    if imported_at > declared_at:
        origin = module_files.get(module, "")
        if origin and (resolved, origin) in construction:
            return (resolved, origin)
    if declared_at:
        return (written, file)
    return _by_name(resolved, file, construction, defined_in)


def _nested_site(
    written: str,
    file: str,
    here: dict[str, list[tuple[int, str, str]]],
    module_files: dict[str, str],
    construction: dict[tuple[str, str], _FieldConstruction],
    before: int,
) -> tuple[str, str] | None:
    """A dotted base naming a class inside another class.

    Nested classes are registered under the name the source reaches
    them by, `Outer.Inner`, so placing one is a lookup rather than a
    walk. Two ways to reach it: the owner is defined in this same
    file, or the owner was imported and the class lives beside it.

    Args:
        written: The base as the source wrote it, prefix intact.
        file: The file whose class declares it.
        here: This file's bindings.
        module_files: Dotted module to the file holding it.
        construction: (class name, file) to what its body declared.
        before: The declaring class's line.

    Returns:
        (qualified name, file), or None when the prefix names no
        class this scan registered.
    """
    if (written, file) in construction:
        return (written, file)
    head, _, rest = written.partition(".")
    if not rest:
        return None
    _, module, source = _last_binding(here.get(head, ()), before)
    origin = module_files.get(module, "") if module else ""
    if not origin:
        return None
    # The owner under its SOURCE name, which is the key it is
    # registered under: `from .base import Outer as O` writes
    # `O.Inner` and the table holds `Outer.Inner` (the Z1 lesson,
    # one scope in).
    qualified = f"{source or head}.{rest}"
    if (qualified, origin) in construction:
        return (qualified, origin)
    return None


def _module_file(
    prefix: str,
    here: dict[str, list[tuple[int, str, str]]],
    module_files: dict[str, str],
    before: int,
) -> str:
    """The file holding the module a dotted base is qualified by.

    `from pkg import mod` records `mod` as coming from `pkg`, because
    that is what the statement says. `mod` is usually the SUBMODULE
    `pkg.mod` rather than a name inside `pkg`, and only the package's
    module list can tell the two apart, so the submodule is tried
    first (reported as Z1).

    Args:
        prefix: The dotted prefix, as written.
        here: This file's bindings.
        module_files: Dotted module to the file holding it.
        before: The declaring class's line.

    Returns:
        The file, or "" when the prefix names no module we parsed.
    """
    _, imported, source = _last_binding(here.get(prefix, ()), before)
    candidates = []
    if imported:
        # `from pkg import mod as m` makes the module `pkg.mod`, not
        # `pkg.m`, so the name at the source is what to append.
        candidates.append(f"{imported}.{source or prefix}")
        candidates.append(imported)
    candidates.append(prefix)
    for candidate in candidates:
        origin = module_files.get(candidate, "")
        if origin:
            return origin
    return ""


def _last_binding(
    bindings: tuple[tuple[int, str, str], ...] | list[tuple[int, str, str]],
    before: int,
) -> tuple[int, str, str]:
    """The binding in scope at one line.

    Args:
        bindings: Every (line, module, source name) binding.
        before: The line reading it. Zero means no limit.

    Returns:
        The binding, or (0, "", "") when none applies.
    """
    applicable = [entry for entry in bindings if not before or entry[0] < before]
    return max(applicable, default=(0, "", ""))


def _by_name(
    name: str,
    file: str,
    construction: dict[tuple[str, str], _FieldConstruction],
    defined_in: dict[str, list[str]],
) -> tuple[str, str]:
    """Place a name with nothing but the package's definitions.

    Args:
        name: The class name.
        file: The file referring to it.
        construction: (class name, file) to what its body declared.
        defined_in: Class name to the files defining it.

    Returns:
        (name, file), with an empty file where it is ambiguous.
    """
    if (name, file) in construction:
        return (name, file)
    candidates = defined_in.get(name, [])
    return (name, candidates[0] if len(candidates) == 1 else "")


def _inherit_constructors(
    definitions: dict[str, list[_Definition]],
    bases: dict[str, tuple[str, ...]],
    base_sites: dict[tuple[str, str], tuple[tuple[str, str], ...]] | None = None,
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
    # Per DEFINITION, not per name. This walked bare names, skipped a
    # name if ANY class of that name already had a signature, and then
    # gave the result to every unsigned class of that name. Both halves
    # were wrong once sibling classes could share a name:
    #
    # An SDK's `exceptions.ValidationError` was skipped because an
    # unrelated attrs model of the same name had just gained one, so
    # the exception a caller catches had no signature at all and
    # `ValidationError()` reached the index unflagged. And two unsigned
    # classes sharing a name both took the FIRST one's constructor,
    # which is a wrong answer rather than a missing one (reported as
    # X1, a regression from the W1 and W2 fixes).
    placed = base_sites or {}
    for (subclass, file), declared in placed.items():
        sites = [
            site
            for site in definitions.get(subclass, [])
            if site.kind is DefinitionKind.CLASS and site.file == file
        ]
        if not sites or any(site.signature for site in sites) or not declared:
            continue
        inherited = _nearest_constructor(subclass, file, definitions, placed)
        if not inherited:
            continue
        definitions[subclass] = [
            site.model_copy(update={"signature": f"{subclass}{inherited}"})
            if site.kind is DefinitionKind.CLASS
            and site.file == file
            and not site.signature
            else site
            for site in definitions.get(subclass, [])
        ]


def _nearest_constructor(
    subclass: str,
    file: str,
    definitions: dict[str, list[_Definition]],
    base_sites: dict[tuple[str, str], tuple[tuple[str, str], ...]],
) -> str:
    """The parameter list of the closest ancestor that declares one.

    Walked from one DEFINITION, and each ancestor is read at the file
    the walk placed it in. Reading an ancestor by name alone is how a
    class took its namesake's base's constructor.

    Args:
        subclass: Where to start.
        file: The file that definition lives in.
        definitions: Every parsed definition.
        base_sites: (class name, file) to its bases as (name, file).

    Returns:
        The text from the opening parenthesis onward, or "" when no
        ancestor in this package declares a constructor.
    """
    for ancestor, origin in _ancestors(subclass, {}, base_sites, file):
        for site in definitions.get(ancestor, ()):
            if site.kind is not DefinitionKind.CLASS or not site.signature:
                continue
            if origin and site.file != origin:
                continue
            return site.signature[site.signature.index("(") :]
    return ""


def _inherit_members(
    definitions: dict[str, list[_Definition]],
    bases: dict[str, tuple[str, ...]],
    base_sites: dict[tuple[str, str], tuple[tuple[str, str], ...]] | None = None,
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
        for base, _ in _ancestors(subclass, bases, base_sites):
            for suffix, sites in members.get(base, ()):
                member = f"{subclass}.{suffix}"
                if member in definitions:
                    continue
                definitions[member] = [
                    site.model_copy(update={"kind": site.kind.as_inherited()})
                    for site in sites
                ]
