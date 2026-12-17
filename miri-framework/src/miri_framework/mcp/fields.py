"""Reading the constructor a class builds out of its annotated fields.

Split out of `construction.py` for the 700-line cap, and along a real
seam: that module decides which classes have a field-built constructor
and assembles the rendered signature, while this one reads what a
single class body declares.

Three libraries build a constructor this way and they do not agree on
the details, which is where 0.9.0 got it wrong (reported as V1 to V4):

* Pydantic takes the default from `Field(default=...)` and ALSO from
  the first positional argument, so `Field(None, description=...)` is
  an optional field. `Field(...)` is the positional spelling of
  "required", so the two cannot be told apart by position alone.
* Pydantic accepts a field by its alias rather than its name unless the
  model opts in, so printing the name produces a call that is silently
  ignored on a model configured to drop unknown keys.
* attrs strips one leading underscore to form the parameter name,
  honours `alias=` over both, takes `kw_only=True` per FIELD rather
  than per class, and omits an `init=False` field entirely.
* The underscore rule is attrs' alone. A dataclass takes `_spent` as
  `_spent`, and a Pydantic attribute with a leading underscore is a
  private attribute that the constructor does not take at all. Applying
  attrs' rule to every class published `spent` for a dataclass whose
  `__init__` takes `_spent` (caught by the index-against-live test on
  miri's own `Confirmer`).

Nothing here evaluates anything. Every answer comes from the AST.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

#: Class-body names that are never constructor parameters.
NON_FIELD_NAMES: Final[frozenset[str]] = frozenset({"model_config"})
#: How an annotation carrying constraints opens. Checked as a prefix
#: so a field already written `Annotated[...]` is not nested inside a
#: second one.
ANNOTATED_PREFIX: Final[str] = "Annotated["

#: The annotation prefix marking a class-level binding, not a field.
CLASS_VAR_PREFIX: Final[str] = "ClassVar"
#: The Pydantic configuration block, read for the alias opt-ins.
MODEL_CONFIG: Final[str] = "model_config"
#: Settings that let a caller pass a field by its own name even where
#: an alias is declared.
NAME_OPT_INS: Final[frozenset[str]] = frozenset(
    {"populate_by_name", "validate_by_name"}
)
#: The configuration that lets a model take keys it never declared.
EXTRA_SETTING: Final[str] = "extra"
EXTRA_ALLOW: Final[str] = "allow"
#: What such a model's open keyword argument is rendered as.
#: Spelled as Pydantic spells it. `inspect.signature` on a model with
#: `extra="allow"` renders `**extra_data`, and we rendered `**data`,
#: so every such class disagreed with the live object over a name no
#: caller types. The name is not part of the call, but the oracle
#: every consumer round is scored against is `inspect`, and matching
#: it exactly costs one constant.
EXTRA_PARAMETER: Final[str] = "**extra_data: Any"

#: A call that wraps a default rather than being one. Matched on the
#: name with leading underscores removed, because
#: `openapi-python-client` imports attrs' as `_attrs_field` and the
#: whole generated SDK declares its fields through that alias.
FIELD_DECLARATORS: Final[frozenset[str]] = frozenset({"field", "attrib", "attrs_field"})
#: Declarator arguments that carry a default, and the one that defers
#: it to a callable.
DEFAULT_ARGUMENT: Final[str] = "default"
DEFAULT_FACTORY_ARGUMENT: Final[str] = "default_factory"
#: attrs spells the deferred one differently.
FACTORY_ARGUMENT: Final[str] = "factory"
#: The declarator arguments that rename, exclude or move a parameter.
ALIAS_ARGUMENT: Final[str] = "alias"
VALIDATION_ALIAS_ARGUMENT: Final[str] = "validation_alias"
INIT_ARGUMENT: Final[str] = "init"
KEYWORD_ONLY_ARGUMENT: Final[str] = "kw_only"
#: The constructor that lists several accepted spellings at once.
ALIAS_CHOICES: Final[str] = "AliasChoices"

#: How much of a default is rendered before it stops being readable in
#: a one-line call and starts being the field's documentation.
MAX_DEFAULT_LENGTH: Final[int] = 32
#: What replaces a default too long to print. Chosen because it PARSES:
#: cutting the text at a fixed width produced
#: `= AlertResolutionStatusValue.PENDI...`, which is not a signature
#: anyone can read or feed to a parser (reported as V3).
ELIDED_DEFAULT: Final[str] = "..."


#: What marks a private attribute, which attrs renames and Pydantic
#: leaves out of the constructor.
PRIVATE_PREFIX: Final[str] = "_"


class FieldStyle(StrEnum):
    """Which library builds the constructor, and so which naming rules apply."""

    #: A `BaseModel`: underscored attributes are private, not parameters.
    PYDANTIC = "pydantic"
    #: `@dataclass`: every field keeps its own name.
    DATACLASS = "dataclass"
    #: `@define` / `@frozen`: one leading underscore is stripped.
    ATTRS = "attrs"


class DeclaredField(BaseModel):
    """One constructor parameter, as a class body declares it.

    A record rather than rendered text, because the caller has to sort
    keyword-only parameters after positional ones and cannot do that
    once the parts are joined into a string.

    Attributes:
        name: What a caller passes, which is the alias where one
            applies rather than the attribute's own name.
        annotation: The declared type, as written.
        default: The text after `= `, or "" when the parameter is
            required.
        keyword_only: Whether this parameter alone is keyword-only.
            attrs sets this per field; Pydantic sets it for the class.
        init: Whether the constructor takes it at all.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    annotation: str = Field(default="")
    default: str = Field(default="")
    keyword_only: bool = Field(default=False)
    init: bool = Field(default=True)

    def rendered(self) -> str:
        """This parameter as it appears inside the call.

        Returns:
            `name: annotation` with ` = default` where there is one.
        """
        text = f"{self.name}: {self.annotation}" if self.annotation else self.name
        return f"{text} = {self.default}" if self.default else text


