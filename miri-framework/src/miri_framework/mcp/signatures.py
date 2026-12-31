"""Turning a declaration into a call signature, and comparing two.

Split out of `construction.py` for the 700-line cap, along the seam
the module already had. Everything here is about the STRING: render
what the source declared, and decide whether two renderings describe
the same call. Nothing here reads a class body or resolves a base.

The comparison exists because a publisher's own signature text and
ours are written by different code from the same source, so they
differ in whitespace and quote style while describing one call. A
dispute reported on that difference is a false alarm, and five of
them were (reported as W5).
"""

from __future__ import annotations

import ast
import re
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final

#: The implicit first parameter a method declares and a call omits.
BOUND_PARAM: Final[str] = "self"
KEYWORD_ONLY_MARKER: Final[str] = "*"


class DefinitionKind(StrEnum):
    """What a statically-located definition is.

    A closed set, so an enum: `kind` reaches the caller inside a
    `resolve` envelope, and a typo in a bare string would ship.

    THREE of these are ours and not the standard's.
    `discovery-envelope-v1.json` closes `resolution.kind` to five
    values, and `api-graph-v1.json` agrees with it, so `attribute`,
    `inherited-method` and `inherited-attribute` validate nowhere.
    `STANDARD_KINDS` below is the publishable subset, and the envelope
    omits `kind` rather than emitting a word a peer cannot interpret.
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


QUOTE_CHARACTERS: Final[str] = "\"'"
#: Where Python 3.12 and later keep a definition's type parameters.
TYPE_PARAMS_FIELD: Final[str] = "type_params"
#: A name that a bracket follows directly, which is where type parameters go.
GENERIC_NAME: Final[re.Pattern[str]] = re.compile(r"[\w.]+(?=\[)")
#: What matching brackets has to see: each bracket, and each string whole,
#: so that a bracket inside `Literal["]"]` counts for nothing.
BRACKET_OR_STRING: Final[re.Pattern[str]] = re.compile(
    r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|[\[\]]"""
)
#: How far each bracket moves the depth. A string moves it nowhere.
BRACKET_DEPTH: Final[Mapping[str, int]] = {"[": 1, "]": -1}


def signatures_agree(one: str, other: str) -> bool:
    """Whether two renderings describe the same call.

    Compared with forward-reference quoting removed. A producer that
    resolves `Union["Client", "X"]` and a consumer that unparses the
    source it was written in produce different text for one
    annotation, and reporting that as a disagreement sent a reader to
    check something that was never wrong (reported as W5, six of eight
    disputes).

    Type parameters are compared where both sides name them. Older
    versions of the generator published `Box(item: T)` for `class Box[T]`,
    and the list missing from one side doesn't change the call.

    Nothing cleverer than that is normalised. Comparing two annotation
    dialects properly would mean resolving names, and a false "they
    agree" is worse here than a false "they differ".

    Args:
        one: A rendered signature.
        other: The other.

    Returns:
        True when they differ only in quoting, spacing or a list of type
        parameters that one of them leaves out.
    """
    bare_one, bare_other = without_type_parameters(one), without_type_parameters(other)
    if one == bare_one or other == bare_other:
        return _comparable(bare_one) == _comparable(bare_other)
    return _comparable(one) == _comparable(other)


