"""Static analysis of an installed package: parse, never import (§5, §3.6.1).

`resolve` answers "does this symbol exist here, and where" by reading and
parsing the source. Nothing in this module imports the package under
examination, so a hostile or broken one is read and never run — which is
why the whole capability lives in its own file rather than as helpers
beside the operations that call it.

The answer is deliberately asymmetric: found means defined at this line;
not-found means only "no static definition", since a surface built at
runtime is invisible to a parser. `_SourceScan` owns that distinction so
no caller can flatten it into a bare boolean.
"""

from __future__ import annotations

import ast
from pathlib import Path, PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import scan_cache
from .aliases import StarExport, exported_names, import_aliases
from .bases import _class_bases, classes_in
from .construction import (
    DefinitionKind,
    _ancestors,
    _Definition,
    _field_construction,
    _field_constructors,
    _FieldConstruction,
)
from .envelope import Resolution, ResolutionEvidence
from .imports import import_sources
from .inheritance import (
    _inherit_constructors,
    _inherit_members,
    resolve_base_sites,
)
from .lookup import NEAR_MATCH_CAP, SEARCH_CAP, owners_of, search_names
from .reachability import attribute_edges as read_attribute_edges
from .reachability import reach_paths
from .sites import Site
from .tables import (
    DeclaredBases,
    DefinitionIndex,
    ImportTable,
    ModuleFiles,
    ModuleImports,
    ModulePaths,
    StarExports,
)
from .walk import _definitions_in

# Re-exported: `DefinitionKind` crosses into the consumer side, which
# reads it to tell an inherited member from a declared one, and the
# dotted path it imports by is this module's.
__all__ = ["DefinitionKind", "same_source_file"]

#: The module whose name is its package, not itself.
PACKAGE_INITIALISER: Final[str] = "__init__"
#: Top-level directories holding shipped sample code. A name defined
#: both here and in the package proper is the same name twice, and the
#: sample is not the one a consumer imports — so it loses the tie when
#: nothing else says which site was meant.
SAMPLE_DIRECTORIES: Final[frozenset[str]] = frozenset({"examples", "templates"})
#: Path separators a publisher may have written.
WINDOWS_SEPARATOR: Final[str] = "\\"
POSIX_SEPARATOR: Final[str] = "/"
#: Path components that name no directory.
EMPTY_COMPONENTS: Final[frozenset[str]] = frozenset({"", ".", POSIX_SEPARATOR})


def _components(path: str) -> tuple[str, ...]:
    """One file path as its directory and file names.

    Args:
        path: A path written by anyone, in either separator.

    Returns:
        Its components, with nothing that names no directory.
    """
    normalised = path.replace(WINDOWS_SEPARATOR, POSIX_SEPARATOR)
    return tuple(
        part for part in PurePosixPath(normalised).parts if part not in EMPTY_COMPONENTS
    )


def same_source_file(declared: str, found: str) -> bool:
    """Whether two module paths name the same file.

    The index's pointer and the scan's path describe one file from
    different roots: a publisher may write `src/pkg/alerts.py` or
    `pkg/alerts.py` for what the scan, rooted at the installed package,
    calls `alerts.py`. They agree when the shorter path's components
    are a tail of the longer's.

    Compared component by component, never as text. A string prefix
    test reads `models/alerts` and `models/alerts_v2.py:9` as the same
    file, which is how a real disagreement reports as agreement
    (reported against 0.8.7).

    A bare filename matching under any directory is deliberately
    allowed. The caller uses this to decide whether to tell a consumer
    the publisher's pointer is wrong, and an imprecise pointer is not
    evidence of that.

    Args:
        declared: The publisher's file pointer.
        found: The package-relative path the scan parsed.

    Returns:
        True when both name the same file, False when either is empty.
    """
    left = _components(declared)
    right = _components(found)
    if not left or not right:
        return False
    shorter, longer = sorted((left, right), key=len)
    return longer[len(longer) - len(shorter) :] == shorter


