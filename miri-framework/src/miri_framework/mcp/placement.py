"""Working out which definition a base class refers to.

Split out of `inheritance.py`, which walks the ancestry this module
places. A base is a name in one file, read at one line, and the answer
is the file whose class it means. `ClassScope` holds where the name is
read from, `PackageTables` holds what the scan knows, and each method
answers one of the readings Python could give the name.

The name is resolved the way Python resolves it: whichever binding
comes LAST before the class statement wins. A module that imports a
class and then rebinds the name to a subclass of it leaves the subclass
bound for everything below, and a fixed preference for either imports
or local definitions gets one of those two cases wrong whichever way it
is fixed (reported as Z2).
"""

from __future__ import annotations

from dataclasses import dataclass

from .aliases import AliasChain
from .construction import _FieldConstruction
from .imports import UNPLACEABLE, Binding, last_binding
from .reexports import (
    is_installed,
    through_alternatives,
    through_module,
    through_star,
)
from .sites import Site
from .tables import DefinedIn, ImportTable, ModuleFiles, ModuleImports, StarExports


@dataclass(frozen=True)
class DeclaredBase:
    """One entry of a class's base list, in its three spellings.

    Attributes:
        written: The base as the source wrote it, prefix intact.
        resolved: The same base with any import alias resolved, which
            is the name at the SOURCE.
        chain: Where this base's module-level assignment chain ends,
            as a LOCAL name. `resolved` is the wrong thing to look up
            in a local binding table (reported as AB1).
    """

    written: str
    resolved: str
    chain: AliasChain

    def is_qualified(self) -> bool:
        """Whether the base was written with a dotted prefix.

        Returns:
            True for `base.Base`, False for `Base`.
        """
        return "." in self.written

    def chained_at(self) -> int:
        """The line that assigned this name, when one did.

        Returns:
            The line, or 0 when no assignment renamed the base.
        """
        return self.chain.line if self.chain.local != self.written else 0


@dataclass(frozen=True)
class PackageTables:
    """What a finished scan knows about one package.

    Attributes:
        construction: Every class to what its body declared.
        imports: File to local name to its bindings.
        module_files: Dotted module to the file holding it.
        star_exports: What each module's `__all__` lists.
        defined_in: Class name to the files defining it.
    """

    construction: dict[Site, _FieldConstruction]
    imports: ImportTable
    module_files: ModuleFiles
    star_exports: StarExports
    defined_in: DefinedIn

    @classmethod
    def of(
        cls,
        construction: dict[Site, _FieldConstruction],
        imports: ImportTable,
        module_files: ModuleFiles,
        star_exports: StarExports,
    ) -> PackageTables:
        """Index the scan's classes by name and hold the tables together.

        Args:
            construction: Every class to what its body declared.
            imports: File to local name to its bindings.
            module_files: Dotted module to the file holding it.
            star_exports: What each module's `__all__` lists.

        Returns:
            The tables.
        """
        by_name: dict[str, list[str]] = {}
        for name, file in construction:
            by_name.setdefault(name, []).append(file)
        return cls(
            construction, imports, module_files, star_exports, DefinedIn(by_name)
        )

    def line_of(self, site: Site) -> int:
        """The line one class statement sits on.

        Args:
            site: The class.

        Returns:
            The line, or 0 when the scan found no such class.
        """
        found = self.construction.get(site)
        return found.line if found is not None else 0

    def by_name(self, name: str, file: str) -> Site:
        """Place a name with nothing but the package's definitions.

        Args:
            name: The class name.
            file: The file referring to it.

        Returns:
            (name, file), with an empty file where it is ambiguous.
        """
        here = Site(name, file)
        if here in self.construction:
            return here
        return Site(name, self.defined_in.only_file(name))

    def through_module(self, name: str, origin: str) -> Site | None:
        """Follow a name through modules that only re-export it.

        Args:
            name: The name to follow.
            origin: The file reached so far.

        Returns:
            Where the chain ends at a definition, or None.
        """
        return through_module(
            name,
            origin,
            self.imports,
            self.module_files,
            self.construction,
            self.star_exports,
        )

    def through_alternatives(
        self, name: str, alternatives: tuple[Binding, ...]
    ) -> Site | None:
        """Place a name against each binding of it in turn.

        Args:
            name: The name.
            alternatives: The bindings in scope, in preference order.

        Returns:
            The definition, or None when no alternative places it.
        """
        return through_alternatives(
            name,
            alternatives,
            self.imports,
            self.module_files,
            self.construction,
            self.star_exports,
        )

    def through_star(self, name: str, here: ModuleImports, before: int) -> Site | None:
        """Place a name brought in by `from x import *`.

        Args:
            name: The base's resolved name.
            here: The importing file's bindings.
            before: The declaring class's line.

        Returns:
            The definition, or None when no star import supplies it.
        """
        return through_star(
            name,
            here,
            self.imports,
            self.module_files,
            self.construction,
            before,
            self.star_exports,
        )