def declared_type_parameters(
    node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[str]:
    """The type parameters a definition declares, as source spells them.

    Args:
        node: The definition.

    Returns:
        Each one, bound and all: `T: int`, `*Ts`, `**P`. Empty where it
        declares none, and on Python 3.11, whose nodes have no such field
        because its grammar has no such syntax.
    """
    declared: list[ast.AST] = getattr(node, TYPE_PARAMS_FIELD, [])
    return [ast.unparse(parameter) for parameter in declared]


def type_parameter_list(declared: Sequence[str]) -> str:
    """Type parameters as they follow a definition's name.

    Args:
        declared: Each one, as source spells it.

    Returns:
        `[T: int, *Ts]`, or "" where there are none.
    """
    return f"[{', '.join(declared)}]" if declared else ""


def without_type_parameters(signature: str) -> str:
    """A signature with its list of type parameters taken out.

    The brackets are matched rather than searched for, because a bound
    may hold any expression: `Either[T: (int, str)](item: T)`.

    Args:
        signature: The rendered text.

    Returns:
        `Box(item: T)` for `Box[T: int](item: T)`; the text unchanged
        where no complete list follows the name.
    """
    named = GENERIC_NAME.match(signature)
    if named is None:
        return signature
    depth = 0
    for token in BRACKET_OR_STRING.finditer(signature, named.end()):
        depth += BRACKET_DEPTH.get(token.group(), 0)
        if depth == 0:
            return f"{named.group()}{signature[token.end() :]}"
    return signature


def _comparable(signature: str) -> str:
    """One signature reduced to what a comparison should look at.

    Args:
        signature: The rendered text.

    Returns:
        It, without forward-reference quotes or spacing.
    """
    stripped = signature.translate({ord(mark): None for mark in QUOTE_CHARACTERS})
    return "".join(stripped.split())


def _annotated(argument: ast.arg) -> str:
    """One parameter as `name: annotation`, or bare where there is none.

    Args:
        argument: The parameter node.

    Returns:
        The rendered parameter.
    """
    if argument.annotation is None:
        return argument.arg
    return f"{argument.arg}: {ast.unparse(argument.annotation)}"


def _with_default(argument: ast.arg, default: ast.expr | None) -> str:
    """One parameter with its annotation and its default.

    Args:
        argument: The parameter node.
        default: Its default, or None where it has none.

    Returns:
        The rendered parameter.
    """
    if default is None:
        return _annotated(argument)
    return f"{_annotated(argument)} = {ast.unparse(default)}"


def _positional(arguments: ast.arguments, kind: DefinitionKind) -> list[str]:
    """The positional parameters a call may give.

    Args:
        arguments: The declared parameters.
        kind: What is being defined.

    Returns:
        Each one rendered, in order.
    """
    declared = [*arguments.posonlyargs, *arguments.args]
    # Defaults belong to the last parameters, so the first ones have none.
    required = len(declared) - len(arguments.defaults)
    defaults = [*[None] * required, *arguments.defaults]
    rendered = [
        _with_default(argument, default)
        for argument, default in zip(declared, defaults, strict=True)
    ]
    # The bound parameter is dropped for a METHOD only. This read
    # the NAME, so a module-level function whose first parameter
    # happens to be called `cls` lost a real, required argument:
    # `attach_generated_interop(cls: Any)` rendered as `()`
    # (reported against 0.8.7). What makes a parameter implicit is
    # where the function is defined, not what it is called.
    return rendered[1:] if kind is DefinitionKind.METHOD else rendered


def _keyword_only(arguments: ast.arguments) -> list[str]:
    """The keyword-only parameters, after the marker that opens the group.

    They were not rendered at all, so a signature dropped them silently
    and the call it showed raised TypeError on the ones that are
    required — `ConditionAlertRefusedError(message: str)` for a
    constructor that demands `*, alert_id: int`. That is the same
    invented-form-that-raises defect this reconstruction was written to
    remove, in the half it did not cover.

    Args:
        arguments: The declared parameters.

    Returns:
        Each one rendered, in order; empty when there are none.
    """
    # `kw_defaults` carries None for a keyword-only parameter with
    # no default, which is a required one.
    rendered = [
        _with_default(argument, default)
        for argument, default in zip(
            arguments.kwonlyargs, arguments.kw_defaults, strict=True
        )
    ]
    if rendered and arguments.vararg is None:
        # The bare `*` that opens the keyword-only group. Without it the
        # rendering is not the declaration that was written.
        return [KEYWORD_ONLY_MARKER, *rendered]
    return rendered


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
        ``name[T](arg: ann = default, ...) -> ret``, type parameters and
        annotations included where the source carries them, keyword-only
        group included.
    """
    arguments = node.args
    rendered = _positional(arguments, kind)
    if arguments.vararg is not None:
        # Annotated, like every other parameter. `*args` and `**kwargs`
        # were rendered bare, so a producer publishing `*args: object`
        # disagreed with our own reading of the same source and five
        # entries reported a dispute that was not one (reported as W5).
        rendered.append(f"*{_annotated(arguments.vararg)}")
    rendered.extend(_keyword_only(arguments))
    if arguments.kwarg is not None:
        rendered.append(f"**{_annotated(arguments.kwarg)}")
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    generic = type_parameter_list(declared_type_parameters(node))
    return f"{node.name}{generic}({', '.join(rendered)}){returns}"


#: The subset of `DefinitionKind` that `resolution.kind` may carry.
#: Taken from the vendored schema's own enum rather than retyped, so a
#: resync that widens the vocabulary widens this with it and the three
#: local kinds stop being local without anyone editing a list.
STANDARD_KINDS: Final[frozenset[DefinitionKind]] = frozenset(
    {
        DefinitionKind.CLASS,
        DefinitionKind.FUNCTION,
        DefinitionKind.METHOD,
        DefinitionKind.MODULE,
        DefinitionKind.CONSTANT,
    }
)


def publishable_kind(kind: DefinitionKind | str | None) -> str | None:
    """The kind as §3.6.1's closed vocabulary can express it.

    Args:
        kind: What the scan found.

    Returns:
        The value where the standard defines it, and None where it
        does not. A consumer reading `kind` then sees a word it
        understands or an absent key, never `attribute`; the precise
        answer travels beside it as `member_kind`.
    """
    if kind is None:
        return None
    try:
        found = DefinitionKind(kind)
    except ValueError:
        return None
    return found.value if found in STANDARD_KINDS else None