def allows_extra(node: ast.ClassDef) -> bool:
    """Whether the model accepts keys it does not declare.

    A Pydantic model configured `extra="allow"` takes any keyword, and
    `inspect.signature` reports `(**extra_data: Any)` for one with no
    fields of its own. Rendering it as taking nothing would be a call
    that silently loses everything passed to it.

    Args:
        node: The class definition.

    Returns:
        True where the class sets `extra="allow"` in `model_config`.
    """
    for member in node.body:
        settings = _config_call(member)
        if settings is None:
            continue
        for keyword in settings.keywords:
            if keyword.arg != EXTRA_SETTING:
                continue
            if isinstance(keyword.value, ast.Constant):
                return bool(keyword.value.value == EXTRA_ALLOW)
    return False


def declared_fields(
    node: ast.ClassDef, style: FieldStyle = FieldStyle.ATTRS
) -> Iterator[DeclaredField]:
    """Every constructor parameter one class body declares.

    Only annotated assignments count, which is what Pydantic, attrs and
    `dataclasses` all read. A `ClassVar` and the Pydantic configuration
    block are declared the same way and are not fields, and neither is a
    Pydantic private attribute.

    Args:
        node: The class definition.
        style: The library that builds its constructor.

    Yields:
        One record per field, in declaration order.
    """
    accepts_names = _accepts_field_names(node)
    for member in node.body:
        if not isinstance(member, ast.AnnAssign) or member.annotation is None:
            continue
        if not isinstance(member.target, ast.Name):
            continue
        attribute = member.target.id
        if attribute in NON_FIELD_NAMES:
            continue
        if style is FieldStyle.PYDANTIC and attribute.startswith(PRIVATE_PREFIX):
            continue
        annotation = ast.unparse(member.annotation)
        if annotation.startswith(CLASS_VAR_PREFIX):
            continue
        declarator = _declarator(member.value)
        if not _takes_in_init(declarator):
            continue
        yield DeclaredField(
            name=(
                attribute
                if style is FieldStyle.DATACLASS
                else _parameter_name(attribute, declarator, accepts_names)
            ),
            annotation=_constrained(annotation, declarator),
            default=_default_text(member.value),
            keyword_only=_is_keyword_only(declarator),
        )


#: The constraint keywords a field declarator accepts, mapped to the
#: `annotated_types` class the runtime wraps them in. A bound is a
#: value the call REFUSES, and an agent writes from what the brief
#: shows: a `gap_p95_s: float | None` that silently rejects 0 is the
#: kind of call C16 exists to stop us printing (reported as C22).
#:
#: Rendered the way `inspect.signature` renders it, because that is
#: the oracle every consumer round has compared us against, and an
#: inline `Annotated[...]` in the source already reaches the output
#: in exactly this spelling. Two routes to one fact, one rendering.
CONSTRAINT_CLASSES: Final[dict[str, str]] = {
    "gt": "Gt",
    "ge": "Ge",
    "lt": "Lt",
    "le": "Le",
    "min_length": "MinLen",
    "max_length": "MaxLen",
    "multiple_of": "MultipleOf",
}