class _SourceScan(BaseModel):
    """What a static parse of a package found, and whether it saw it all.

    The scan used to return a bare ``(definitions, any_unreadable)``
    pair, with a docstring warning that the caller "must not collapse"
    the two. That warning was doing a type's job: every caller had to
    remember to branch on a flag that is easy to unpack and ignore. The
    branch lives here now, so there is nowhere left to collapse it.

    Attributes:
        definitions: Qualified name to EVERY site defining it, in scan
            order. Held as a list rather than one winner because a name
            defined in two files is ordinary — this package has sixteen
            — and keeping only the first meant the alphabetically
            earliest file answered for all of them. A consumer then
            read `verified-elsewhere` against a pointer that was right,
            because the scan had compared it to a different definition
            (reported against 0.8.7).
        unreadable: Whether any module failed to read or parse.
    """

    model_config = ConfigDict(frozen=True)

    definitions: dict[str, tuple[_Definition, ...]] = Field(default_factory=dict)
    unreadable: bool = Field(default=False)
    #: Package-relative file to what `from it import *` binds: the
    #: names in its `__all__`, or None where it declares none and the
    #: underscore rule applies (reported as AC3).
    star_exports: dict[str, StarExport] = Field(default_factory=dict)
    #: Owner class to the (attribute, constructed class) pairs its
    #: `__init__` assigns, so a reader can be told HOW to reach a
    #: resource and not just that it exists (reported as C3).
    attribute_edges: dict[str, tuple[tuple[str, str], ...]] = Field(
        default_factory=dict
    )
    #: Class name to the bases it declares, kept so a missing member
    #: can be told from one defined in a base this scan never read.
    external_bases: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    def resolve(self, symbol: str, declared_file: str = "") -> Resolution:
        """What this scan can honestly say about one symbol.

        Three outcomes, and the middle one is the reason this is a
        method: when a module could not be parsed, nothing is known
        either way, and reporting "not found" would be a claim the scan
        cannot support.

        Args:
            symbol: The dotted qualified name.
            declared_file: Where the publisher's index says the symbol
                lives, when it says. Used only to choose among sites
                this scan already parsed; never opened, and never
                reported back. A pointer naming a file that defines the
                symbol settles there, so a name defined in several
                files resolves to the one that was meant.

        Returns:
            The resolution.
        """
        sites = self.definitions.get(symbol, ())
        hit = _preferred_site(sites, declared_file)
        if hit is not None:
            return hit.as_resolution(
                definitions=len(sites), reached_by=self.reach_for(symbol)
            )
        if self.unreadable:
            return Resolution(
                found=False, evidence=ResolutionEvidence.MODULE_UNREADABLE
            )
        return Resolution(
            found=False,
            evidence=ResolutionEvidence.NOT_IN_SOURCE,
            may_be_inherited=self._may_be_inherited(symbol) or None,
            # Who declares a member of this name, when the name itself
            # is not at module level. The evidence stays
            # `not-in-source`, which is true of the NAME; what was
            # false was the sentence a reader was shown about it
            # (reported as C1).
            member_owners=self.owners_of(symbol) or None,
            # Only where nothing else was found. A reader who got an
            # owner has their answer; one who got neither needs a way
            # forward rather than a dead end (reported as C2).
            # How to reach the thing, beside what it is called.
            reached_by=self.reach_for(symbol) or None,
            near_matches=(
                None
                if self.owners_of(symbol)
                else self.search(symbol, cap=NEAR_MATCH_CAP) or None
            ),
        )

    def _may_be_inherited(self, symbol: str) -> bool:
        """Whether a missing member could live outside this package.

        `YourModel.model_dump` is defined by `pydantic.BaseModel`, and
        no reading of this package's source will show it. That came
        back `not-in-source`, which is also what a name nobody defined
        anywhere gets, so a consumer could not tell "absent" from
        "somewhere I cannot see" (reported as C12).

        True needs three things: the symbol names a member, the owner
        is defined here, and the owner reaches a base this scan never
        parsed. All three are facts the scan already holds.

        Args:
            symbol: The dotted qualified name that was not found.

        Returns:
            True when the member may exist outside this package.
        """
        owner, dot, _ = symbol.rpartition(".")
        if not dot or not owner:
            return False
        if not self.definitions.get(owner):
            return False
        # The whole ancestry, not the direct bases. `NotFoundError`
        # extends the package's own error base, which extends
        # `Exception`; the member a caller asks about lives at the far
        # end of that chain, so stopping at the first hop answered
        # "no" for exactly the hierarchies this exists to describe.
        reachable = _ancestors(owner, DeclaredBases(self.external_bases))
        return any(not self.definitions.get(name) for name, _ in reachable)

    def is_ambiguous(self, symbol: str) -> bool:
        """Whether several files define this name.

        Exists so a caller can pay for a pointer lookup only where one
        would change the answer. For a name defined once — nearly all
        of them — reading the publisher's manifest to disambiguate
        would be a megabyte of JSON parsed to confirm the obvious.

        Args:
            symbol: The dotted qualified name.

        Returns:
            True when the scan parsed more than one definition of it.
        """
        return len(self.definitions.get(symbol, ())) > 1

    def owners_of(self, bare: str) -> tuple[str, ...]:
        """Every class that declares a member of this bare name.

        A lookup by bare name searches module-level names, so asking
        for a METHOD got `not-in-source`, which a reader is told means
        the source defines no such name. For `create_tenant_alert`,
        declared on two resource classes of one SDK, that sentence was
        false and it is the sentence that ends an agent's search
        (reported as C1 by a consuming agent).

        The evidence vocabulary is closed by §3.6.1, so this cannot
        become a fourth value. It answers a different question
        instead: not "is this name defined" but "who declares a member
        called this", which is what the reader actually wanted.

        Args:
            bare: The member's own name, undotted.

        Returns:
            Each owner as the shortest qualified name that reaches the
            member, in alphabetical order.
        """
        return owners_of(bare, self.definitions)

    def reach_for(self, symbol: str) -> tuple[str, ...]:
        """How a caller gets hold of the thing a symbol belongs to.

        A signature says how to CALL something and not how to reach
        it. For an SDK that hangs resources off attributes those are
        different questions, and an agent that knew
        `TypedAlertResource.create_tenant_alert` existed still did not
        know to write `client.typed.alerts` (reported as C3).

        Args:
            symbol: A class, or a member of one.

        Returns:
            Dotted access paths, shortest first, empty where nothing
            in the package constructs the owner.
        """
        owner = symbol.rpartition(".")[2]
        for candidate in (symbol, owner, symbol.rpartition(".")[0]):
            if not candidate:
                continue
            found = reach_paths(candidate.rpartition(".")[2], self.attribute_edges)
            if found:
                return found
        # Nothing constructs the owner, which is the normal shape for a
        # MIXIN: it exists to be inherited. A reader asking about
        # `DeviceHealthOpsMixin.put_activity_profile_batch` got the
        # method's signature and no route to it, and had to spend a
        # fourth query guessing which resource class mixes it in
        # (reported as C23). The classes that inherit it ARE reachable,
        # and their paths reach the method too.
        return self._reached_through_subclasses(symbol.rpartition(".")[0] or owner)

    def _reached_through_subclasses(self, owner: str) -> tuple[str, ...]:
        """Paths to the classes that inherit from an unconstructed owner.

        Args:
            owner: The declaring class, typically a mixin.

        Returns:
            Dotted paths, shortest first, for every class in this
            package that declares `owner` as a base and is itself
            reachable. Empty when none is.
        """
        if not owner:
            return ()
        found: set[str] = set()
        for subclass, bases in self.external_bases.items():
            if owner not in bases:
                continue
            # The subclass's own route, which reaches the inherited
            # member as well. One level only: a mixin of a mixin is a
            # shape to report honestly rather than to guess through.
            found.update(reach_paths(subclass, self.attribute_edges))
        return tuple(sorted(found, key=lambda path: (path.count("."), path)))

    def search(self, text: str, cap: int = SEARCH_CAP) -> tuple[str, ...]:
        """Names that look like what the caller asked for.

        `--query` answered an exact-name question only, so a reader
        who did not already know the name got "no such name" and no
        way forward, while the MCP `api_index` operation beside it
        searched (reported as C2).

        Args:
            text: What the caller asked for.
            cap: The most names to return.

        Returns:
            Matching names, shortest first.
        """
        return search_names(text, self.definitions, cap)