@dataclass(frozen=True)
class ClassScope:
    """Where one class statement reads its bases from.

    Attributes:
        tables: What the scan knows about the package.
        owner: The declaring class. Its own qualified name lets a class
            nested in another see its siblings.
        line: The class statement's line. Bindings at or after it were
            not in scope.
    """

    tables: PackageTables
    owner: Site
    line: int

    @property
    def here(self) -> ModuleImports:
        """The declaring file's bindings."""
        return self.tables.imports.of(self.owner.file)

    def place(self, base: DeclaredBase) -> Site:
        """Which definition one base refers to.

        Args:
            base: The base.

        Returns:
            (name, file), with an empty file where it cannot be placed
            and `UNPLACEABLE` where guessing would be wrong.
        """
        if base.is_qualified():
            return self._qualified(base.written)
        return self._enclosing(base.written) or self._module_level(base)

    def _qualified(self, written: str) -> Site:
        """Place a base written with a dotted prefix.

        A nested class first, because the two readings of a dotted name
        are not distinguishable by spelling and the module reading
        answers for both. `Outer.Inner`, where `Outer` came from
        `base.py`, resolves that module and then takes the tail `Inner`
        from it: in a module that also defines a top-level `Inner`,
        that is a wrong constructor rather than a missing one.

        Args:
            written: The base as the source wrote it.

        Returns:
            The definition, by name alone where nothing else places it.
        """
        nested = self._nested(written)
        if nested is not None:
            return nested
        prefix, _, tail = written.rpartition(".")
        origin = self._module_file(prefix)
        # The module may only re-export the name (reported as AA2), so
        # follow its own import table before guessing.
        through = self.tables.through_module(tail, origin) if origin else None
        return through or self.tables.by_name(tail, self.owner.file)

    def _enclosing(self, written: str) -> Site | None:
        """Place a bare name in the classes around the declaring one.

        A bare name inside a nested class sees the ENCLOSING class's
        namespace before the module's. `class Child(Sibling)` written
        inside `class Shell` binds `Shell.Sibling`, and that shadows a
        module-level `Sibling` entirely. Walked outwards, so a class
        three deep can still name something one level up.

        Args:
            written: The bare name.

        Returns:
            The sibling, or None when no enclosing class holds one.
        """
        around = self.owner.name.rpartition(".")[0]
        while around:
            sibling = Site(f"{around}.{written}", self.owner.file)
            if self._declared_at(sibling):
                return sibling
            around = around.rpartition(".")[0]
        return None

    def _module_level(self, base: DeclaredBase) -> Site:
        """Place a bare name bound at module level.

        Four ways a module-level name can be bound, and Python uses
        whichever the source wrote LAST: a class statement here, an
        import, a module-level assignment, and a star import. Each was
        tried in a fixed order instead, so a later binding lost to an
        earlier one of a different kind: an assignment lost to the
        import it replaced, and a star import lost to the explicit one
        above it (reported as AB6, with AB1 the same mistake for the
        assignment case).

        Args:
            base: The base.

        Returns:
            The definition, by name alone where nothing else places it.
        """
        imported = self.here.at(base.written, self.line)
        stars = self.here.stars(self.line)
        # The LOCAL binding is of the WRITTEN name. `from .base import
        # Base as B` binds `B`, and a `class Base` in the same file
        # binds something else entirely, so treating the two as rival
        # bindings of one name handed the alias to the local class.
        local = Site(base.written, self.owner.file)
        declared_at = self._declared_at(local)
        chained_at = base.chained_at()
        starred_at = stars[0].line if stars else 0
        imported_at = imported[0].line if imported else 0

        latest = max(imported_at, declared_at, chained_at, starred_at)
        found: Site | None = None
        if chained_at and chained_at == latest:
            found = self._through_chain(base.chain)
        if found is None and starred_at and starred_at == latest:
            found = self._through_star(base.resolved)
        if found is None and imported_at and imported_at == latest:
            found = self._through_import(base.resolved, imported)
        if found is None and declared_at:
            found = local
        # Nothing above placed it, so every binding is tried once more
        # in whatever order still has an answer, then the bare name.
        return (
            found
            or self._through_star(base.resolved)
            or self.tables.through_alternatives(base.resolved, imported)
            or self.tables.by_name(base.resolved, self.owner.file)
        )

    def _through_chain(self, chain: AliasChain) -> Site | None:
        """Follow a module-level assignment to its LOCAL endpoint.

        `A = Base` then `class Other(A)` has no binding of `A` to read,
        and following the SOURCE name instead finds whatever this file
        happens to bind by that name, which in a package defining it
        twice is the wrong module's class (reported as AB1).

        A dotted endpoint, `X = alt.Base`, is the same shape as a base
        written `alt.Base`: the prefix says which module and so which
        `Base`. It is placed by the same reader, rather than looked up
        as though `alt.Base` were a bound name.

        Args:
            chain: Where the assignments end.

        Returns:
            The definition, or None when the endpoint places nothing.
        """
        nested = self._nested(chain.local) if "." in chain.local else None
        return nested or self.tables.through_alternatives(
            chain.local, self.here.at(chain.local, self.line)
        )

    def _through_star(self, resolved: str) -> Site | None:
        """Place a name one of this file's star imports supplies.

        Args:
            resolved: The base's resolved name.

        Returns:
            The definition, or None when no star import supplies it.
        """
        return self.tables.through_star(resolved, self.here, self.line)

    def _through_import(
        self, resolved: str, alternatives: tuple[Binding, ...]
    ) -> Site | None:
        """Place a name whose last binding is an import.

        Args:
            resolved: The base's resolved name.
            alternatives: The import's bindings, in preference order.

        Returns:
            The definition, a name marked `UNPLACEABLE` or left without
            a file where a guess would be wrong, or None when the
            import says nothing about this package.
        """
        module_files = self.tables.module_files
        if any(binding.ambiguous for binding in alternatives):
            # Bound here by a conditional this cannot settle, so the
            # name IS shadowed and we still cannot say by what.
            # Guessing by name would be a confident wrong answer
            # (reported as AA1).
            return Site(resolved, UNPLACEABLE)
        placed = self.tables.through_alternatives(resolved, alternatives)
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
        return None

    def _declared_at(self, site: Site) -> int:
        """The line that declared a class, when it ran before this one.

        Args:
            site: The class.

        Returns:
            The line, or 0 when it is unknown or comes later.
        """
        line = self.tables.line_of(site)
        return line if line < self.line else 0

    def _nested(self, written: str) -> Site | None:
        """A dotted base naming a class inside another class.

        Nested classes are registered under the name the source reaches
        them by, `Outer.Inner`, so placing one is a lookup rather than
        a walk. Two ways to reach it: the owner is defined in this same
        file, or the owner was imported and the class lives beside it.

        Args:
            written: The dotted base, prefix intact.

        Returns:
            (qualified name, file), or None when the prefix names no
            class this scan registered.
        """
        local = Site(written, self.owner.file)
        if local in self.tables.construction:
            return local
        # The head may name a CLASS whose owner chain continues, or a
        # MODULE the owner lives in, and nothing in the spelling says
        # which. The class reading is tried first because it is the
        # more specific: `from .base import Outer` writes
        # `Outer.Inner`, and the table holds `Outer.Inner` under the
        # owner's SOURCE name, so an aliased owner import resolves (the
        # Z1 lesson, one scope in).
        head, _, rest = written.partition(".")
        binding = last_binding(self.here.at(head, self.line), 0)
        if binding.module:
            origin = self.tables.module_files.file_for(binding.module)
            imported = Site(f"{binding.name_at_source(head)}.{rest}", origin)
            if imported in self.tables.construction:
                return imported
        return self._nested_in_module(written)

    def _nested_in_module(self, written: str) -> Site | None:
        """A dotted base whose prefix names the module holding it.

        `from . import base` makes `base.Outer.Inner` the written form,
        where `base` is a module and the whole of `Outer.Inner` is the
        owner chain inside it. Resolving the head as a module needs the
        same candidate list `_module_file` uses, and reading the module
        index directly missed it, so this spelling was never placed at
        all (reported as AA3).

        The module part may be ANY number of names, so every split is
        tried rather than just the first: `import fx.base` writes
        `fx.base.Outer.Inner`, where the module is two names and the
        owner chain is the other two. Taking only the first name left
        that spelling unplaced, and with a local namesake it answered
        with the wrong class (reported as AB4). Longest module first,
        because a module path is the more specific reading.

        Args:
            written: The dotted base, prefix intact.

        Returns:
            (qualified name, file), or None when no split names a class.
        """
        parts = written.split(".")
        for cut in range(len(parts) - 1, 0, -1):
            site = Site(".".join(parts[cut:]), self._module_file(".".join(parts[:cut])))
            if site in self.tables.construction:
                return site
        return None

    def _module_file(self, prefix: str) -> str:
        """The file holding the module a dotted base is qualified by.

        `from pkg import mod` records `mod` as coming from `pkg`,
        because that is what the statement says. `mod` is usually the
        SUBMODULE `pkg.mod` rather than a name inside `pkg`, and only
        the package's module list can tell the two apart, so the
        submodule is tried first (reported as Z1).

        Args:
            prefix: The dotted prefix, as written.

        Returns:
            The file, or "" when the prefix names no module we parsed.
        """
        candidates: list[str] = []
        for binding in self.here.at(prefix, self.line):
            # `from pkg import mod as m` makes the module `pkg.mod`,
            # not `pkg.m`, so the name at the source is what to append.
            # Every alternative is offered, so a conditional import
            # resolves to whichever module the package ships.
            candidates.append(f"{binding.module}.{binding.name_at_source(prefix)}")
            candidates.append(binding.module)
        return self.tables.module_files.first_file_for(*candidates, prefix)
