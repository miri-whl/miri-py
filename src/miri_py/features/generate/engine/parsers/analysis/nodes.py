"""Reading a single AST node: its name, its type, its value.

Five helpers that were methods on MiriASTParser and touched no parser
state at all — `_get_name` and `_get_type_annotation` only recursed into
each other. They are functions of a node, so they are functions here.

That matters beyond tidiness: `definitions.py` reached for these on
nearly every line, and while they were methods the only way to say so
was to declare five `Any`-typed attributes as its contract with its
host. Nothing about them was ever untyped — the `Any` existed purely to
describe a coupling that did not need to exist.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from enum import StrEnum
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, model_serializer
from pydantic.functional_serializers import SerializerFunctionWrapHandler

from ......constants.metadata import FIELD_DEFAULT, FIELD_REQUIRED, FIELD_TYPE
from ......core.json_types import JsonDocument, JsonObject

# What `type_annotation` reports when a node is not a form it can render.
ANNOTATION_UNKNOWN: Final[str] = "Any"

# How `tuple[str, ...]` writes its second parameter.
ELLIPSIS_TEXT: Final[str] = "..."

#: The keys `OpaqueValue` serializes. Named because a literal in
#: index position fails silently: a renamed field would leave the
#: old key being written and the new one never read.
FIELD_SPELLING: Final[str] = "spelling"
FIELD_LITERAL: Final[str] = "literal"

# The parser's output format.
#
# These dicts ARE the agent-metadata documents — they are handed to
# `json.dumps` and written to disk, so their keys are a published
# format rather than an internal structure. That is the boundary
# exception the project's conventions allow for `dict[str, Any]`.
#
# It is spelled as an alias so the exception is auditable: a grep for
# `Any` in this package should find only the places that named the
# boundary on purpose. Anything reading a *slice* of one of these
# models that slice instead — see `AnalyzedDefinition`.
AnalysisDocument = JsonDocument

#: An empty sequence is fully described by its length, so it is the one
#: sequence the analysis can reproduce. Keyed by the model's own closed
#: `type` vocabulary.
_EMPTY_SEQUENCES: Final[Mapping[str, str]] = {"List": "[]", "Dict": "{}"}

#: What an unannotated parameter's `type` says, and an unannotated
#: return. `parameter_info` REQUIRES `type`, and Python's own rule is
#: that an unannotated parameter is implicitly `Any` — so this states
#: the language's default rather than inventing a type the source does
#: not give.
UNANNOTATED_TYPE: Final[str] = "Any"

Decorated = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


class ConstantValue(BaseModel):
    """A literal: its Python type name and the value itself.

    Attributes:
        type: The value's Python type name, e.g. "int".
        value: The literal, as it appears in the source.
        literal: Always True — this is the literal case.
    """

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="")
    value: str | int | float | bool | None = Field(default=None)
    literal: Literal[True] = True

    def as_source(self) -> str | None:
        """The literal as source spells it.

        Returns:
            Its `repr`, which is the source spelling for every constant
            the AST keeps: 'en' quotes, None capitalises, 1.5 stays 1.5.
        """
        return repr(self.value)


class NameValue(BaseModel):
    """A bare name referring to something defined elsewhere.

    Attributes:
        type: Always "Name".
        name: The identifier.
        literal: Always False — the value is not knowable statically.
    """

    model_config = ConfigDict(frozen=True)

    type: Literal["Name"] = "Name"
    name: str = Field(default="")
    literal: Literal[False] = False

    def as_source(self) -> str | None:
        """The name as source spells it.

        Returns:
            The identifier, or None when the analysis has none.
        """
        return self.name or None


class SequenceValue(BaseModel):
    """A list or dict display, described by its length.

    Attributes:
        type: "List" or "Dict".
        length: How many elements or keys the display has.
        literal: Always False — the elements are not resolved.
    """

    model_config = ConfigDict(frozen=True)

    type: Literal["List", "Dict"] = "List"
    length: int = Field(default=0, ge=0)
    literal: Literal[False] = False

    def as_source(self) -> str | None:
        """The display as source spells it, when it is empty.

        Returns:
            `[]` or `{}`, which a length of zero describes completely.
            None for any other, because the analysis keeps the length
            and not the contents.
        """
        return None if self.length else _EMPTY_SEQUENCES[self.type]


class OpaqueValue(BaseModel):
    """An expression this analysis does not look inside.

    Attributes:
        type: The AST node's class name, or the value's type name for a
            literal this document cannot carry.
        spelling: How the source writes it, where that is knowable
            exactly. Empty when it is not.
        literal: Always False.
    """

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="")
    #: The source spelling, for the three literal kinds `ConstantValue`
    #: cannot hold. `b"x"`, `1j` and `...` are all reproducible from the
    #: AST exactly, and routing them here without their spelling made
    #: `render_signature` decline: a function with a `= ...` default
    #: lost its whole signature, which is every overload and most stubs
    #: (reported against 0.8.5, where the previous behaviour was no
    #: manifest at all).
    #:
    #: Empty for a genuine expression. A `Call` or a `Subscript` has no
    #: single spelling this analysis knows, and guessing one would put
    #: an invention in a document a consumer reads as fact.
    spelling: str = Field(default="")
    literal: Literal[False] = False

    def as_source(self) -> str | None:
        """The expression as source spells it, where that is known.

        Returns:
            The spelling, or None for a genuine expression.
        """
        return self.spelling or None

    @model_serializer(mode="wrap")
    def _without_empty_spelling(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, str | bool]:
        """Emit `spelling` only where there is one.

        The four value models are a union rather than one model with
        optional fields precisely so each emits the keys its own case
        carries. A `spelling` of "" says nothing, and publishing it on
        every opaque value would add a key to the metadata format for
        every `Call`, `Tuple` and `Subscript` a package declares as a
        default.

        Args:
            handler: Pydantic's ordinary serializer for this model.

        Returns:
            The serialized model, without an empty `spelling`.
        """
        # Rebuilt rather than mutated, so the annotation is the real
        # shape: this model's three fields are two strings and a bool.
        # Field order preserved, because the goldens compare bytes:
        # type, spelling, literal is the declaration order and the order
        # Pydantic would emit.
        data: dict[str, str | bool] = {FIELD_TYPE: self.type}
        if self.spelling:
            data[FIELD_SPELLING] = self.spelling
        data[FIELD_LITERAL] = self.literal
        return data


# Four shapes, each with exactly the fields its case carries. Modelled as
# a union rather than one model with optional fields precisely so that
# `model_dump()` emits the same keys the hand-built dicts did — a single
# model would emit `name`, `length` and `value` on every branch and
# change the metadata format.
AnalyzedValue = ConstantValue | NameValue | SequenceValue | OpaqueValue


def dotted_name(node: ast.AST) -> str:
    """The dotted name an AST node refers to.

    Call nodes resolve to their callee's dotted name, so a decorator
    applied with arguments (e.g. ``@click.command("lint")``) reports as
    ``click.command`` rather than the opaque node type.

    Args:
        node: The node to name.

    Returns:
        The dotted name, or the node's class name when it has none.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted_name(node.value)}.{node.attr}"
    if isinstance(node, ast.Call):
        return dotted_name(node.func)
    if isinstance(node, ast.Constant):
        return str(node.value)
    return str(node.__class__.__name__)


