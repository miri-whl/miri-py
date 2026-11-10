"""Following a name across modules to the file that defines it.

Split out of `inheritance.py` for the 700-line cap, along the seam the
reporter drew: placing a base inside one module is one question, and
following a name OUT of the module that merely passed it along is
another.

Both halves here were reported as AA2. `from mypkg import Client`
lands on `mypkg/__init__.py`, which defines nothing and imports the
class from somewhere else; the walk stopped there and fell back to
whichever file defined that name, which in a package defining it more
than once is a wrong answer rather than a missing one. Re-exporting
through `__init__` is how most packages present their public classes,
so this is the ordinary case rather than an unusual one. A star import
is the same problem with the names left implicit.
"""

from __future__ import annotations

import importlib.util

from .aliases import MAX_ALIAS_DEPTH
from .construction import _FieldConstruction
from .imports import STAR_IMPORT, Binding
from .sites import Site
from .tables import ImportTable, ModuleFiles, ModuleImports, StarExports


def through_alternatives(
    name: str,
    alternatives: tuple[Binding, ...],
    imports: ImportTable,
    module_files: ModuleFiles,
    construction: dict[Site, _FieldConstruction],
) -> Site | None:
    """Place a name against each binding of it in turn.

    First the module each alternative names, then that module's own
    import table. A `try`/`except` pair reaches here as two
    alternatives, and the one whose module the package actually
    ships is the one that resolves.

    Args:
        name: The base's resolved name.
        alternatives: The bindings in scope, in preference order.
        imports: File to local name to its bindings.
        module_files: Dotted module to the file holding it.
        construction: (class name, file) to what its body declared.

    Returns:
        (name, file), or None when no alternative places it.
    """
    for binding in alternatives:
        origin = module_files.file_for(binding.module)
        if not origin:
            if not module_files.is_internal(binding.module) and is_installed(
                binding.module
            ):
                # An import from OUTSIDE this package that the
                # environment can satisfy. Python took this branch, so
                # the later alternatives did not run, and the base is
                # external: unplaced here, and matched by name against
                # the known bases instead.
                #
                # Falling through to a `.alt` fallback instead gave a
                # Pydantic model its handler's constructor, which is
                # the optional-dependency idiom answered backwards
                # (reported as AC2).
                #
                # Internal modules are excluded first. A
                # `from .does_not_exist import X` has this package as
                # its top-level name, so the environment satisfies it
                # trivially, and treating that as external made the
                # handler lose a case it should win (AA1's control).
                return None
            continue
        # The name at the SOURCE, which is what the target module
        # defines. `from .alt import Base as Alt` binds `Alt` here and
        # the class is `Base` there, so following the local spelling
        # finds nothing.
        wanted = binding.source or name
        if (wanted, origin) in construction:
            return Site(wanted, origin)
        through = through_module(wanted, origin, imports, module_files, construction)
        if through is not None:
            return through
    return None


def is_installed(module: str) -> bool:
    """Whether this environment can satisfy a module outside the package.

    Checked on the TOP-LEVEL name only, which searches the path and
    runs no package code: `find_spec("pydantic.main")` would import
    `pydantic` to find its submodule, and §5 forbids this consumer
    importing anything it reads.

    Args:
        module: The dotted module an import named.

    Returns:
        True when the top-level name resolves to something installed.
    """
    top = module.partition(".")[0]
    if not top:
        return False
    try:
        return importlib.util.find_spec(top) is not None
    except (ImportError, ValueError):
        # A namespace oddity or a module that raises on lookup. The
        # honest answer is that we cannot say, and the caller then
        # carries on to the next alternative.
        return False