#: Parsed scans, by package root and the fingerprint of its sources.
#: Parsing is the expensive half of `resolve` by three orders of
#: magnitude, and a brief resolves a dozen symbols from one package:
#: twelve full parses of a 220-module package is sixteen seconds, which
#: is most of the eleven-to-twelve-second answers the field reported
#: (C14, against 0.8.7).
_SCANS: dict[tuple[str, tuple[int, float]], _SourceScan] = {}


def _fingerprint(root: Path) -> tuple[int, float]:
    """A cheap token that changes when the package's source does.

    Keyed on rather than cached blindly because the MCP server holds
    one provider for a whole session, and a package can be reinstalled
    under it. Stat-walking 220 modules costs five milliseconds against
    the 1.35 seconds parsing them costs, so correctness here is nearly
    free.

    Args:
        root: The installed package directory.

    Returns:
        (module count, newest modification time).
    """
    count = 0
    newest = 0.0
    for module in root.rglob("*.py"):
        if "__pycache__" in module.parts:
            continue
        count += 1
        try:
            newest = max(newest, module.stat().st_mtime)
        except OSError:
            continue
    return count, newest


class _Gathered:
    """What each module of one package said, before the passes that join them.

    Attributes:
        root: The installed package directory.
        definitions: Every definition, by name.
        declared_bases: Class name to the bases it declares.
        edges: Owner class to the attributes its `__init__` constructs.
        star_exports: File to what a star import of it binds.
        construction: What each class's own fields say about building it.
        qualified: Each definition's site, in scan order.
        paths_by_file: File to the dotted names its module answers to.
        per_file: File to what its imports bind.
        files_by_module: Dotted module name to its file.
        unreadable: Whether any module failed to read or parse.
    """

    def __init__(self, root: Path) -> None:
        """Start with nothing read.

        Args:
            root: The installed package directory.
        """
        self.root = root
        self.definitions = DefinitionIndex()
        self.declared_bases: dict[str, tuple[str, ...]] = {}
        self.edges: dict[str, tuple[tuple[str, str], ...]] = {}
        self.star_exports: dict[str, StarExport] = {}
        self.construction: dict[Site, _FieldConstruction] = {}
        self.qualified: list[Site] = []
        self.paths_by_file: dict[str, tuple[str, ...]] = {}
        self.per_file: dict[str, ModuleImports] = {}
        self.files_by_module: dict[str, str] = {}
        self.unreadable = False

    def read(self, module: Path) -> None:
        """Parse one module and file what it says.

        Args:
            module: The module's path.
        """
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            self.unreadable = True
            return
        inner = module.relative_to(self.root)
        relative = str(inner)
        self._file_module(inner)
        for name, definition in _definitions_in(tree, relative):
            # Deferred, not registered here. A qualified name has to
            # point at the FINAL definition, and the passes in `joined`
            # replace a class's record to attach its reconstructed
            # constructor. Registered in the loop, the qualified form
            # kept the record from before that, so
            # `models.gateways.gateway.LegacyGatewayStats` resolved to
            # the right file and line with an empty signature, which is
            # the one thing the caller asked for (reported as W4).
            # Site order, (name, file). This list held (file, name),
            # the other way round from every other pair in the scan,
            # which is the swap `Site` exists to make impossible.
            self.qualified.append(Site(name, relative))
            self.definitions.add(name, definition)
        # The package parts CONTAINING this module, which is what a
        # single leading dot refers to. A generated SDK writes almost
        # every import that way.
        containing = inner.parts[:-1]
        self.per_file[relative] = ModuleImports(
            import_sources(tree, self.root.name, containing)
        )
        self.star_exports[relative] = exported_names(tree)
        for owner, attribute, made in read_attribute_edges(tree):
            self.edges[owner] = self.edges.get(owner, ()) + ((attribute, made),)
        aliases = import_aliases(tree)
        for subclass, declared in _class_bases(tree, aliases):
            self.declared_bases.setdefault(subclass, declared)
        for name, node in classes_in(tree):
            self.construction[Site(name, relative)] = _field_construction(node, aliases)

    def _file_module(self, inner: Path) -> None:
        """File one module under the dotted names it answers to.

        Args:
            inner: The module's path relative to the package root.
        """
        relative = str(inner)
        self.paths_by_file[relative] = _module_names(self.root.name, inner)
        for dotted in self.paths_by_file[relative]:
            self.files_by_module.setdefault(dotted, relative)
            self.definitions.add(
                dotted, _Definition(kind=DefinitionKind.MODULE, file=relative, line=1)
            )

    def joined(self) -> _SourceScan:
        """The scan, once what a class inherits is attached to it.

        Returns:
            The scan.
        """
        bases = DeclaredBases(self.declared_bases)
        base_sites = resolve_base_sites(
            self.construction,
            ImportTable(self.per_file),
            ModuleFiles(self.files_by_module, self.root.name),
            StarExports(self.star_exports),
        )
        _field_constructors(self.definitions, bases, self.construction, base_sites)
        # After the field pass and before the qualified aliases: a class
        # may inherit its constructor from a base whose own constructor
        # the field pass just built.
        _inherit_constructors(self.definitions, bases, base_sites)
        _inherit_members(self.definitions, bases, base_sites)
        _register_qualified(
            self.definitions, self.qualified, ModulePaths(self.paths_by_file)
        )
        return _SourceScan(
            definitions={
                name: tuple(sites) for name, sites in self.definitions.named()
            },
            unreadable=self.unreadable,
            # The raw mapping, because this field is SERIALISED into the
            # scan cache. A wrapper here would change the cache format
            # for a type that is never read as a table.
            external_bases=self.declared_bases,
            attribute_edges=self.edges,
            star_exports=self.star_exports,
        )


