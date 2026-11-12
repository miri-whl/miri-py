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

from .aliases import AliasChain
from .construction import DefinitionKind, _ancestors, _Definition, _FieldConstruction
from .imports import UNPLACEABLE, last_binding
from .reexports import (
    is_installed,
    through_alternatives,
    through_module,
    through_star,
)
from .sites import Site
from .tables import (
    DeclaredBases,
    DefinedIn,
    DefinitionIndex,
    ImportTable,
    ModuleFiles,
    ModuleImports,
    StarExports,
)


def resolve_base_sites(
    construction: dict[Site, _FieldConstruction],
    imports: ImportTable,
    module_files: ModuleFiles,
    star_exports: StarExports | None = None,
) -> dict[Site, tuple[Site, ...]]:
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
        star_exports: What each module's `__all__` lists, so a
            star import binds only what it exports (AC3).

    Returns:
        (class name, file) to its bases as (name, file) pairs, with an
        empty file where the base could not be placed.
    """
    by_name: dict[str, list[str]] = {}
    for name, file in construction:
        by_name.setdefault(name, []).append(file)
    defined_in = DefinedIn(by_name)

    placed: dict[Site, tuple[Site, ...]] = {}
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
                chain,
                star_exports or StarExports(),
            )
            for text, resolved, chain in zip(
                own.written_bases, own.bases, own.chained_bases, strict=True
            )
        ]
        placed[Site(name, file)] = tuple(sites)
    return placed


def _place(
    written: str,
    resolved: str,
    file: str,
    construction: dict[Site, _FieldConstruction],
    imports: ImportTable,
    module_files: ModuleFiles,
    defined_in: DefinedIn,
    before: int = 0,
    declaring: str = "",
    chain: AliasChain | None = None,
    star_exports: StarExports | None = None,
) -> Site:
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
        star_exports: What each module's `__all__` lists.
        chain: Where this base's module-level assignment chain ends,
            as a LOCAL name. `resolved` is the name at the source and
            is the wrong thing to look up in a local binding table
            (reported as AB1).

    Returns:
        (name, file), with an empty file where it cannot be placed.
    """
    prefix, _, tail = written.rpartition(".")
    here = imports.of(file)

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
            return Site(tail, origin)
        if origin:
            # The module may only re-export the name (reported as
            # AA2), so follow its own import table before guessing.
            through = through_module(
                tail,
                origin,
                imports,
                module_files,
                construction,
                star_exports or StarExports(),
            )
            if through is not None:
                return through
        return _by_name(tail, file, construction, defined_in)

    # A bare name inside a nested class sees the ENCLOSING class's
    # namespace before the module's. `class Child(Sibling)` written
    # inside `class Shell` binds `Shell.Sibling`, and that shadows a
    # module-level `Sibling` entirely. Walked outwards, so a class
    # three deep can still name something one level up.
    owner = declaring.rpartition(".")[0]
    while owner:
        sibling = construction.get(Site(f"{owner}.{written}", file))
        if sibling is not None and sibling.line < before:
            return Site(f"{owner}.{written}", file)
        owner = owner.rpartition(".")[0]

    # A bare name. Both an import and a local class may bind it, so
    # take whichever the source wrote last above this line.
    # Four ways a module-level name can be bound, and Python uses
    # whichever the source wrote LAST: a class statement here, an
    # import, a module-level assignment, and a star import. Each was
    # tried in a fixed order instead, so a later binding lost to an
    # earlier one of a different kind: an assignment lost to the
    # import it replaced, and a star import lost to the explicit one
    # above it (reported as AB6, with AB1 the same mistake for the
    # assignment case).
    alternatives = here.at(written, before)
    imported_at = alternatives[0].line if alternatives else 0
    # The LOCAL binding is of the WRITTEN name. `from .base import
    # Base as B` binds `B`, and a `class Base` in the same file binds
    # something else entirely, so treating the two as rival bindings
    # of one name handed the alias to the local class.
    declared = construction.get(Site(written, file))
    declared_at = (
        declared.line if declared is not None and declared.line < before else 0
    )
    chain_at = chain.line if chain is not None and chain.local != written else 0
    stars = here.stars(before)
    starred_at = stars[0].line if stars else 0
    latest = max(imported_at, declared_at, chain_at, starred_at)

    if chain is not None and chain_at and chain_at == latest:
        # A module-level assignment chain, followed by its LOCAL
        # endpoint. `A = Base` then `class Other(A)` has no binding of
        # `A` to read, and following the SOURCE name instead finds
        # whatever this file happens to bind by that name, which in a
        # package defining it twice is the wrong module's class
        # (reported as AB1).
        if "." in chain.local:
            # A dotted endpoint, `X = alt.Base`, is the same shape as
            # a base written `alt.Base`: the prefix says which module
            # and so which `Base`. Placed by the same reader, rather
            # than looked up as though `alt.Base` were a bound name.
            nested = _nested_site(
                chain.local, file, here, module_files, construction, before
            )
            if nested is not None:
                return nested
            prefix, _, tail = chain.local.rpartition(".")
            origin = _module_file(prefix, here, module_files, before)
            if origin and Site(tail, origin) in construction:
                return Site(tail, origin)
        aliased = through_alternatives(
            chain.local,
            here.at(chain.local, before),
            imports,
            module_files,
            construction,
            star_exports or StarExports(),
        )
        if aliased is not None:
            return aliased

    if starred_at and starred_at == latest:
        from_star = through_star(
            resolved,
            here,
            imports,
            module_files,
            construction,
            before,
            star_exports or StarExports(),
        )
        if from_star is not None:
            return from_star

    if imported_at and imported_at == latest:
        if any(binding.ambiguous for binding in alternatives):
            # Bound here by a conditional this cannot settle, so the
            # name IS shadowed and we still cannot say by what.
            # Guessing by name would be a confident wrong answer
            # (reported as AA1).
            return Site(resolved, UNPLACEABLE)
        placed = through_alternatives(
            resolved,
            alternatives,
            imports,
            module_files,
            construction,
            star_exports or StarExports(),
        )
        if placed is not None:
            return placed
        if any(
            not module_files.is_internal(entry.module) and is_installed(entry.module)
            for entry in alternatives
        ):
            # An alternative the environment can satisfy from OUTSIDE
            # this package took the branch, so the base is external.
            # Unplaced by ignorance rather than refused: the name is
            # all we have, and matching it against the known bases is
            # how a Pydantic model is recognised at all (reported as
            # AC2).
            return Site(resolved, "")
        if any(module_files.file_for(entry.module) for entry in alternatives):
            # The name came from a module this package SHIPS and the
            # chain broke somewhere inside it. Falling back by name
            # then takes a class out of a module this file never
            # imported, which is a confident wrong answer rather than
            # a missing one (reported as AB3).
            return Site(resolved, UNPLACEABLE)

    if declared_at:
        return Site(written, file)

    # Nothing above placed it, so every binding is tried once more in
    # whatever order still has an answer, then the bare name.
    for attempt in (
        through_star(
            resolved,
            here,
            imports,
            module_files,
            construction,
            before,
            star_exports or StarExports(),
        ),
        through_alternatives(
            resolved,
            alternatives,
            imports,
            module_files,
            construction,
            star_exports or StarExports(),
        ),
    ):
        if attempt is not None:
            return attempt
    return _by_name(resolved, file, construction, defined_in)


