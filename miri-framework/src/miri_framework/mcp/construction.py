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
from collections.abc import Iterator
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

#: The method that gives a class its construction signature.
CONSTRUCTOR: Final[str] = "__init__"
#: The bound parameter a constructor's signature does not show.
BOUND_PARAM: Final[str] = "self"
#: The bare `*` opening a keyword-only parameter group.
KEYWORD_ONLY_MARKER: Final[str] = "*"
#: Class-body names that are never constructor parameters.
NON_FIELD_NAMES: Final[frozenset[str]] = frozenset({"model_config"})
#: The annotation prefix marking a class-level binding, not a field.
CLASS_VAR_PREFIX: Final[str] = "ClassVar"
#: Bases whose subclasses are constructed from their annotated fields,
#: by keyword.
KEYWORD_CONSTRUCTED_BASES: Final[frozenset[str]] = frozenset({"BaseModel"})
#: Decorators that build a constructor from the annotated fields, with
#: the parameters positional unless the class says otherwise.
FIELD_CONSTRUCTED_DECORATORS: Final[frozenset[str]] = frozenset(
    {"dataclass", "define", "frozen"}
)
#: Bases whose subclasses are not constructed by a caller at all. An
#: enum member is selected, never built: `NodeType()` raises TypeError,
#: so publishing it as the way to call the class is the same invented
#: claim as `Model()` on a model with required fields.
NOT_CONSTRUCTED_BASES: Final[frozenset[str]] = frozenset(
    {"Enum", "StrEnum", "IntEnum", "IntFlag", "Flag", "ReprEnum", "EnumMeta"}
)
#: The decorator argument that makes those parameters keyword-only.
KEYWORD_ONLY_ARGUMENT: Final[str] = "kw_only"
#: The field declarators that wrap a default rather than being one.
FIELD_DECLARATORS: Final[frozenset[str]] = frozenset({"Field", "field"})
#: Their arguments that carry a default, and the one that defers it.
DEFAULT_ARGUMENT: Final[str] = "default"
DEFAULT_FACTORY_ARGUMENT: Final[str] = "default_factory"
#: How much of a default is rendered before it stops being readable
#: in a one-line call and starts being the field's documentation.
MAX_DEFAULT_LENGTH: Final[int] = 32
ELLIPSIS: Final[str] = "..."
#: How deep a base-class chain is followed. A guard against a cycle in
#: names rather than a real limit: ten is past any real hierarchy.
MAX_INHERITANCE_DEPTH: Final[int] = 10


