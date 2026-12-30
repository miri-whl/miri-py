"""The lookup tables a scan builds, each saying what it maps.

Four of these were spelled inline. `dict[str, dict[str, list[Binding]]]`
appeared in six signatures and said only "a mapping of mappings": that
the outer key is a file and the inner one a local name was recorded
nowhere but in the variable's name at each call site.

Two were worse than unreadable. The dotted-module-to-file index and the
local-name-to-source-name alias table are both `dict[str, str]`, with
opposite meanings, so passing either where the other belongs type-checks
and resolves to nothing. That is the same shape as the defect this
package keeps shipping, one step up: not one name standing for two
things, but one TYPE standing for two tables.

Each wrapper is frozen and exposes the question its callers actually
ask, so a lookup reads as a question rather than as indexing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .aliases import StarExport
from .imports import STAR_IMPORT, Binding, bindings_at

if TYPE_CHECKING:
    # Type-only: `construction` imports this module for
    # `DeclaredBases`, so importing `_Definition` from it at run
    # time would be a cycle. Annotations are deferred here, so the
    # name is never looked up.
    from .construction import _Definition


@dataclass(frozen=True)
class ModuleImports:
    """What one module binds, by local name.

    Attributes:
        bindings: Local name to every binding of it, in source order.
            `from x import *` is filed under `STAR_IMPORT`, since the
            names it binds are not knowable from this module alone.
    """

    bindings: dict[str, list[Binding]] = field(default_factory=dict)

    def at(self, name: str, before: int = 0) -> tuple[Binding, ...]:
        """Every alternative binding of one name in scope at a line.

        Args:
            name: The local name.
            before: The line reading it. Zero means no limit.

        Returns:
            The last applicable line's bindings, in source order.
        """
        return bindings_at(self.bindings.get(name, ()), before)

    def stars(self, before: int = 0) -> tuple[Binding, ...]:
        """Every star import in scope at a line, in source order.

        Read with its own rule, not `at`\'s. Bindings filed under one
        name are RIVALS, so `at` keeps the last line\'s and discards
        what an earlier line bound. Stars are not rivals: a module
        writing `from .real import *` and then `from .hidden import *`
        runs both, and each binds the names the other does not export.
        Reading the bucket with the rival rule threw the first star
        away, so a name only the first one exported was looked for in
        the second (reported as AD1). The same bucket, two questions,
        for the fifth time.

        Args:
            before: The line reading them. Zero means no limit.

        Returns:
            Every applicable binding, earliest first. A caller wanting
            shadowing order reverses it, because a later star wins a
            name both of them export.
        """
        stars = self.bindings.get(STAR_IMPORT, ())
        return tuple(entry for entry in stars if entry.is_bound_before(before))


@dataclass(frozen=True)
class ImportTable:
    """Every module's imports, by package-relative file.

    Attributes:
        per_file: File to what that module binds.
    """

    per_file: dict[str, ModuleImports] = field(default_factory=dict)

    def of(self, file: str) -> ModuleImports:
        """One module's imports.

        A file the scan never parsed answers with an empty table
        rather than raising, because an unreadable module is a
        reported outcome rather than an error here.

        Args:
            file: The package-relative module path.

        Returns:
            That module's bindings, empty when it has none.
        """
        return self.per_file.get(file, ModuleImports())


@dataclass(frozen=True)
class ModuleFiles:
    """Which file holds each dotted module.

    Attributes:
        files: Dotted module to its package-relative path.
    """

    files: dict[str, str] = field(default_factory=dict)
    #: This package's own import name. A module under it is INTERNAL
    #: whether or not the scan found a file for it, which is how a
    #: `from .does_not_exist import X` is told from a genuinely
    #: external import.
    root: str = ""

    def is_internal(self, dotted: str) -> bool:
        """Whether a dotted module belongs to this package.

        Args:
            dotted: The module an import named.

        Returns:
            True when it is this package or lives under it. A module
            this package should hold but does not is still internal:
            it is a broken relative import, not somebody else's
            library.
        """
        if not self.root or not dotted:
            return False
        return dotted == self.root or dotted.startswith(f"{self.root}.")

    def file_for(self, dotted: str) -> str:
        """The file one dotted module lives in.

        Args:
            dotted: The module's dotted name.

        Returns:
            The package-relative path, or "" when the package holds
            no such module. The caller distinguishes those: a module
            we did not parse is why a base goes unplaced.
        """
        return self.files.get(dotted, "")

    def first_file_for(self, *candidates: str) -> str:
        """The first candidate module this package actually holds.

        `from pkg import mod` leaves it open whether `mod` is a
        submodule or a name inside `pkg`, and only this index can
        say (reported as Z1). Callers build the candidates in
        preference order and ask once.

        Args:
            candidates: Dotted modules, most specific first.

        Returns:
            The first one's file, or "".
        """
        for candidate in candidates:
            found = self.files.get(candidate, "")
            if found:
                return found
        return ""


@dataclass(frozen=True)
class DefinedIn:
    """Which files define each class name.

    Attributes:
        files: Class name to every file defining it, in scan order.
    """

    files: dict[str, list[str]] = field(default_factory=dict)

    def only_file(self, name: str) -> str:
        """The one file defining a name, when exactly one does.

        Returns "" for an ambiguous name on purpose. Picking the
        first of several is how a class took its namesake's
        constructor, which is the defect this whole table exists
        downstream of.

        Args:
            name: The class name.

        Returns:
            The file, or "" when zero or several define it.
        """
        found = self.files.get(name, [])
        return found[0] if len(found) == 1 else ""


@dataclass(frozen=True)
class DeclaredBases:
    """What each class in one package says it extends, by bare name.

    Attributes:
        declared: Class name to the base names it declares. A nested
            class is keyed by its owner, `Outer.Inner`.
    """

    declared: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def of(self, name: str) -> tuple[str, ...]:
        """The bases one class declares.

        Args:
            name: The class's qualified name.

        Returns:
            The base names, empty when it declares none or is unknown.
        """
        return self.declared.get(name, ())


@dataclass(frozen=True)
class ModulePaths:
    """Every dotted name each file can be reached by.

    One file answers to more than one: `api/alerts.py` is reachable
    as `api.alerts` and, from inside the package, as `alerts`. The
    scan registers a definition under each, because a consumer asks
    by whichever spelling its own imports use.

    Attributes:
        dotted: Package-relative file to its dotted module names.
    """

    dotted: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def of(self, file: str) -> tuple[str, ...]:
        """The dotted names one file answers to.

        Args:
            file: The package-relative module path.

        Returns:
            The dotted names, empty for a file the scan did not read.
        """
        return self.dotted.get(file, ())


@dataclass(frozen=True)
class DefinitionIndex:
    """Every definition the scan found, by the name it answers to.

    One definition is filed under several names: its bare name, and
    each dotted spelling its module can be reached by. A consumer
    reading an api-graph node asks for
    `models.terrain.TerrainScienceCell`, and a bare-name-only index
    answered `not-in-source`, which is what a name that does not
    exist gets (reported as C12).

    Frozen binds the field, not the mapping: four passes fill this in
    and then revise it, attaching a reconstructed constructor to a
    class that had none. That is why the methods below are named for
    what each pass does rather than exposing the dict.

    Attributes:
        sites: Qualified name to every definition of it, in scan
            order. A list rather than one winner because a name
            defined in two files is ordinary, and keeping only the
            first made the alphabetically earliest file answer for
            all of them.
    """

    sites: dict[str, list[_Definition]] = field(default_factory=dict)

    def of(self, name: str) -> list[_Definition]:
        """Every definition one name answers to.

        Args:
            name: The qualified name.

        Returns:
            The definitions, empty when the scan found none.
        """
        return self.sites.get(name, [])

    def holds(self, name: str) -> bool:
        """Whether the scan found any definition of a name.

        Args:
            name: The qualified name.

        Returns:
            True when at least one definition is filed under it.
        """
        return bool(self.sites.get(name))

    def add(self, name: str, definition: _Definition) -> None:
        """File one definition under a name.

        Args:
            name: The qualified name.
            definition: The definition to file.
        """
        self.sites.setdefault(name, []).append(definition)

    def extend(self, name: str, definitions: list[_Definition]) -> None:
        """File several definitions under a name.

        Args:
            name: The qualified name.
            definitions: The definitions to file.
        """
        self.sites.setdefault(name, []).extend(definitions)

    def replace(self, name: str, definitions: list[_Definition]) -> None:
        """Swap what a name answers to.

        Used by the passes that rewrite a definition rather than adding
        one.

        Args:
            name: The qualified name.
            definitions: What the name should answer to now.
        """
        self.sites[name] = definitions

    def sign(self, name: str, file: str, signature: str) -> None:
        """Give a class in one file the constructor a pass reconstructed.

        A class that has a signature already keeps it, so an explicit
        `__init__` wins, and a namesake in another file is left alone.

        Args:
            name: The class's qualified name.
            file: The file it is defined in.
            signature: How it is constructed.
        """
        self.replace(
            name,
            [
                site.signed(signature)
                if site.is_class_in(file) and not site.signature
                else site
                for site in self.of(name)
            ],
        )

    def named(self) -> list[tuple[str, list[_Definition]]]:
        """Every name and its definitions, as a snapshot.

        A list rather than a view, because callers add names while
        iterating and a view would raise.

        Returns:
            (name, definitions) pairs.
        """
        return list(self.sites.items())


@dataclass(frozen=True)
class StarExports:
    """What `from x import *` binds, by the file x lives in.

    Nothing read `__all__`, so a star import placed any name the
    other module merely DEFINED. A module exporting only `Unrelated`
    still shadowed an explicit import of `Base` (reported as AC3).

    Attributes:
        exports: File to the names its `__all__` lists, or None where
            it declares none. None is not the same as empty: no
            `__all__` means the underscore rule, and an empty one
            means the module exports nothing.
    """

    exports: dict[str, StarExport] = field(default_factory=dict)

    def binds(self, file: str, name: str) -> bool | None:
        """Whether a star import of one file binds one name.

        Args:
            file: The module being star-imported.
            name: The name in question.

        Returns:
            True when `__all__` lists it or there is no `__all__` and
            the name is public; False when it is excluded; None when
            the module declares an `__all__` we could not fold, which
            is not the same as having none (reported as AD3).
        """
        export = self.exports.get(file)
        if export is None:
            return not name.startswith("_")
        if not export.readable:
            return None
        if export.names is None:
            return not name.startswith("_")
        return name in export.names