def _nested_site(
    written: str,
    file: str,
    here: ModuleImports,
    module_files: ModuleFiles,
    construction: dict[Site, _FieldConstruction],
    before: int,
) -> Site | None:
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
        return Site(written, file)
    parts = written.split(".")
    if len(parts) < 2:
        return None
    head, rest = parts[0], ".".join(parts[1:])

    # The head may name a CLASS whose owner chain continues, or a
    # MODULE the owner lives in, and nothing in the spelling says
    # which. The class reading is tried first because it is the more
    # specific: `from .base import Outer` writes `Outer.Inner`, and
    # the table holds `Outer.Inner` under the owner's SOURCE name,
    # so an aliased owner import resolves (the Z1 lesson, one scope
    # in).
    binding = last_binding(here.at(head, before), 0)
    if binding.module:
        origin = module_files.file_for(binding.module)
        qualified = f"{binding.source or head}.{rest}"
        if origin and (qualified, origin) in construction:
            return Site(qualified, origin)

    # The module reading. `from . import base` makes `base.Outer.Inner`
    # the written form, where `base` is a module and the whole of
    # `Outer.Inner` is the owner chain inside it. Resolving the head
    # as a module needs the same candidate list `_module_file` uses,
    # and reading `module_files[module]` directly missed it, so this
    # spelling was never placed at all (reported as AA3).
    #
    # The module part may be ANY number of names, so every split is
    # tried rather than just the first: `import fx.base` writes
    # `fx.base.Outer.Inner`, where the module is two names and the
    # owner chain is the other two. Taking only the first name left
    # that spelling unplaced, and with a local namesake it answered
    # with the wrong class (reported as AB4). Longest module first,
    # because a module path is the more specific reading.
    for cut in range(len(parts) - 1, 0, -1):
        prefix = ".".join(parts[:cut])
        owner = ".".join(parts[cut:])
        origin = _module_file(prefix, here, module_files, before)
        if origin and (owner, origin) in construction:
            return Site(owner, origin)
    return None