def _restored(stored: Path) -> _SourceScan | None:
    """The scan an earlier process left on disk.

    Args:
        stored: Where it would be.

    Returns:
        The scan, or None when there is none that can be read.
    """
    held = scan_cache.read(stored)
    if not held:
        return None
    try:
        return _SourceScan.model_validate_json(held)
    except ValidationError:
        return None


def _scan_source(root: Path) -> _SourceScan:
    """Every qualified name the package defines, by static parse.

    Reads and parses; never imports (§5). Keys are the qualified names
    `api_index` and api-graph nodes use — ``Greeter``, ``Greeter.greet``.

    Args:
        root: The installed package directory.

    Returns:
        The scan.
    """
    fingerprint = _fingerprint(root)
    key = (str(root), fingerprint)
    cached = _SCANS.get(key)
    if cached is not None:
        return cached
    # Between processes, not just within one. The in-memory cache above
    # makes a second call in one MCP session free and does nothing for
    # the CLI, which parses the whole package to settle a dozen symbols
    # and then exits (reported as V8).
    stored = scan_cache.cache_path(root, fingerprint)
    restored = _restored(stored)
    if restored is not None:
        _SCANS[key] = restored
        return restored
    gathered = _Gathered(root)
    for module in sorted(root.rglob("*.py")):
        if "__pycache__" not in module.parts:
            gathered.read(module)
    scan = gathered.joined()
    # Only this root's latest scan is kept. The entries are large, a
    # session reads a handful of packages, and an unbounded cache in a
    # long-lived server is a leak rather than an optimisation.
    for previous in [entry for entry in _SCANS if entry[0] == key[0]]:
        del _SCANS[previous]
    _SCANS[key] = scan
    scan_cache.write(stored, scan.model_dump_json())
    return scan