def _constrained(annotation: str, declarator: ast.Call | None) -> str:
    """The annotation with any declarator constraints folded in.

    `device_id: int = Field(ge=1)` declares a bound that lives in the
    CALL, not the annotation, so rendering the annotation verbatim
    dropped it. An inline `Annotated[int, Ge(ge=1)]` was already
    carried through, so the same field written two ways produced two
    different answers.

    Args:
        annotation: The declared type, as written.
        declarator: The `Field(...)` call, where there is one.

    Returns:
        `Annotated[T, Ge(ge=1)]` where the declarator carries bounds,
        and the annotation untouched where it does not. An annotation
        that is already `Annotated[...]` is left alone rather than
        nested, since the source said it directly.
    """
    if declarator is None or annotation.startswith(ANNOTATED_PREFIX):
        return annotation
    bounds = [
        f"{CONSTRAINT_CLASSES[keyword.arg]}({keyword.arg}={ast.unparse(keyword.value)})"
        for keyword in declarator.keywords
        if keyword.arg in CONSTRAINT_CLASSES
    ]
    if not bounds:
        return annotation
    return f"{ANNOTATED_PREFIX}{annotation}, {', '.join(bounds)}]"


def _declarator(value: ast.expr | None) -> ast.Call | None:
    """The `Field(...)` or `field(...)` call wrapping a default.

    Args:
        value: The declared default, or None where there is none.

    Returns:
        The call, or None when the default is an ordinary value.
    """
    if not isinstance(value, ast.Call):
        return None
    named = _call_name(value.func).lstrip("_").lower()
    return value if named in FIELD_DECLARATORS else None


def _call_name(node: ast.expr) -> str:
    """The bare name a call's callee refers to.

    Args:
        node: The `func` of a call.

    Returns:
        `Field` for `Field`, `pydantic.Field` and `Field[T]`; "" where
        there is no name to take.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _call_name(node.value)
    return ""


def _argument(call: ast.Call | None, name: str) -> ast.expr | None:
    """One keyword argument of a declarator call.

    Args:
        call: The declarator, or None.
        name: The keyword to find.

    Returns:
        Its value, or None when the call does not pass it.
    """
    if call is None:
        return None
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _is_true(node: ast.expr | None) -> bool:
    """Whether an argument was written as the literal `True`.

    Args:
        node: The argument's value, or None.

    Returns:
        True only for the literal.
    """
    return isinstance(node, ast.Constant) and node.value is True


def _takes_in_init(declarator: ast.Call | None) -> bool:
    """Whether the constructor accepts this field at all.

    `attrs.field(init=False)` declares an attribute the class sets for
    itself. Listing it as an argument is an invented parameter, and
    `openapi-python-client` puts one on every generated model
    (reported as V2).

    Args:
        declarator: The field declarator, or None.

    Returns:
        False only where `init=False` was written.
    """
    init = _argument(declarator, INIT_ARGUMENT)
    return not (isinstance(init, ast.Constant) and init.value is False)


def _is_keyword_only(declarator: ast.Call | None) -> bool:
    """Whether this one parameter is keyword-only.

    attrs sets `kw_only` per field. Ignoring it put a parameter with no
    default after one with a default, which is not valid Python, so the
    rendered signature would not even parse (reported as V2).

    Args:
        declarator: The field declarator, or None.

    Returns:
        True where `kw_only=True` was written on the field.
    """
    return _is_true(_argument(declarator, KEYWORD_ONLY_ARGUMENT))


def _accepts_field_names(node: ast.ClassDef) -> bool:
    """Whether the model takes a field by its own name despite an alias.

    Read from `model_config` in the class's own body. A model that does
    not opt in rejects the attribute name, and one configured to ignore
    unknown keys accepts the call and silently drops the value, which
    is the worst version of this: no error at all (reported as V4).

    Args:
        node: The class definition.

    Returns:
        True where the class sets one of the opt-ins to True.
    """
    for member in node.body:
        settings = _config_call(member)
        if settings is None:
            continue
        for keyword in settings.keywords:
            if keyword.arg in NAME_OPT_INS and _is_true(keyword.value):
                return True
    return False


def _config_call(member: ast.stmt) -> ast.Call | None:
    """The `ConfigDict(...)` call one class-body statement assigns.

    Both callers want the same thing: the statement binds
    `model_config`, and what it binds is a call whose keywords they
    read. Returning the name and leaving each caller to reach back
    into the statement for its value split one fact across two reads,
    and the second read was of a node the first had not established
    the type of.

    Args:
        member: A statement from the class body.

    Returns:
        The call assigned to `model_config`, or None for any other
        statement.
    """
    if isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name):
        bound, assigned = member.target.id, member.value
    elif (
        isinstance(member, ast.Assign)
        and len(member.targets) == 1
        and isinstance(member.targets[0], ast.Name)
    ):
        bound, assigned = member.targets[0].id, member.value
    else:
        return None
    if bound != MODEL_CONFIG or not isinstance(assigned, ast.Call):
        return None
    return assigned


def _parameter_name(
    attribute: str, declarator: ast.Call | None, accepts_names: bool
) -> str:
    """What a caller actually passes for this field.

    Three rules, in the order the libraries apply them. An explicit
    `alias=` wins outright. A Pydantic `validation_alias` renames the
    field unless its `AliasChoices` also lists the field's own name.
    Otherwise attrs' rule applies: one leading underscore is stripped,
    which is how `_base_url` becomes the required `base_url` that
    0.9.0 dropped from both client classes (reported as V2).

    Args:
        attribute: The attribute name as written.
        declarator: The field declarator, or None.
        accepts_names: Whether the model also accepts the field name.

    Returns:
        The parameter name.
    """
    alias = _argument(declarator, ALIAS_ARGUMENT)
    if isinstance(alias, ast.Constant) and isinstance(alias.value, str):
        return alias.value if not accepts_names else attribute.lstrip("_")
    validation = _argument(declarator, VALIDATION_ALIAS_ARGUMENT)
    chosen = _validation_alias(validation, attribute)
    if chosen and not accepts_names:
        return chosen
    return attribute.lstrip("_")


def _validation_alias(node: ast.expr | None, attribute: str) -> str:
    """The spelling a `validation_alias` requires, if it requires one.

    Args:
        node: The declared validation alias, or None.
        attribute: The field's own name.

    Returns:
        The alias to print, or "" when the field's own name is among
        the accepted spellings.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if not isinstance(node, ast.Call) or _call_name(node.func) != ALIAS_CHOICES:
        return ""
    spellings = [
        argument.value
        for argument in node.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
    ]
    if not spellings or attribute in spellings:
        return ""
    return spellings[0]