def _module_file(
    prefix: str,
    here: ModuleImports,
    module_files: ModuleFiles,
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
    candidates = []
    for binding in here.at(prefix, before):
        if not binding.module:
            continue
        # `from pkg import mod as m` makes the module `pkg.mod`, not
        # `pkg.m`, so the name at the source is what to append. Every
        # alternative is offered, so a conditional import resolves to
        # whichever module the package ships.
        candidates.append(f"{binding.module}.{binding.source or prefix}")
        candidates.append(binding.module)
    candidates.append(prefix)
    for candidate in candidates:
        origin = module_files.file_for(candidate)
        if origin:
            return origin
    return ""


def _by_name(
    name: str,
    file: str,
    construction: dict[Site, _FieldConstruction],
    defined_in: DefinedIn,
) -> Site:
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
        return Site(name, file)
    candidates = defined_in.files.get(name, [])
    return Site(name, candidates[0] if len(candidates) == 1 else "")


def _inherit_constructors(
    definitions: DefinitionIndex,
    bases: DeclaredBases,
    base_sites: dict[Site, tuple[Site, ...]] | None = None,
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
            for site in definitions.of(subclass)
            if site.kind is DefinitionKind.CLASS and site.file == file
        ]
        if not sites or any(site.signature for site in sites) or not declared:
            continue
        inherited = _nearest_constructor(subclass, file, definitions, placed)
        if not inherited:
            continue
        definitions.replace(
            subclass,
            [
                site.model_copy(update={"signature": f"{subclass}{inherited}"})
                if site.kind is DefinitionKind.CLASS
                and site.file == file
                and not site.signature
                else site
                for site in definitions.of(subclass)
            ],
        )


def _nearest_constructor(
    subclass: str,
    file: str,
    definitions: DefinitionIndex,
    base_sites: dict[Site, tuple[Site, ...]],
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
    for ancestor, origin in _ancestors(subclass, DeclaredBases(), base_sites, file):
        if origin == UNPLACEABLE:
            # The base is shadowed by a conditional we cannot settle.
            # Reading any class of that name is exactly the guess
            # this marker exists to refuse.
            return ""
        for site in definitions.of(ancestor):
            if site.kind is not DefinitionKind.CLASS or not site.signature:
                continue
            if site.takes_nothing:
                # A plain base declares no constructor, so Python keeps
                # walking the MRO. Treating its `Name()` as an answer
                # made `Mixed(NoInit, Base)` take nothing where it
                # takes `Base`\'s arguments (C24, caught by the
                # consumer's own suite).
                continue
            if origin and site.file != origin:
                continue
            return site.signature[site.signature.index("(") :]
    return ""


def _inherit_members(
    definitions: DefinitionIndex,
    bases: DeclaredBases,
    base_sites: dict[Site, tuple[Site, ...]] | None = None,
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
    for qualified, sites in definitions.named():
        owner, dot, suffix = qualified.partition(".")
        if dot and sites:
            members.setdefault(owner, []).append((suffix, sites))

    for subclass in bases.declared:
        for base, _ in _ancestors(subclass, bases, base_sites):
            for suffix, sites in members.get(base, ()):
                member = f"{subclass}.{suffix}"
                if definitions.holds(member):
                    continue
                definitions.replace(
                    member,
                    [
                        site.model_copy(update={"kind": site.kind.as_inherited()})
                        for site in sites
                    ],
                )
