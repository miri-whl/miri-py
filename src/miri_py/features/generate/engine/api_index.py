"""Typed models for the generated API index.

The API index is produced by the metadata generator from AST analysis and
consumed by the manifest builder, the agent README, and the quick
reference. These models are the internal contract between those
components; raw dicts appear only at the JSON boundary.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_serializer,
    model_serializer,
)
from pydantic.functional_serializers import SerializerFunctionWrapHandler

from ....constants.metadata import (
    KEY_METHOD_PATTERN,
)
from ....constants.metadata import LearnerLevel as LearnerLevel
from ....core.json_types import JsonObject
from .parsers.analysis.nodes import UNANNOTATED_TYPE as UNANNOTATED_TYPE
from .parsers.analysis.nodes import AnalyzedParameter, ParameterKind


class ApiComponentType(StrEnum):
    """The sdk-manifest schema's closed set of API component types."""

    CLASS = "class"
    FUNCTION = "function"
    MODULE = "module"
    CONSTANT = "constant"


# `ApiParameter` and the parser's `AnalyzedParameter` declared the same
# five fields with the same defaults — one model written twice, on either
# side of the boundary, free to drift apart. It is the parser's shape, so
# it is named there and used here.
ApiParameter = AnalyzedParameter


#: The two bare tokens a declaration uses to separate parameter groups.
#: They are syntax, not names, which is why they are not parameters.
POSITIONAL_ONLY_MARKER: Final[str] = "/"
KEYWORD_ONLY_MARKER: Final[str] = "*"


def render_signature(
    name: str,
    parameters: Sequence[ApiParameter],
    returns: str | None = None,
) -> str | None:
    """The component's call signature, as an AST fact.

    `sdk-manifest-v1` declares `signature` optional and defines it as
    "the component's call signature as it appears in source" — so this
    reconstructs the declaration rather than describing it. The standard
    leaves it optional and its own sample SDK omits it, which is why
    `MIRI-PY-043`'s signature clause has never been exercisable by
    anybody's artifact; emitting it is our half of closing that.

    `returns` is deliberately the RAW annotation. The api_index entry
    defaults an unannotated return to `Any`, and rendering `-> Any` for
    source that says nothing would make the signature an invention
    instead of a fact.

    Args:
        name: The component's name, which the index carries as its key
            rather than inside the entry, with any type parameters it
            declares: `first[T]`.
        parameters: Its parameters in declaration order, binding
            parameter already removed.
        returns: The return annotation exactly as written, or None when
            the source states none.

    Returns:
        The signature, e.g. `Greeter(language: str = 'en')`, or None when
        any default cannot be reproduced from the analysis. Omitting is
        the honest answer there: the field is optional precisely so a
        generator can decline, and a consumer "MUST NOT assume its
        presence", whereas a signature with a guessed default would be
        read as fact and would break a cross-release comparison.
    """
    rendered: list[str] = []
    kinds = [parameter.kind for parameter in parameters]
    for index, parameter in enumerate(parameters):
        kind = parameter.kind
        # A `/` closes the positional-only group and a bare `*` opens the
        # keyword-only one; both are real tokens in the declaration, and
        # a signature missing them is not the signature that was written.
        # Each marker appears ONCE, at its boundary — keyed on the
        # PREVIOUS kind rather than on "any earlier", which emitted one
        # per remaining parameter and produced
        # `configure(source, /, label, /, *extra, /, ...)`.
        previous = kinds[index - 1] if index else None
        if kind is not ParameterKind.POSITIONAL_ONLY and (
            previous is ParameterKind.POSITIONAL_ONLY
        ):
            rendered.append(POSITIONAL_ONLY_MARKER)
        if (
            kind is ParameterKind.KEYWORD_ONLY
            and ParameterKind.KEYWORD_ONLY not in kinds[:index]
            and ParameterKind.VAR_POSITIONAL not in kinds[:index]
        ):
            rendered.append(KEYWORD_ONLY_MARKER)
        spelling = parameter.as_source()
        if spelling is None:
            return None
        rendered.append(spelling)
    # A signature that is positional-only to the end still needs its
    # closing marker, which the boundary rule above never reaches.
    if kinds and kinds[-1] is ParameterKind.POSITIONAL_ONLY:
        rendered.append(POSITIONAL_ONLY_MARKER)
    suffix = f" -> {returns}" if returns else ""
    return f"{name}({', '.join(rendered)}){suffix}"


#: The parameter names `parameters` can key. A `*args` or `**kwargs`
#: slot keeps its bare name, since the pattern admits no star. Same
#: spelling as KEY_METHOD_PATTERN and a different rule, so it stays its
#: own constant rather than aliasing one the schema may move.
_PARAMETER_KEY: Final[str] = r"^[a-z_][a-z0-9_]*$"


def as_parameter_map(parameters: Sequence[ApiParameter]) -> JsonObject:
    """Parameters in the shape `sdk-manifest-v1` keys them by.

    The schema's `parameters` is an OBJECT keyed by parameter name, and
    the models here carry a LIST in declaration order, because order is
    what a signature means and a mapping loses it. The list is the
    internal shape and this is the document's; `signature` on the entry
    keeps the order the mapping drops.

    A name the schema's key pattern will not accept is left out rather
    than spelled differently, because a renamed parameter is worse than
    an absent one for a consumer generating a call.

    Args:
        parameters: The analyzed parameters, in declaration order.

    Returns:
        One entry per parameter: its type, whether it is required, and
        its default where the source states a reproducible one.
    """
    return {
        parameter.name: parameter.as_info()
        for parameter in parameters
        if re.match(_PARAMETER_KEY, parameter.name)
    }