def _default_text(value: ast.expr | None) -> str:
    """What a field's declared default is worth showing as.

    A declarator wraps the default alongside a description, a pattern
    and anything else the publisher documented. Unparsed whole, one
    signature ran past five hundred characters and the call it existed
    to show was no longer legible in it. What a caller needs from this
    position is whether the parameter may be omitted, and with what.

    Args:
        value: The declared default, or None where there is none.

    Returns:
        The text to print after `= `, or "" for a required parameter.
    """
    if value is None:
        return ""
    declarator = _declarator(value)
    if declarator is None:
        return _shortened(ast.unparse(value))
    for argument in (DEFAULT_ARGUMENT,):
        found = _argument(declarator, argument)
        if found is not None:
            return _elided_if_required(found)
    for argument in (DEFAULT_FACTORY_ARGUMENT, FACTORY_ARGUMENT):
        found = _argument(declarator, argument)
        if found is not None:
            return _shortened(f"{ast.unparse(found)}()")
    # The positional spelling. `Field(None, description=...)` is an
    # optional field and `Field(...)` is a required one, so the two are
    # told apart by the VALUE rather than by position: reading position
    # alone reported ten optional models' fields as required
    # (reported as V1).
    if declarator.args:
        return _elided_if_required(declarator.args[0])
    return ""


def _elided_if_required(node: ast.expr) -> str:
    """One declared default, unless it is the "required" sentinel.

    Args:
        node: The default as written.

    Returns:
        Its text, or "" where it is `...`, which Pydantic reads as
        "this field must be passed".
    """
    if isinstance(node, ast.Constant) and node.value is Ellipsis:
        return ""
    return _shortened(ast.unparse(node))


def _shortened(text: str) -> str:
    """One default, cut to something a call can carry.

    Cut WHOLE rather than at a fixed width. Truncating the text left
    `= AlertResolutionStatusValue.PENDI...` in four signatures, which
    is neither readable nor parsable; `...` is valid Python and reads
    as "there is a default and it is not shown" (reported as V3).

    Args:
        text: The unparsed default.

    Returns:
        The text, or the elision marker.
    """
    if len(text) <= MAX_DEFAULT_LENGTH:
        return text
    return ELIDED_DEFAULT
