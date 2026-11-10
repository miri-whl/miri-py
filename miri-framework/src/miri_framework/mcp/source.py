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
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import scan_cache
from .bases import _class_bases, classes_in, nested_classes
from .construction import (
    DefinitionKind,
    _ancestors,
    _attribute_signature,
    _Definition,
    _field_construction,
    _field_constructors,
    _FieldConstruction,
)
from .envelope import Resolution, ResolutionEvidence
from .imports import import_aliases, import_sources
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
)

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
            return Resolution(
                found=True,
                evidence=ResolutionEvidence.STATIC_SOURCE,
                kind=hit.kind,
                file=hit.file,
                line=hit.line,
                signature=hit.signature,
                # Always present on a resolved symbol, never omitted
                # as a shorthand for one. It was omitted below two,
                # on the reasoning that saying "1" everywhere is
                # noise; the standards maintainers pointed out that
                # this reproduces the mistake §4.1 calls out for
                # `truncated`. An absent count means either "exactly
                # one" or "this surface does not count definitions",
                # and those warrant different trust, which is the
                # argument this field exists to make.
                definitions=len(sites),
                # On a FOUND symbol above all: a reader who has the
                # signature still needs to know how to reach the
                # object to call it on (reported as C3).
                reached_by=self.reach_for(symbol) or None,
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
        return ()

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
    held = scan_cache.read(stored)
    if held:
        try:
            scan = _SourceScan.model_validate_json(held)
        except ValidationError:
            pass
        else:
            _SCANS[key] = scan
            return scan
    definitions = DefinitionIndex()
    declared_bases: dict[str, tuple[str, ...]] = {}
    edges: dict[str, tuple[tuple[str, str], ...]] = {}
    construction: dict[Site, _FieldConstruction] = {}
    qualified: list[Site] = []
    paths_by_file: dict[str, tuple[str, ...]] = {}
    per_file: dict[str, ModuleImports] = {}
    files_by_module: dict[str, str] = {}
    unreadable = False
    for module in sorted(root.rglob("*.py")):
        if "__pycache__" in module.parts:
            continue
        try:
            tree = ast.parse(module.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            unreadable = True
            continue
        relative = str(module.relative_to(root))
        paths_by_file[relative] = _module_names(root.name, module.relative_to(root))
        for dotted in paths_by_file[relative]:
            files_by_module.setdefault(dotted, relative)
            definitions.add(
                dotted, _Definition(kind=DefinitionKind.MODULE, file=relative, line=1)
            )
        for name, _ in _definitions_in(tree, relative):
            # Deferred, not registered here. A qualified name has to
            # point at the FINAL definition, and the two passes below
            # replace a class's record to attach its reconstructed
            # constructor. Registered in the loop, the qualified form
            # kept the record from before that, so
            # `models.gateways.gateway.LegacyGatewayStats` resolved to
            # the right file and line with an empty signature, which is
            # the one thing the caller asked for (reported as W4).
            # Site order, (name, file). This list held (file, name),
            # the other way round from every other pair in the scan,
            # which is the swap `Site` exists to make impossible.
            qualified.append(Site(name, relative))
        for name, definition in _definitions_in(tree, relative):
            definitions.add(name, definition)
        aliases = import_aliases(tree)
        # The package parts CONTAINING this module, which is what a
        # single leading dot refers to. A generated SDK writes almost
        # every import that way.
        containing = module.relative_to(root).parts[:-1]
        per_file[relative] = ModuleImports(import_sources(tree, root.name, containing))
        for owner, attribute, made in read_attribute_edges(tree):
            edges[owner] = edges.get(owner, ()) + ((attribute, made),)
        for subclass, declared in _class_bases(tree, aliases):
            declared_bases.setdefault(subclass, declared)
        for name, node in classes_in(tree):
            construction[Site(name, relative)] = _field_construction(node, aliases)
    imports = ImportTable(per_file)
    bases = DeclaredBases(declared_bases)
    base_sites = resolve_base_sites(construction, imports, ModuleFiles(files_by_module))
    _field_constructors(definitions, bases, construction, base_sites)
    # After the field pass and before the qualified aliases: a class
    # may inherit its constructor from a base whose own constructor
    # the field pass just built.
    _inherit_constructors(definitions, bases, base_sites)
    _inherit_members(definitions, bases, base_sites)
    _register_qualified(definitions, qualified, ModulePaths(paths_by_file))
    scan = _SourceScan(
        definitions={name: tuple(sites) for name, sites in definitions.named()},
        unreadable=unreadable,
        # The raw mapping, because this field is SERIALISED into the
        # scan cache. A wrapper here would change the cache format
        # for a type that is never read as a table.
        external_bases=declared_bases,
        attribute_edges=edges,
    )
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