def through_module(
    name: str,
    origin: str,
    imports: ImportTable,
    module_files: ModuleFiles,
    construction: dict[Site, _FieldConstruction],
) -> Site | None:
    """Follow a name through modules that only re-export it.

    `from mypkg import Client` lands on `mypkg/__init__.py`, which
    defines nothing and imports `Client` from somewhere else. The
    chain stopped there and fell through to guessing by name, which
    in a package defining the name more than once is a wrong answer
    rather than a missing one (reported as AA2). Re-exporting through
    `__init__` is how most packages present their public classes.

    Args:
        name: The name to follow.
        origin: The file reached so far.
        imports: File to local name to its bindings.
        module_files: Dotted module to the file holding it.
        construction: (class name, file) to what its body declared.

    Returns:
        (name, file) where the chain ends at a definition, or None.
    """
    seen = {origin}
    current = origin
    # The name CHANGES as the chain is followed. `from ._impl import
    # _Client as Client` in an `__init__` publishes `Client` and the
    # class is `_Client` one module along, so carrying the first
    # spelling the whole way looks for a name that module never
    # defines (reported as AB3). This is the same lesson as Z1, two
    # scopes out: the name at the source is what the next module
    # holds.
    wanted = name
    for _ in range(MAX_ALIAS_DEPTH):
        reached = ""
        renamed = wanted
        for binding in imports.of(current).at(wanted):
            candidate = module_files.file_for(binding.module)
            if candidate and candidate not in seen:
                reached = candidate
                renamed = binding.source or wanted
                break
        if not reached:
            # Nothing re-exports it onward; try the star imports of
            # the module we are standing in.
            return _star_in(wanted, current, imports, module_files, construction, seen)
        if (renamed, reached) in construction:
            return Site(renamed, reached)
        seen.add(reached)
        current = reached
        wanted = renamed
    return None


def through_star(
    name: str,
    here: ModuleImports,
    imports: ImportTable,
    module_files: ModuleFiles,
    construction: dict[Site, _FieldConstruction],
    before: int,
    star_exports: StarExports | None = None,
) -> Site | None:
    """Place a name brought in by `from x import *`.

    A star import binds every public name of the other module, and
    which those are is not knowable from this module alone, so the
    binding is filed under `STAR_IMPORT` and resolved here. Without
    it the name fell through to the bare-name fallback, which picks
    by definition count rather than by what this file imported
    (reported as AA2).

    Args:
        name: The base's resolved name.
        here: This file's bindings.
        imports: File to local name to its bindings.
        module_files: Dotted module to the file holding it.
        construction: (class name, file) to what its body declared.
        before: The declaring class's line.

    Returns:
        (name, file), or None when no star import supplies it.
    """
    stars = here.at(STAR_IMPORT, before)
    exports = star_exports or StarExports()
    # Last star import first: a later one shadows an earlier one.
    for binding in reversed(stars):
        origin = module_files.file_for(binding.module)
        if not origin:
            continue
        if not exports.binds(origin, name):
            # The module DEFINES it but does not export it, so the
            # star never bound it here and an earlier explicit import
            # still stands (reported as AC3).
            continue
        if (name, origin) in construction:
            return Site(name, origin)
        through = through_module(name, origin, imports, module_files, construction)
        if through is not None:
            return through
    return None


def _star_in(
    name: str,
    file: str,
    imports: ImportTable,
    module_files: ModuleFiles,
    construction: dict[Site, _FieldConstruction],
    seen: set[str],
) -> Site | None:
    """One module's star imports, while following a re-export chain.

    A package whose `__init__` says `from .base import *` re-exports
    through a star rather than by name, so the by-name walk finds
    nothing to follow.

    Args:
        name: The name to follow.
        file: The module standing in.
        imports: File to local name to its bindings.
        module_files: Dotted module to the file holding it.
        construction: (class name, file) to what its body declared.
        seen: Files already visited, so a cycle terminates.

    Returns:
        (name, file), or None.
    """
    for binding in reversed(imports.of(file).at(STAR_IMPORT)):
        origin = module_files.file_for(binding.module)
        if not origin or origin in seen:
            continue
        if (name, origin) in construction:
            return Site(name, origin)
    return None