class ApiMethodEntry(BaseModel):
    """One public method of a class in the API index.

    The aliases are the schema's spelling. `sdk-manifest-v1` names this
    object `method_info` and keys its parameters `params`; the field
    keeps the name every caller here already uses, and the document
    carries the one the standard defines.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    purpose: str = Field(default="")
    parameters: list[ApiParameter] = Field(default_factory=list, alias="params")
    returns: str = Field(default="Any")

    @field_serializer("parameters")
    def _as_map(self, parameters: list[ApiParameter]) -> JsonObject:
        """Write the parameter list out as the schema keys it.

        Args:
            parameters: The declaration-ordered list.

        Returns:
            The `parameters` object `method_info.params` requires. We
            emitted the list verbatim until 0.8.0, which the schema
            rejects outright — valid only because nothing validated the
            nested document.
        """
        return as_parameter_map(parameters)


class ApiIndexEntry(BaseModel):
    """One public component in the API index.

    Class entries carry `methods`; function entries carry `parameters`
    and `returns`; a module entry carries `members`. `complexity`
    appears when analysis was requested.

    `methods` is written out as `key_methods`, which is what the schema
    calls it and what `MIRI-PY-031` resolves a deprecated name through.
    We emitted `methods` for four releases: schema-valid, because
    `api_component` sets no `additionalProperties`, and invisible to
    every consumer and to our own linter, which both walk `key_methods`.
    A document can be valid and still say nothing.
    """

    model_config = ConfigDict(frozen=True, populate_by_name=True)

    type: ApiComponentType = Field(default=ApiComponentType.FUNCTION)
    purpose: str = Field(default="")
    file: str = Field(default="")
    methods: dict[str, ApiMethodEntry] = Field(
        default_factory=dict, alias="key_methods"
    )
    members: dict[str, ApiIndexEntry] = Field(default_factory=dict)
    parameters: list[ApiParameter] = Field(default_factory=list)
    returns: str | None = Field(default=None)
    complexity: LearnerLevel | None = Field(default=None)
    #: The call signature as source states it. Optional in
    #: `sdk-manifest-v1` and absent from the standard's own sample, which
    #: is why the clause in MIRI-PY-043 that compares it has never been
    #: exercisable. None where the source states nothing to render.
    signature: str | None = Field(default=None)

    @field_serializer("methods", mode="wrap")
    def _without_unkeyable_methods(
        self,
        methods: dict[str, ApiMethodEntry],
        handler: SerializerFunctionWrapHandler,
    ) -> JsonObject:
        """Serialize the methods whose names the schema can key.

        `key_methods` admits `^[a-z_][a-z0-9_]*$` and sets
        `additionalProperties: false`, so `visit_AsyncFor` — the name
        `ast.NodeVisitor` itself prescribes — makes the whole document
        invalid. The model keeps it, because the method exists; the
        document cannot.

        Args:
            methods: The class's methods, by name.
            handler: Pydantic's own serializer for the field.

        Returns:
            The serialized methods, without the ones the schema can't key.
        """
        serialized: JsonObject = handler(
            {
                name: entry
                for name, entry in methods.items()
                if re.match(KEY_METHOD_PATTERN, name)
            }
        )
        return serialized

    @model_serializer(mode="wrap")
    def _without_empty_maps(self, handler: SerializerFunctionWrapHandler) -> JsonObject:
        """Serialize, dropping the two maps that say nothing when empty.

        A function entry has no methods and no members, and writing
        `"key_methods": {}` beside every one of them puts the shape of
        the model into a document a person reads. `parameters` stays
        whatever it is, because an empty parameter list is a fact about
        a callable.

        Args:
            handler: Pydantic's own serializer for this model.

        Returns:
            The serialized mapping, minus any empty `key_methods` or
            `members`.
        """
        data: JsonObject = handler(self)
        for key in ("key_methods", "methods", "members"):
            if key in data and not data[key]:
                del data[key]
        return data

    @property
    def is_class(self) -> bool:
        """Whether this entry describes a class.

        Returns:
            True for class components.
        """
        return self.type is ApiComponentType.CLASS

    @property
    def is_function(self) -> bool:
        """Whether this entry describes a function.

        Returns:
            True for function components.
        """
        return self.type is ApiComponentType.FUNCTION


def parse_api_index(
    raw: Mapping[str, ApiIndexEntry | JsonValue],
) -> dict[str, ApiIndexEntry]:
    """Normalise an api_index mapping into typed entries.

    Takes either — which is what it has always done, and what
    `dict[str, Any]` hid. `ManifestBuilder.build_manifest` hands over
    entries it has already typed; a document read off disk hands over
    raw JSON. Narrowing this to `JsonValue` alone made the
    already-typed branch provably unreachable, which is how the second
    caller surfaced.

    Args:
        raw: The api_index, as typed entries, as raw JSON, or mixed.

    Returns:
        The entries keyed by component name; entries that do not fit the
        model are skipped rather than crashing on foreign documents.
    """
    entries: dict[str, ApiIndexEntry] = {}
    for name, value in raw.items():
        if isinstance(value, ApiIndexEntry):
            entries[name] = value
            continue
        try:
            entries[name] = ApiIndexEntry.model_validate(value)
        except ValueError:
            continue
    return entries