def type_annotation(node: ast.AST) -> str:
    """An annotation node rendered back to source-like text.

    A subscript rendered its slice with `dotted_name`, which answers
    `str(node.__class__.__name__)` for anything that is not a name, an
    attribute, a call or a constant. Every generic with more than one
    parameter has an `ast.Tuple` slice, so `dict[str, Any]` published as
    `dict[Tuple]` — sixty times in this package's own SDK manifest,
    alongside `Callable[Tuple]`, `Mapping[Tuple]` and `tuple[Tuple]`.
    Unions were worse: `str | None` is a `BinOp`, which reached neither
    branch and published as "unknown".

    The annotation is a tree, so it renders as one.

    Args:
        node: The annotation expression.

    Returns:
        The annotation as written, or ANNOTATION_UNKNOWN for a form this
        does not render.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted_name(node.value)}.{node.attr}"
    if isinstance(node, ast.Subscript):
        return f"{type_annotation(node.value)}[{type_annotation(node.slice)}]"
    if isinstance(node, ast.Tuple):
        return ", ".join(type_annotation(element) for element in node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return f"{type_annotation(node.left)} | {type_annotation(node.right)}"
    if isinstance(node, ast.List):
        # `Callable[[int, str], bool]` — the parameter list is a real
        # list node, and it prints with its brackets.
        return f"[{', '.join(type_annotation(element) for element in node.elts)}]"
    if isinstance(node, ast.Constant):
        # `tuple[str, ...]` — `str(Ellipsis)` is the word "Ellipsis",
        # which is not how anyone writes or reads that annotation.
        return ELLIPSIS_TEXT if node.value is Ellipsis else str(node.value)
    return ANNOTATION_UNKNOWN


def has_decorator(node: Decorated, decorator_name: str) -> bool:
    """Whether a definition carries a named decorator.

    Args:
        node: The decorated definition.
        decorator_name: Dotted name to look for.

    Returns:
        True when the decorator is present.
    """
    return any(
        dotted_name(decorator) == decorator_name for decorator in node.decorator_list
    )


def type_parameters(node: ast.ClassDef) -> list[str]:
    """PEP 695 type parameters declared on a class.

    Always empty. The original method said "this would need Python 3.12+
    AST support" and returned `[]`; the interpreter here is 3.13 and
    `ast.ClassDef.type_params` exists, so `class Box[T]` is readable and
    is being reported as having no type parameters.

    Left as-is on purpose: reading it is a behaviour change, and making
    one inside a structural move is what stops a refactor being
    verifiable. Filed in the findings note.

    Args:
        node: The class definition.

    Returns:
        An empty list.
    """
    return []


def describe_value(node: ast.AST) -> AnalyzedValue:
    """What an assigned value is, as far as static reading can tell.

    Args:
        node: The value expression.

    Returns:
        The matching value description.
    """
    if isinstance(node, ast.Constant):
        # `ast.Constant` carries str, bytes, int, float, complex, bool,
        # None and Ellipsis. `ConstantValue.value` can hold four of
        # those, so handing it the rest raised ValidationError and
        # failed the whole manifest: `...` in a Protocol body, a stub or
        # an overload is every modern typed package, and `requests`
        # 2.34.2 was unanalysable for that reason alone. Worse, the
        # failure surfaced as "1 source file(s) did not parse" advising
        # a newer interpreter, when the file parsed fine and the fault
        # was ours (miri-py #58).
        #
        # `bytes` was the quiet half: it validated by coercion, so
        # `b"x"` and `"x"` both recorded the string "x" and the manifest
        # could not tell them apart.
        #
        # A value this document cannot carry is reported by type and not
        # coerced. `OpaqueValue` already means "a value here that is not
        # statically knowable", which is exactly true of these.
        if node.value is None or isinstance(node.value, bool | int | float | str):
            return ConstantValue(type=type(node.value).__name__, value=node.value)
        # bytes, complex and Ellipsis: reported by type, with the source
        # spelling so a signature can still be rendered. `repr` is the
        # spelling for bytes and complex (`b'x'`, `1j`); Ellipsis is the
        # exception, because `repr(Ellipsis)` is the name `Ellipsis` and
        # the source writes `...`.
        spelling = ELLIPSIS_TEXT if node.value is Ellipsis else repr(node.value)
        return OpaqueValue(type=type(node.value).__name__, spelling=spelling)
    if isinstance(node, ast.Name):
        return NameValue(name=node.id)
    if isinstance(node, ast.List):
        return SequenceValue(type="List", length=len(node.elts))
    if isinstance(node, ast.Dict):
        return SequenceValue(type="Dict", length=len(node.keys))
    return OpaqueValue(type=type(node).__name__)


class ParameterKind(StrEnum):
    """Which position in a signature a parameter occupies.

    The five forms `inspect.Parameter` distinguishes. The analysis used
    to record only POSITIONAL, and labelled it so; that value is kept
    unchanged so existing documents still read the same.
    """

    POSITIONAL_ONLY = "positional_only"
    POSITIONAL = "positional"
    VAR_POSITIONAL = "var_positional"
    KEYWORD_ONLY = "keyword_only"
    VAR_KEYWORD = "var_keyword"

    @property
    def star_prefix(self) -> str:
        """What a signature writes before a parameter of this kind.

        Returns:
            `*` for `*args`, `**` for `**kwargs`, and "" for the kinds
            that take a positional or keyword slot instead.
        """
        return _STAR_PREFIXES.get(self, "")


#: Kinds that carry their own prefix rather than a positional slot.
_STAR_PREFIXES: Final[dict[ParameterKind, str]] = {
    ParameterKind.VAR_POSITIONAL: "*",
    ParameterKind.VAR_KEYWORD: "**",
}


class AnalyzedParameter(BaseModel):
    """One parameter of an analyzed callable.

    `extra="allow"`: this is written into the SDK manifest, and unknown
    keys from a future analysis must survive the round trip.

    Attributes:
        name: The parameter name as written.
        type_annotation: Its annotation rendered to text, or None when
            unannotated.
        kind: Which signature position it occupies.
        position: Index in the full signature, in declaration order.
        default: What its default expression is, or None when required.
    """

    model_config = ConfigDict(frozen=True, extra="allow")

    name: str = Field(default="")
    type_annotation: str | None = Field(default=None)
    kind: ParameterKind = Field(default=ParameterKind.POSITIONAL)
    position: int = Field(default=0, ge=0)
    default: AnalyzedValue | None = Field(default=None)

    def as_source(self) -> str | None:
        """The parameter as source spells it, or None if it cannot be.

        PEP 8 spaces an annotated default and closes up a bare one —
        `x: int = 1` against `x=1` — and the schema's own example is
        `Greeter(language: str = 'en')`, so the spacing is part of
        matching "as it appears in source" rather than a cosmetic choice.

        Returns:
            Its source spelling with any star prefix, or None when its
            default cannot be reproduced.
        """
        rendered = self.kind.star_prefix + self.name
        if self.type_annotation:
            rendered += f": {self.type_annotation}"
        if self.default is None:
            return rendered
        spelling = self.default.as_source()
        if spelling is None:
            return None
        joiner = " = " if self.type_annotation else "="
        return rendered + joiner + spelling

    def as_info(self) -> JsonObject:
        """The parameter as `sdk-manifest-v1` describes it.

        Returns:
            Its type, whether it is required, and its default where the
            source states a reproducible one.
        """
        info: JsonObject = {
            FIELD_TYPE: self.type_annotation or UNANNOTATED_TYPE,
            FIELD_REQUIRED: self.default is None,
        }
        spelling = None if self.default is None else self.default.as_source()
        if spelling is not None:
            info[FIELD_DEFAULT] = spelling
        return info
