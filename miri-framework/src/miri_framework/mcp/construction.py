"""Reconstructing how a definition is called, and what it inherits.

Split out of `source.py` when it crossed the ~700-line cap, and along
the seam that was already there: that module decides WHICH file answers
for a name, and this one decides what a name, once found, is declared
as. The two moved together only because they were written together.

Nothing here reads the filesystem. Everything takes an `ast` node and
returns text or a record, so the whole module is testable against a
string of source.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from .aliases import AliasChain, AliasTable
from .bases import _base_name, _written_name
from .fields import (
    EXTRA_PARAMETER,
    DeclaredField,
    FieldStyle,
    allows_extra,
    declared_fields,
)
from .imports import UNPLACEABLE
from .resolution import Resolution, ResolutionEvidence

# Re-exported in the redundant-alias form: these moved down to
# `signatures.py` for the 700-line cap and a dozen modules name
# them here.
from .signatures import BOUND_PARAM as BOUND_PARAM
from .signatures import KEYWORD_ONLY_MARKER as KEYWORD_ONLY_MARKER
from .signatures import DefinitionKind as DefinitionKind
from .signatures import (
    _signature_of,
    declared_type_parameters,
    publishable_kind,
    type_parameter_list,
    without_type_parameters,
)
from .signatures import signatures_agree as signatures_agree
from .sites import Site
from .tables import DeclaredBases, DefinitionIndex

#: The method that gives a class its construction signature.
CONSTRUCTOR: Final[str] = "__init__"
#: The bound parameter a constructor's signature does not show.
#: The bare `*` opening a keyword-only parameter group.
#: Bases whose subclasses are constructed from their annotated fields,
#: by keyword.
KEYWORD_CONSTRUCTED_BASES: Final[frozenset[str]] = frozenset({"BaseModel"})
#: Decorators that build a constructor from the annotated fields, with
#: the parameters positional unless the class says otherwise.
FIELD_CONSTRUCTED_DECORATORS: Final[frozenset[str]] = frozenset(
    {"dataclass", "define", "frozen"}
)
#: The one of those that is the standard library's, whose fields keep
#: their names; the others are attrs'.
DATACLASS_DECORATOR: Final[str] = "dataclass"
#: Bases whose subclasses are not constructed by a caller at all. An
#: enum member is selected, never built: `NodeType()` raises TypeError,
#: so publishing it as the way to call the class is the same invented
#: claim as `Model()` on a model with required fields.
NOT_CONSTRUCTED_BASES: Final[frozenset[str]] = frozenset(
    {"Enum", "StrEnum", "IntEnum", "IntFlag", "Flag", "ReprEnum", "EnumMeta"}
)
#: The decorator argument that makes those parameters keyword-only.
KEYWORD_ONLY_ARGUMENT: Final[str] = "kw_only"
#: How deep a base-class chain is followed. A guard against a cycle in
#: names rather than a real limit: ten is past any real hierarchy.
MAX_INHERITANCE_DEPTH: Final[int] = 10


class _Definition(BaseModel):
    """One statically-located definition.

    Constructed by keyword through the two classmethods below rather
    than positionally: `kind` and `file` are both strings sitting next
    to each other, and a NamedTuple built at three separate call sites
    accepts them in either order without complaint.

    Attributes:
        kind: What was defined.
        file: Package-relative module path.
        line: 1-indexed definition line.
        signature: Reconstructed call signature, or None for a class —
            a class has no single call signature to report.
        type_parameters: The list the source declares, brackets included,
            for a class whose signature a later pass reconstructs.
    """

    model_config = ConfigDict(frozen=True)

    kind: DefinitionKind = Field(default=DefinitionKind.FUNCTION)
    file: str = Field(default="")
    line: int = Field(default=0)
    signature: str | None = Field(default=None)
    type_parameters: str = Field(default="")
    #: True only where `signature` is the synthesised no-argument FACT
    #: for a class that declares no constructor and cannot inherit or
    #: generate one. It answers "how do I construct this" and must NOT
    #: answer "what does this base contribute to a subclass": a plain
    #: class is transparent for constructor lookup, so `Mixed(NoInit,
    #: Base)` takes `Base`\'s constructor and not `NoInit`\'s emptiness.
    #: Reported as C24; the consumer\'s own suite caught the first fix
    #: stopping the inheritance walk at `NoInit`.
    takes_nothing: bool = Field(default=False)

    @classmethod
    def of_class(cls, node: ast.ClassDef, file: str) -> _Definition:
        """The definition record for a class.

        Args:
            node: The class definition.
            file: Package-relative module path.

        Returns:
            The record.
        """
        # A class's signature is how you CONSTRUCT it, which is the
        # question an agent has when it asks about a class at all. This
        # returned none, so every class in a brief read `-` under
        # "declared as". Taken from `__init__` where the source writes
        # one; left empty otherwise rather than inventing `Name()`,
        # which is the producer-side claim that raises ValidationError
        # on every Pydantic model that has required fields.
        initialiser = next(
            (
                member
                for member in node.body
                if isinstance(member, ast.FunctionDef) and member.name == CONSTRUCTOR
            ),
            None,
        )
        if _is_an_enum(node):
            # An enum's `__init__` says how its MEMBERS are defined,
            # never how the class is called: `EnumClass(x)` looks a
            # value up. We published `LearningPathKind(key, title,
            # description)` for a three-value enum, and calling it that
            # way raises ValueError. That is the W1 defect — a
            # published call that does not work — in the one shape
            # nobody had checked, and an agent copies what the brief
            # shows. Nothing is claimed instead.
            return cls(kind=DefinitionKind.CLASS, file=file, line=node.lineno)

        generic = type_parameter_list(declared_type_parameters(node))
        signature = ""
        empty_by_fact = initialiser is None and _takes_nothing(node)
        if empty_by_fact:
            # `Name()` is a FACT here, not the producer's old guess. A
            # class with no `__init__`, no bases and no
            # field-constructing decorator has nothing that could build
            # a constructor, so it takes nothing and `inspect` agrees.
            #
            # Leaving it empty withheld 39 correct signatures on one
            # SDK while the producer's index published them, so the two
            # halves disagreed about the same class in the other
            # direction from C14 (reported as C24). The W1 rule still
            # holds for every class this does not cover: a Pydantic
            # model, a dataclass or anything with a base gets no
            # invented call.
            signature = f"{node.name}{generic}()"
        if initialiser is not None:
            rendered = (
                _Definition.of_callable(
                    initialiser, file, DefinitionKind.METHOD
                ).signature
                or ""
            )
            # `of_callable` names the function; a constructor is named
            # for its class and drops the bound parameter.
            inner = without_type_parameters(rendered).partition("(")[2]
            parameters = inner.rsplit(")", 1)[0].split(", ")
            kept = [part for part in parameters if part.split(":")[0] != BOUND_PARAM]
            signature = f"{node.name}{generic}({', '.join(kept)})"
        return cls(
            kind=DefinitionKind.CLASS,
            file=file,
            line=node.lineno,
            signature=signature,
            type_parameters=generic,
            takes_nothing=empty_by_fact,
        )

    @classmethod
    def of_callable(
        cls,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        file: str,
        kind: DefinitionKind,
    ) -> _Definition:
        """The definition record for a function or method.

        Args:
            node: The definition.
            file: Package-relative module path.
            kind: FUNCTION at module level, METHOD inside a class.

        Returns:
            The record, signature included.
        """
        return cls(
            kind=kind,
            file=file,
            line=node.lineno,
            signature=_signature_of(node, kind),
        )

    def is_class_in(self, file: str) -> bool:
        """Whether this is a class, defined in one file.

        Args:
            file: Package-relative module path.

        Returns:
            True for a class whose definition is in that file.
        """
        return self.kind is DefinitionKind.CLASS and self.file == file

    def signed(self, signature: str) -> _Definition:
        """This definition with a reconstructed signature.

        Args:
            signature: How the class is constructed, as `Name(...)`.

        Returns:
            A copy carrying it, with the type parameters this class declares.
        """
        name, opening, rest = signature.partition("(")
        generic = f"{name}{self.type_parameters}{opening}{rest}"
        return self.model_copy(update={"signature": generic})

    def inherited(self) -> _Definition:
        """This member as a subclass has it.

        Returns:
            A copy whose kind says it was inherited. The file and line stay
            the base's, which is where the member is written.
        """
        return self.model_copy(update={"kind": self.kind.as_inherited()})

    def constructor_parameters(self) -> str:
        """The constructor text a subclass inherits from this class.

        Returns:
            The signature from its opening parenthesis onward; "" when this
            is not a class, or it declares no constructor. A plain base's
            `Name()` counts as none, because Python keeps walking the MRO
            past it: reading it as an answer made `Mixed(NoInit, Base)` take
            nothing where it takes `Base`'s arguments (C24, caught by the
            consumer's own suite).
        """
        if self.kind is not DefinitionKind.CLASS or self.takes_nothing:
            return ""
        if not self.signature:
            return ""
        # A subclass takes the parameters and never the type parameters.
        bare = without_type_parameters(self.signature)
        return bare[bare.index("(") :]

    def as_resolution(
        self, *, definitions: int, reached_by: tuple[str, ...]
    ) -> Resolution:
        """This definition as `resolve` answers with it (§3.6.1).

        Args:
            definitions: How many sites define the name, this one included.
            reached_by: The access paths to the object it belongs to,
                empty when the package constructs it nowhere.

        Returns:
            The resolution of a symbol the source defines.
        """
        return Resolution(
            found=True,
            evidence=ResolutionEvidence.STATIC_SOURCE,
            # Split at the boundary: `kind` carries only what
            # §3.6.1's closed vocabulary defines, and `member_kind`
            # carries the real answer. Emitting `attribute` into a
            # five-value enum made every resolve of a class
            # attribute fail the standard's own schema.
            kind=publishable_kind(self.kind),
            member_kind=self.kind,
            file=self.file,
            line=self.line,
            signature=self.signature,
            # Always present on a resolved symbol, never omitted
            # as a shorthand for one. It was omitted below two,
            # on the reasoning that saying "1" everywhere is
            # noise; the standards maintainers pointed out that
            # this reproduces the mistake §4.1 calls out for
            # `truncated`. An absent count means either "exactly
            # one" or "this surface does not count definitions",
            # and those warrant different trust, which is the
            # argument this field exists to make.
            definitions=definitions,
            # On a FOUND symbol above all: a reader who has the
            # signature still needs to know how to reach the
            # object to call it on (reported as C3).
            reached_by=reached_by or None,
        )


#: Characters a forward reference adds and a resolved annotation does
#: not. `Union['Client', 'X']` and `Union[Client, X]` are one
#: annotation written twice.
class _FieldConstruction(BaseModel):
    """How one class builds its constructor out of its own fields.

    Collected while a module is parsed and used after every module has
    been, because whether a class is keyword-constructed depends on a
    base that may be declared in another file.

    Attributes:
        fields: The constructor parameters the class body declares, in
            declaration order.
        keyword_only: Whether they are passed by keyword.
        decorated: Whether a decorator, rather than a base class, is
            what builds the constructor.
    """

    model_config = ConfigDict(frozen=True)

    fields: tuple[DeclaredField, ...] = Field(default=())
    keyword_only: bool = Field(default=False)
    decorated: bool = Field(default=False)
    #: This class's own declared bases. Carried per definition rather
    #: than looked up by name, because a name may belong to more than
    #: one class in a package.
    bases: tuple[str, ...] = Field(default=())
    #: The same bases as the source wrote them, dotted prefix and
    #: local alias intact, which is what placing one needs.
    written_bases: tuple[str, ...] = Field(default=())
    #: Where each base's module-level assignment chain ends, in the
    #: same order as `bases`. The LOCAL name, which is what the
    #: binding table is keyed by, as distinct from the source name in
    #: `bases` (reported as AB1).
    chained_bases: tuple[AliasChain, ...] = Field(default=())
    #: The line the `class` statement sits on. A name may be bound
    #: more than once in a module, and Python uses whichever binding
    #: comes last before this line.
    line: int = Field(default=0)
    #: Whether the model takes keys it never declared.
    extra_allowed: bool = Field(default=False)


def _is_an_enum(node: ast.ClassDef) -> bool:
    """Whether a class is an enum, so its `__init__` is not its call.

    Args:
        node: The class definition.

    Returns:
        True when any declared base names an enum type. Read from the
        base's last dotted part, so `enum.StrEnum` counts.
    """
    return any(
        _base_name(base).rpartition(".")[2] in NOT_CONSTRUCTED_BASES
        for base in node.bases
    )


def _takes_nothing(node: ast.ClassDef) -> bool:
    """Whether a class provably constructs with no arguments.

    Three conditions, all local to the class statement. No base, so
    nothing it inherits can declare an `__init__` or build one from
    annotations. No decorator, so neither `dataclass` nor `attrs` is
    generating one. The caller has already established there is no
    `__init__` in the body.

    An annotated attribute does NOT disqualify it: on a class with no
    base and no decorator, `x: int` is a class annotation and not a
    constructor parameter.

    Args:
        node: The class definition.

    Returns:
        True when `Name()` is a fact about this class.
    """
    return not node.bases and not node.keywords and not node.decorator_list


def _field_construction(
    node: ast.ClassDef, aliases: AliasTable | None = None
) -> _FieldConstruction:
    """What one class body says about constructing it from its fields.

    A class with no explicit `__init__` is not a class with no
    constructor. Pydantic models and dataclasses build one from the
    annotated fields, and they are most of the surface of a typed SDK:
    470 of one reporter's 1,259 classes answered "how do I call this"
    with a dash (reported against 0.8.7).

    Args:
        node: The class definition.

    Returns:
        Its declared fields and how they are passed.
    """
    decorated = False
    keyword_only = False
    style = FieldStyle.PYDANTIC
    resolved = aliases or AliasTable()
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        named = _base_name(call.func if call is not None else decorator)
        builder = resolved.resolve(named, node.lineno)
        if builder not in FIELD_CONSTRUCTED_DECORATORS:
            continue
        decorated = True
        keyword_only = keyword_only or _says_keyword_only(call)
        style = (
            FieldStyle.DATACLASS if builder == DATACLASS_DECORATOR else FieldStyle.ATTRS
        )
    # As of the class's line, like `chained_bases` below. These two
    # tuples are built four lines apart from the same bases and read
    # the same module-level assignments, and only one of them knew
    # about the line (reported as AD7).
    resolved_bases = tuple(
        resolved.resolve(named, node.lineno)
        for named in (_base_name(base) for base in node.bases)
        if named
    )
    # The bases AS WRITTEN, before `_base_name` takes the tail and
    # before an alias is resolved. `base.Base` and `_B` both reduce to
    # `Base`, and placing a base needs what the source actually said:
    # the module part says which `Base`, and the local name is the key
    # the import table is written under (reported as Y1 and Y2).
    written_bases = tuple(
        text for text in (_written_name(base) for base in node.bases) if text
    )
    chained_bases = tuple(
        # As of the class's own line: an assignment BELOW it rebinds
        # nothing the class could have seen (reported as AC1).
        resolved.chain_for(named, node.lineno) or AliasChain(named, 0)
        for named in (_base_name(base) for base in node.bases)
        if named
    )
    return _FieldConstruction(
        fields=tuple(declared_fields(node, style)),
        keyword_only=keyword_only,
        decorated=decorated,
        bases=resolved_bases,
        written_bases=written_bases,
        chained_bases=chained_bases,
        line=node.lineno,
        extra_allowed=allows_extra(node),
    )


def _says_keyword_only(call: ast.Call | None) -> bool:
    """Whether a decorator call asks for keyword-only parameters.

    Args:
        call: The decorator call, or None when it was written bare.

    Returns:
        True for `@dataclass(kw_only=True)` and the like.
    """
    if call is None:
        return False
    return any(
        keyword.arg == KEYWORD_ONLY_ARGUMENT
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for keyword in call.keywords
    )


def _ancestors(
    subclass: str,
    bases: DeclaredBases,
    sites: dict[Site, tuple[Site, ...]] | None = None,
    start_file: str = "",
) -> list[Site]:
    """Every class one class extends, nearest first.

    Walked per DEFINITION where `sites` placed the base in a file, and
    per name where it could not. The fallback is the old behaviour and
    is still the best available: without resolving imports there is
    nothing to tell two same-named classes apart.

    Args:
        subclass: Where to start.
        bases: Class name to the names of its declared bases.
        sites: (class name, file) to its bases as (name, file) pairs.
            Built from every parsed definition, so it holds the
            starting class whenever the caller knows its file. A
            separate `declared` argument carried the same bases for a
            while and was never the source of an answer: measured over
            744 walks of this package, zero.
        start_file: The file the starting class is defined in.

    Returns:
        Each ancestor as (name, file), nearest first, without the
        class itself and without repeats. The file is "" where the
        base could not be placed, and a caller that needs the right
        definition of an ambiguous name must honour it: collecting a
        base's FIELDS by name alone gave one SDK's class the fields of
        its namesake's base. A name cycle stops at
        `MAX_INHERITANCE_DEPTH`.
    """
    placed = sites or {}
    opening = placed.get(Site(subclass, start_file))
    if opening is None:
        opening = tuple(Site(name, "") for name in bases.of(subclass))

    seen: list[Site] = []
    visited: set[Site] = set()
    frontier = list(opening)
    depth = 0
    while frontier and depth < MAX_INHERITANCE_DEPTH:
        following: list[Site] = []
        for name, file in frontier:
            # Both guards compare the DEFINITION, not the name. They
            # compared bare names, so `class Base(base.Base)` stopped
            # at the first step and reported nothing: a hand-written
            # layer over generated code is usually written exactly
            # that way (reported as Y2). The same walk collects
            # inherited fields and members, so they stopped there too,
            # and an ancestry passing through two classes of one name
            # kept only the first.
            if Site(name, file) in (Site(subclass, start_file), *visited):
                continue
            visited.add(Site(name, file))
            seen.append(Site(name, file))
            inherited = placed.get(Site(name, file)) if file else None
            if inherited is None:
                inherited = tuple(Site(parent, "") for parent in bases.of(name))
            following.extend(inherited)
        frontier = following
        depth += 1
    return seen


def _field_constructors(
    definitions: DefinitionIndex,
    bases: DeclaredBases,
    construction: dict[Site, _FieldConstruction],
    base_sites: dict[Site, tuple[Site, ...]] | None = None,
) -> None:
    """Give each field-constructed class the signature it has.

    Only classes that already have none are touched, so an explicit
    `__init__` always wins. Base fields come first, as both Pydantic
    and `dataclasses` order them, and a field a subclass redeclares
    keeps the subclass's declaration in the base's position.

    Args:
        definitions: Every parsed definition, modified in place.
        bases: Class name to the names of its declared bases.
        construction: (class name, file) to what its body declared.
    """
    for (name, file), own in construction.items():
        ancestors = _ancestors(name, bases, base_sites, file)
        keyword_only = own.keyword_only or any(
            ancestor in KEYWORD_CONSTRUCTED_BASES for ancestor, _ in ancestors
        )
        if not own.decorated and not keyword_only:
            continue
        if any(origin == UNPLACEABLE for _, origin in ancestors):
            # A base we know is shadowed and cannot identify. Its
            # fields come FIRST in the constructor, so rendering
            # without them is a wrong signature rather than a short
            # one (reported as AA1).
            continue
        parameters: dict[str, DeclaredField] = {}
        # The base's OWN file, not this class's. Looking its fields up
        # by name gave a class the fields of a namesake's base.
        lineage = [*reversed(ancestors), (name, file)]
        for source, origin in lineage:
            for declared in _fields_of(source, origin or file, construction):
                parameters[declared.name] = declared
        # A field-built class with nothing left to list takes nothing,
        # and `Name()` is the right answer rather than silence. 128 of
        # one SDK's classes are `openapi-python-client`'s "additional
        # properties" models, whose only field is `init=False`. Their
        # published `Name()` is correct, and withholding ours left
        # `signature_disputed` absent, which means "nothing compared",
        # so a reader could not tell "takes nothing" from "could not
        # tell" (reported as X4).
        # The TAIL of the key, because a nested class is held under
        # its owner, `Owner.Record`, and that is a lookup name rather
        # than a call. Rendering it whole disagreed with `inspect`,
        # disagreed with the nested classes that declare their own
        # `__init__`, and did not parse: `def Owner.Record(...)` is
        # not syntax, so it would have failed the check that every
        # rendered signature parses.
        rendered = (
            f"{name.rpartition('.')[2]}("
            f"{_rendered_parameters(parameters.values(), keyword_only, own.extra_allowed)})"
        )
        definitions.sign(name, file, rendered)


def _rendered_parameters(
    declared: Iterable[DeclaredField],
    keyword_only: bool,
    extra_allowed: bool = False,
) -> str:
    """One class's parameters, ordered so the result is valid Python.

    A parameter with no default may not follow one that has a default,
    so the positional group is emitted first and anything keyword-only
    goes after the bare `*`. attrs sets `kw_only` per FIELD, and
    ignoring that produced `AuthenticatedClient(raise_on_unexpected_status:
    bool = False, token: str, ...)`, which does not parse (reported as
    V2).

    Within each group the declaration order is kept, and a required
    parameter is emitted before an optional one so the positional group
    is callable as written.

    Args:
        declared: The parameters, base-first and de-duplicated.
        keyword_only: Whether the class passes all of them by keyword.

    Returns:
        The text between the parentheses.
    """
    fields = list(declared)
    tail = [EXTRA_PARAMETER] if extra_allowed else []
    if not fields:
        # Never a bare `*`. A keyword-only class with nothing to list
        # rendered `Name(*)`, which does not parse, and the sweep that
        # checks every signature parses is exactly how that would be
        # found.
        return ", ".join(tail)
    if keyword_only:
        return ", ".join([KEYWORD_ONLY_MARKER, *(f.rendered() for f in fields), *tail])
    positional = [f for f in fields if not f.keyword_only]
    by_keyword = [f for f in fields if f.keyword_only]
    ordered = [f for f in positional if not f.default]
    ordered += [f for f in positional if f.default]
    inner = [f.rendered() for f in ordered]
    if by_keyword:
        inner.append(KEYWORD_ONLY_MARKER)
        inner += [f.rendered() for f in by_keyword]
    return ", ".join([*inner, *tail])


def _fields_of(
    name: str, file: str, construction: dict[Site, _FieldConstruction]
) -> tuple[DeclaredField, ...]:
    """One class's own declared fields, preferring the given file.

    Args:
        name: The class name.
        file: The file whose declaration is wanted, where there are
            several of that name.
        construction: (class name, file) to what its body declared.

    Returns:
        Its fields, or () when nothing of that name was parsed.
    """
    here = construction.get(Site(name, file))
    if here is not None:
        return here.fields
    for (other, _), declared in construction.items():
        if other == name:
            return declared.fields
    return ()


def _attribute_signature(name: str, member: ast.stmt) -> str:
    """How the source declares one attribute.

    The annotation is the answer to "what type is this field", which is
    why the attribute is being asked for at all. Rendered from the AST,
    so it is the declaration rather than a description of it.

    Args:
        name: The attribute's name.
        member: The statement declaring it.

    Returns:
        The declaration, e.g. `coverage_class: str | None`.
    """
    if isinstance(member, ast.AnnAssign):
        return f"{name}: {ast.unparse(member.annotation)}"
    # A bare `X = Y` alias is worth spelling out: `ApiParameter` alone
    # says nothing, `ApiParameter = AnalyzedParameter` says what it is.
    # Only a name or dotted name is rendered, because an arbitrary
    # expression could be any size and this goes in a one-line column.
    if isinstance(member, ast.Assign) and isinstance(
        member.value, ast.Name | ast.Attribute
    ):
        return f"{name} = {ast.unparse(member.value)}"
    return name