class DefinitionKind(StrEnum):
    """What a statically-located definition is.

    A closed set, so an enum: `kind` reaches the caller inside a
    `resolve` envelope, and a typo in a bare string would ship.
    """

    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    #: A module. The index files these under their dotted path, and
    #: nothing registered them, so every `type: module` entry a
    #: publisher declared came back "the installed source defines no
    #: such name" — while the same tool cited files from those very
    #: modules in other answers. Worse, they landed in the same
    #: `unverified` bucket as a genuine phantom symbol, so the signal
    #: meant to catch a lying publisher was diluted by false positives
    #: on this project's own package (reported against 0.8.6).
    MODULE = "module"
    #: A module-level binding: a constant, a sentinel, a configured
    #: default. Distinguished from ATTRIBUTE so a consumer can tell a
    #: name it imports from one it reads off an instance.
    CONSTANT = "constant"
    #: A member a class gets from a base rather than declaring. Kept
    #: distinct from the direct kinds so a consumer can see that the
    #: file and line point at the BASE, which is also why the caller
    #: must not read the differing file as the publisher pointing at
    #: the wrong place. Every inherited field came back "the installed
    #: source defines no such name" until these existed, because the
    #: scan only ever looked in the class's own body (reported against
    #: 0.8.7).
    INHERITED_METHOD = "inherited-method"
    INHERITED_ATTRIBUTE = "inherited-attribute"
    #: An annotated or assigned class attribute. Added because a field
    #: that EXISTS answered `not-in-source`, the same answer a name that
    #: does not exist gets, so a consumer could not tell "absent" from
    #: "not supported". For a package of Pydantic models the fields are
    #: the thing you came for (reported against 0.8.6).
    ATTRIBUTE = "attribute"

    def as_inherited(self) -> DefinitionKind:
        """The same kind, seen from a subclass that inherits it.

        Returns:
            The inherited counterpart, or this kind unchanged where
            there is none — a nested class a subclass inherits is
            still a class, declared where it is declared.
        """
        if self is DefinitionKind.METHOD:
            return DefinitionKind.INHERITED_METHOD
        if self is DefinitionKind.ATTRIBUTE:
            return DefinitionKind.INHERITED_ATTRIBUTE
        return self

    def is_inherited(self) -> bool:
        """Whether this kind was reached through a base class.

        Returns:
            True for the inherited counterparts.
        """
        return self in (
            DefinitionKind.INHERITED_METHOD,
            DefinitionKind.INHERITED_ATTRIBUTE,
        )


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
    """

    model_config = ConfigDict(frozen=True)

    kind: DefinitionKind = Field(default=DefinitionKind.FUNCTION)
    file: str = Field(default="")
    line: int = Field(default=0)
    signature: str | None = Field(default=None)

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
        signature = ""
        if initialiser is not None:
            rendered = (
                _Definition.of_callable(
                    initialiser, file, DefinitionKind.METHOD
                ).signature
                or ""
            )
            # `of_callable` names the function; a constructor is named
            # for its class and drops the bound parameter.
            inner = rendered.partition("(")[2]
            parameters = inner.rsplit(")", 1)[0].split(", ")
            kept = [part for part in parameters if part.split(":")[0] != BOUND_PARAM]
            signature = f"{node.name}({', '.join(kept)})"
        return cls(
            kind=DefinitionKind.CLASS,
            file=file,
            line=node.lineno,
            signature=signature,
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


def _signature_of(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    kind: DefinitionKind = DefinitionKind.FUNCTION,
) -> str:
    """Reconstruct a readable call signature from the AST.

    Args:
        node: The function or method definition.
        kind: What is being defined. A METHOD drops its bound first
            parameter; a FUNCTION keeps every one it declares.

    Returns:
        ``name(arg: ann = default, ...) -> ret``, annotations included
        where the source carries them, keyword-only group included.
    """
    arguments = node.args
    rendered: list[str] = []
    positional = list(arguments.posonlyargs) + list(arguments.args)
    defaults = list(arguments.defaults)
    offset = len(positional) - len(defaults)
    for index, argument in enumerate(positional):
        # The bound parameter is dropped for a METHOD only. This read
        # the NAME, so a module-level function whose first parameter
        # happens to be called `cls` lost a real, required argument:
        # `attach_generated_interop(cls: Any)` rendered as `()`
        # (reported against 0.8.7). What makes a parameter implicit is
        # where the function is defined, not what it is called.
        if index == 0 and kind is DefinitionKind.METHOD:
            continue
        text = argument.arg
        if argument.annotation is not None:
            text += f": {ast.unparse(argument.annotation)}"
        if index >= offset:
            text += f" = {ast.unparse(defaults[index - offset])}"
        rendered.append(text)
    if arguments.vararg is not None:
        rendered.append(f"*{arguments.vararg.arg}")
    # Keyword-only parameters were not rendered at all, so a signature
    # dropped them silently and the call it showed raised TypeError on
    # the ones that are required — `ConditionAlertRefusedError(message:
    # str)` for a constructor that demands `*, alert_id: int`. That is
    # the same invented-form-that-raises defect this reconstruction was
    # written to remove, in the half it did not cover.
    if arguments.kwonlyargs and arguments.vararg is None:
        # The bare `*` that opens the keyword-only group. Without it the
        # rendering is not the declaration that was written.
        rendered.append(KEYWORD_ONLY_MARKER)
    for argument, fallback in zip(
        arguments.kwonlyargs, arguments.kw_defaults, strict=True
    ):
        text = argument.arg
        if argument.annotation is not None:
            text += f": {ast.unparse(argument.annotation)}"
        # `kw_defaults` carries None for a keyword-only parameter with
        # no default, which is a required one.
        if fallback is not None:
            text += f" = {ast.unparse(fallback)}"
        rendered.append(text)
    if arguments.kwarg is not None:
        rendered.append(f"**{arguments.kwarg.arg}")
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{node.name}({', '.join(rendered)}){returns}"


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

    fields: tuple[str, ...] = Field(default=())
    keyword_only: bool = Field(default=False)
    decorated: bool = Field(default=False)


def _field_construction(node: ast.ClassDef) -> _FieldConstruction:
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
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        named = _base_name(call.func if call is not None else decorator)
        if named not in FIELD_CONSTRUCTED_DECORATORS:
            continue
        decorated = True
        keyword_only = keyword_only or _says_keyword_only(call)
    return _FieldConstruction(
        fields=tuple(_declared_fields(node)),
        keyword_only=keyword_only,
        decorated=decorated,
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


def _declared_fields(node: ast.ClassDef) -> Iterator[str]:
    """The constructor parameters one class body declares.

    Only annotated assignments count, which is what both Pydantic and
    `dataclasses` read. A `ClassVar`, a private name and the Pydantic
    configuration block are declared the same way and are not fields.

    Args:
        node: The class definition.

    Yields:
        Each parameter as the source declares it, in order.
    """
    for member in node.body:
        if not isinstance(member, ast.AnnAssign) or member.annotation is None:
            continue
        if not isinstance(member.target, ast.Name):
            continue
        name = member.target.id
        if name.startswith("_") or name in NON_FIELD_NAMES:
            continue
        annotation = ast.unparse(member.annotation)
        if annotation.startswith(CLASS_VAR_PREFIX):
            continue
        rendered = f"{name}: {annotation}"
        default = _default_text(member.value)
        if default:
            rendered += f" = {default}"
        yield rendered


def _default_text(value: ast.expr | None) -> str:
    """What a field's declared default is worth showing as.

    `Field(...)` is a declarator, not a value: it wraps the default
    alongside a description, a pattern and anything else the publisher
    documented. Unparsed whole, one signature ran past five hundred
    characters and the call it was meant to show was no longer legible
    in it. What a caller needs from this position is whether the
    parameter may be omitted, and with what.

    Args:
        value: The declared default, or None where there is none.

    Returns:
        The text to print after `= `, or "" for a required parameter.
    """
    if value is None:
        return ""
    if isinstance(value, ast.Call) and _base_name(value.func) in FIELD_DECLARATORS:
        for keyword in value.keywords:
            if keyword.arg == DEFAULT_ARGUMENT:
                return _shortened(ast.unparse(keyword.value))
            if keyword.arg == DEFAULT_FACTORY_ARGUMENT:
                return _shortened(f"{ast.unparse(keyword.value)}()")
        # `Field(...)` and a bare `Field()` both declare a parameter
        # that must be passed, so neither renders a default.
        return ""
    return _shortened(ast.unparse(value))


def _shortened(text: str) -> str:
    """One default, cut to something a call can carry.

    Args:
        text: The unparsed default.

    Returns:
        The text, or its first characters and an ellipsis.
    """
    if len(text) <= MAX_DEFAULT_LENGTH:
        return text
    return text[:MAX_DEFAULT_LENGTH] + ELLIPSIS


def _field_constructors(
    definitions: dict[str, list[_Definition]],
    bases: dict[str, tuple[str, ...]],
    construction: dict[tuple[str, str], _FieldConstruction],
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
        ancestors = _ancestors(name, bases)
        keyword_only = own.keyword_only or any(
            ancestor in KEYWORD_CONSTRUCTED_BASES for ancestor in ancestors
        )
        if not own.decorated and not keyword_only:
            continue
        parameters: dict[str, str] = {}
        for source in [*reversed(ancestors), name]:
            for declared in _fields_of(source, file, construction):
                parameters[declared.split(":", 1)[0].strip()] = declared
        if not parameters:
            continue
        inner = list(parameters.values())
        if keyword_only:
            inner.insert(0, KEYWORD_ONLY_MARKER)
        rendered = f"{name}({', '.join(inner)})"
        definitions[name] = [
            site.model_copy(update={"signature": rendered})
            if site.kind is DefinitionKind.CLASS
            and site.file == file
            and not site.signature
            else site
            for site in definitions.get(name, [])
        ]


def _fields_of(
    name: str, file: str, construction: dict[tuple[str, str], _FieldConstruction]
) -> tuple[str, ...]:
    """One class's own declared fields, preferring the given file.

    Args:
        name: The class name.
        file: The file whose declaration is wanted, where there are
            several of that name.
        construction: (class name, file) to what its body declared.

    Returns:
        Its fields, or () when nothing of that name was parsed.
    """
    here = construction.get((name, file))
    if here is not None:
        return here.fields
    for (other, _), declared in construction.items():
        if other == name:
            return declared.fields
    return ()


def _class_bases(tree: ast.Module) -> Iterator[tuple[str, tuple[str, ...]]]:
    """What each top-level class in one module says it extends.

    Only the base's NAME is taken, never where it was imported from.
    This scan is keyed by bare qualified name throughout, so a base is
    matched the same way every other symbol is.

    Args:
        tree: The parsed module.

    Yields:
        (class name, base names) for each class that declares one.
    """
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        declared = tuple(
            name for name in (_base_name(base) for base in node.bases) if name
        )
        if declared:
            yield node.name, declared


def _base_name(node: ast.expr) -> str:
    """The bare name one base-class expression refers to.

    Args:
        node: A single entry from a class's base list.

    Returns:
        `Base` for `Base`, `pkg.Base` and `Base[T]`; "" for anything
        with no name to take, such as a keyword-built metaclass.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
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
    for subclass in bases:
        for base in _ancestors(subclass, bases):
            prefix = f"{base}."
            for qualified, sites in list(definitions.items()):
                if not qualified.startswith(prefix) or not sites:
                    continue
                member = f"{subclass}.{qualified[len(prefix) :]}"
                if member in definitions:
                    continue
                definitions[member] = [
                    site.model_copy(update={"kind": site.kind.as_inherited()})
                    for site in sites
                ]


def _ancestors(subclass: str, bases: dict[str, tuple[str, ...]]) -> list[str]:
    """Every class one class extends, nearest first.

    Args:
        subclass: Where to start.
        bases: Class name to the names of its declared bases.

    Returns:
        The ancestor names, without the class itself and without
        repeats. A name cycle stops at `MAX_INHERITANCE_DEPTH`.
    """
    seen: list[str] = []
    frontier = list(bases.get(subclass, ()))
    depth = 0
    while frontier and depth < MAX_INHERITANCE_DEPTH:
        following: list[str] = []
        for name in frontier:
            if name == subclass or name in seen:
                continue
            seen.append(name)
            following.extend(bases.get(name, ()))
        frontier = following
        depth += 1
    return seen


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
    if isinstance(member, ast.AnnAssign) and member.annotation is not None:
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
