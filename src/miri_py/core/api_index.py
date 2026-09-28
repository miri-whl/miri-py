"""Typed models for the generated API index.

The API index is produced by the metadata generator from AST analysis and
consumed by the manifest builder, the agent README, and the quick
reference. These models are the internal contract between those
components; raw dicts appear only at the JSON boundary.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from ..constants.metadata import LearnerLevel as LearnerLevel
from ..parsers.analysis.nodes import (
    AnalyzedParameter,
    AnalyzedValue,
    ConstantValue,
    NameValue,
    ParameterKind,
    SequenceValue,
)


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


#: Kinds that carry their own prefix rather than a positional slot.
_STAR_PREFIXES: Final[Mapping[ParameterKind, str]] = {
    ParameterKind.VAR_POSITIONAL: "*",
    ParameterKind.VAR_KEYWORD: "**",
}

#: An empty sequence default is fully described by its length, so it is
#: the one sequence this can reproduce. Keyed by the model's own closed
#: `type` vocabulary.
_EMPTY_SEQUENCES: Final[Mapping[str, str]] = {"List": "[]", "Dict": "{}"}

#: A sequence whose contents the analysis did not keep.
_NO_CONTENTS: Final[int] = 0

#: The two bare tokens a declaration uses to separate parameter groups.
#: They are syntax, not names, which is why they are not parameters.
POSITIONAL_ONLY_MARKER: Final[str] = "/"
KEYWORD_ONLY_MARKER: Final[str] = "*"


def _rendered_default(default: AnalyzedValue) -> str | None:
    """A default value as source spells it, or None if it cannot be.

    The analysis keeps four shapes and only two of them retain enough to
    reproduce: a constant keeps its `value`, and a name keeps its `name`.
    A sequence keeps its LENGTH and not its contents, and an opaque value
    keeps nothing — `literal` on these models is a tagged-union
    discriminator, not a source spelling, which is what this function
    read it as on its first attempt.

    An empty list or dict is the exception and is renderable, because a
    length of zero describes the value completely.

    Args:
        default: One parameter's analyzed default.

    Returns:
        Its source spelling, or None when the analysis cannot reproduce
        it — at which point the caller omits the signature rather than
        approximating it.
    """
    if isinstance(default, ConstantValue):
        # `repr` is the source spelling for every constant the AST keeps:
        # 'en' quotes, None capitalises, 1.5 stays 1.5.
        return repr(default.value)
    if isinstance(default, NameValue):
        return default.name or None
    if isinstance(default, SequenceValue) and default.length == _NO_CONTENTS:
        return _EMPTY_SEQUENCES.get(default.type)
    return None


def _rendered_parameter(parameter: ApiParameter) -> str | None:
    """One parameter as source spells it, or None if it cannot be.

    PEP 8 spaces an annotated default and closes up a bare one — `x: int
    = 1` against `x=1` — and the schema's own example is
    `Greeter(language: str = 'en')`, so the spacing is part of matching
    "as it appears in source" rather than a cosmetic choice.

    Args:
        parameter: The analyzed parameter.

    Returns:
        Its source spelling with any star prefix, or None when its
        default cannot be reproduced.
    """
    rendered = _STAR_PREFIXES.get(parameter.kind, "") + parameter.name
    if parameter.type_annotation:
        rendered += f": {parameter.type_annotation}"
    if parameter.default is None:
        return rendered
    spelling = _rendered_default(parameter.default)
    if spelling is None:
        return None
    joiner = " = " if parameter.type_annotation else "="
    return rendered + joiner + spelling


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
            rather than inside the entry.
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
        spelling = _rendered_parameter(parameter)
        if spelling is None:
            return None
        rendered.append(spelling)
    # A signature that is positional-only to the end still needs its
    # closing marker, which the boundary rule above never reaches.
    if kinds and kinds[-1] is ParameterKind.POSITIONAL_ONLY:
        rendered.append(POSITIONAL_ONLY_MARKER)
    suffix = f" -> {returns}" if returns else ""
    return f"{name}({', '.join(rendered)}){suffix}"


class ApiMethodEntry(BaseModel):
    """One public method of a class in the API index."""

    model_config = ConfigDict(frozen=True)

    purpose: str = Field(default="")
    parameters: list[ApiParameter] = Field(default_factory=list)
    returns: str = Field(default="Any")


class ApiIndexEntry(BaseModel):
    """One public component (class or function) in the API index.

    Class entries carry `methods`; function entries carry `parameters`
    and `returns`. `complexity` appears when analysis was requested.
    """

    model_config = ConfigDict(frozen=True)

    type: ApiComponentType = Field(default=ApiComponentType.FUNCTION)
    purpose: str = Field(default="")
    file: str = Field(default="")
    methods: dict[str, ApiMethodEntry] = Field(default_factory=dict)
    parameters: list[ApiParameter] = Field(default_factory=list)
    returns: str | None = Field(default=None)
    complexity: LearnerLevel | None = Field(default=None)
    #: The call signature as source states it. Optional in
    #: `sdk-manifest-v1` and absent from the standard's own sample, which
    #: is why the clause in MIRI-PY-043 that compares it has never been
    #: exercisable. None where the source states nothing to render.
    signature: str | None = Field(default=None)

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
        if not isinstance(value, dict):
            continue
        try:
            entries[name] = ApiIndexEntry.model_validate(value)
        except ValueError:
            continue
    return entries