def _register_qualified(
    definitions: DefinitionIndex,
    qualified: list[Site],
    module_paths: ModulePaths,
) -> None:
    """File each definition under its module path as well as its name.

    A consumer reading an api-graph node or an import line asks for
    `models.terrain.TerrainScienceCell`, and a bare-name registration
    answered `not-in-source`, which is also what a name that does not
    exist gets (reported as C12). The qualified form is also the only
    way to reach the second of two classes sharing a name, which this
    SDK has seventeen of.

    Run after the derived passes so the qualified name points at the
    record those passes produced rather than the one that existed
    before them.

    Args:
        definitions: Every parsed definition, modified in place.
        qualified: (file, name) for each definition, in scan order.
        module_paths: File to the dotted names that module answers to.
    """
    for name, file in qualified:
        sites = [site for site in definitions.of(name) if site.file == file]
        if not sites:
            continue
        for dotted in module_paths.of(file):
            definitions.extend(f"{dotted}.{name}", sites)


def _preferred_site(
    sites: tuple[_Definition, ...], declared_file: str
) -> _Definition | None:
    """Which of several definitions of one name the caller meant.

    Args:
        sites: Every parsed definition of the name, in scan order.
        declared_file: The publisher's pointer, or "" when there is
            none.

    Returns:
        The chosen definition, or None when the name was not defined.
    """
    if not sites:
        return None
    for site in sites:
        if declared_file and same_source_file(declared_file, site.file):
            return site
    # Nothing said which. Shipped sample code defines names that shadow
    # the ones a consumer imports, and `examples/` sorts before most
    # package directories, so first-in-scan-order handed the sample to
    # every caller.
    for site in sites:
        if not _is_sample(site.file):
            return site
    return sites[0]


def _is_sample(file: str) -> bool:
    """Whether a path sits under a shipped sample directory.

    Args:
        file: A package-relative module path.

    Returns:
        True when its first component names sample code.
    """
    components = _components(file)
    return bool(components) and components[0] in SAMPLE_DIRECTORIES


def _module_names(package: str, relative: Path) -> tuple[str, ...]:
    """The dotted names one module file answers to.

    The index files a module under its fully-qualified path, so that is
    the name a consumer asks for. The path without the package prefix
    is registered too, because a publisher may file it either way and
    both describe the same file.

    `__init__.py` names the package directory containing it rather than
    a module called `__init__`.

    Args:
        package: The installed package's import name.
        relative: The module's path relative to the package root.

    Returns:
        The dotted names, longest first, without duplicates.
    """
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == PACKAGE_INITIALISER:
        parts.pop()
    inner = ".".join(parts)
    qualified = f"{package}.{inner}" if inner else package
    return (qualified,) if not inner else (qualified, inner)
