"""What parsing a docstring produces.

`DocstringParser.parse_docstring` returned `dict[str, Any]` for a
fourteen-key structure, three of whose values were lists of dicts — and
those already had classes (`ParameterInfo`, `ReturnInfo`,
`ExceptionInfo`) which the parser flattened with `to_dict()` on the way
out. So the types existed and were discarded at the boundary, leaving
every consumer to reach into a dict for keys that no longer matched the
attribute names they came from: `type_hint` became `"type"`,
`default_value` became `"default"`, `exception_type` became
`"exception"`.

The wire names are kept as serialisation aliases, so what the parser
emits is unchanged while what it works in is typed.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from ..types import CodeSection

# What `format` reports when nothing was recognised.
FORMAT_NONE: Final[str] = "none"

DEFAULT_CODE_LANGUAGE: Final[str] = "python"
DEFAULT_CODE_TITLE: Final[str] = "Code Block"

# A heading line ends with this.
SECTION_HEADER_SUFFIX: Final[str] = ":"


class CodeBlockKind(StrEnum):
    """Where a code fragment came from."""

    CODE_BLOCK = "code_block"
    DOCTEST = "doctest"
    EXAMPLE = "example"


class DocstringStyle(StrEnum):
    """The documentation conventions this parser can read."""

    GOOGLE = "google"
    NUMPY = "numpy"
    SPHINX = "sphinx"
    EPYTEXT = "epytext"
    BASIC = "basic"
    NONE = "none"


class ParameterDoc(BaseModel):
    """One documented parameter.

    Attributes:
        name: The parameter name.
        type_hint: Its documented type, serialised as `type`.
        description: What the docstring says about it.
        optional: Whether the docstring marks it optional.
        default_value: Its documented default, serialised as `default`.
    """

    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(default="")
    type_hint: str | None = Field(default=None, serialization_alias="type")
    description: str = Field(default="")
    optional: bool = Field(default=False)
    default_value: str | None = Field(default=None, serialization_alias="default")


class ReturnDoc(BaseModel):
    """What a callable documents itself as returning.

    Attributes:
        type_hint: The documented type, serialised as `type`.
        description: What the docstring says about it.
        name: The name, for formats that allow named returns.
    """

    model_config = ConfigDict(populate_by_name=True)

    type_hint: str | None = Field(default=None, serialization_alias="type")
    description: str = Field(default="")
    name: str | None = Field(default=None)


class ExceptionDoc(BaseModel):
    """One documented exception.

    Attributes:
        exception_type: The exception's name, serialised as `exception`.
        description: When it is raised.
    """

    model_config = ConfigDict(populate_by_name=True)

    exception_type: str = Field(default="", serialization_alias="exception")
    description: str = Field(default="")


class CodeBlock(BaseModel):
    """A runnable fragment lifted out of a docstring.

    Attributes:
        code: The source.
        language: Its language, as fenced or inferred.
        title: A label for the block.
        executable: Whether it can be run as-is.
        line_number: Where it starts in the docstring.
        type: Whether it was fenced, a doctest, or an example
            section. Carried on every one of these as a bare string.
    """

    model_config = ConfigDict(extra="allow")

    code: str = Field(default="")
    language: str = Field(default=DEFAULT_CODE_LANGUAGE)
    title: str = Field(default=DEFAULT_CODE_TITLE)
    executable: bool = Field(default=False)
    line_number: int = Field(default=0, ge=0)
    type: CodeBlockKind = Field(default=CodeBlockKind.CODE_BLOCK)

    def is_python(self) -> bool:
        """Whether the block's syntax can be checked here.

        Returns:
            True for Python, which is also what an unlabelled fence is.
        """
        return self.language == DEFAULT_CODE_LANGUAGE

    def as_code_section(self) -> CodeSection:
        """This block as the metadata document carries it.

        `extract_metadata` mapped four of these fields into a
        `CodeSection` at the call site.

        Returns:
            The section.
        """
        return CodeSection(
            code=self.code,
            language=self.language,
            title=self.title,
            executable=self.executable,
        )


class DocstringValidation(BaseModel):
    """Whether the docstring's own examples hold together.

    Attributes:
        valid: Whether every example passed.
        errors: What failed, when anything did.
    """

    model_config = ConfigDict(extra="allow")

    valid: bool = Field(default=True)
    errors: list[str] = Field(default_factory=list)


class ParsedDocstring(BaseModel):
    """Everything one docstring declared.

    Attributes:
        summary: The first line.
        description: The body below it.
        parameters: Documented parameters, in order.
        returns: What it returns, when documented.
        yields: What it yields, when documented.
        raises: Documented exceptions.
        examples: Example sections found.
        notes: A notes section, when present.
        references: A references section, when present.
        see_also: Cross-references.
        format: Which convention was recognised.
        code_blocks: Fenced or indented code found.
        doctests: Doctest blocks found.
        validation: Whether the examples hold together.
        raw_docstring: The docstring exactly as given. It was
            assigned onto the result dict without ever appearing in
            the shape `_empty_result` declared.
    """

    model_config = ConfigDict(extra="allow")

    summary: str = Field(default="")
    description: str = Field(default="")
    parameters: list[ParameterDoc] = Field(default_factory=list)
    returns: ReturnDoc | None = Field(default=None)
    yields: ReturnDoc | None = Field(default=None)
    raises: list[ExceptionDoc] = Field(default_factory=list)
    examples: list[CodeBlock] = Field(default_factory=list)
    notes: str = Field(default="")
    references: list[str] = Field(default_factory=list)
    see_also: list[str] = Field(default_factory=list)
    format: DocstringStyle = Field(default=DocstringStyle.NONE)
    code_blocks: list[CodeBlock] = Field(default_factory=list)
    doctests: list[CodeBlock] = Field(default_factory=list)
    validation: DocstringValidation = Field(default_factory=DocstringValidation)
    raw_docstring: str = Field(default="")

    def runnable_examples(self) -> list[CodeBlock]:
        """Every code fragment the docstring carries.

        Fenced blocks and doctests are the same thing to a consumer —
        both were concatenated at each call site that wanted them.

        Returns:
            The blocks, fenced first, then doctests.
        """
        return [*self.code_blocks, *self.doctests]


class DocstringSection(StrEnum):
    """A Google-style docstring section, by its canonical name."""

    DESCRIPTION = "description"
    ARGS = "args"
    RETURNS = "returns"
    YIELDS = "yields"
    RAISES = "raises"
    EXAMPLES = "examples"
    NOTES = "notes"
    SEE_ALSO = "see also"
    REFERENCES = "references"

    @property
    def aliases(self) -> tuple[str, ...]:
        """The spellings this section is written with, canonical first.

        Returns:
            Each heading word an author may use for it, lowercased and
            without the colon.
        """
        return _SECTION_ALIASES[self]


# The spellings each section is written with. This vocabulary existed
# twice: once with colons, to recognise a heading line, and once without,
# spelled inline at eight call sites as `"args" in sections or
# "arguments" in sections or ...`.
#
# The two had drifted. `param:` and `params:` were recognised as headings
# and then read by nobody, because the lookup only asked for `args`,
# `arguments` and `parameters` — so a docstring writing `Params:` had its
# parameters parsed into a section and silently dropped.
_SECTION_ALIASES: Final[dict[DocstringSection, tuple[str, ...]]] = {
    DocstringSection.DESCRIPTION: ("description",),
    DocstringSection.ARGS: ("args", "arguments", "parameters", "params", "param"),
    DocstringSection.RETURNS: ("returns", "return"),
    DocstringSection.YIELDS: ("yields", "yield"),
    DocstringSection.RAISES: ("raises", "raise"),
    DocstringSection.EXAMPLES: ("examples", "example"),
    DocstringSection.NOTES: ("notes", "note"),
    DocstringSection.SEE_ALSO: ("see also",),
    DocstringSection.REFERENCES: ("references",),
}

# The section holding everything before the first heading. It is not a
# heading itself — a docstring does not write `Description:` — so it is
# excluded when the heading vocabulary is derived.
IMPLICIT_SECTION: Final[DocstringSection] = DocstringSection.DESCRIPTION

# Headings as a parser matches them: lowercased, with the colon.
SECTION_HEADERS: Final[frozenset[str]] = frozenset(
    f"{alias}{SECTION_HEADER_SUFFIX}"
    for section in DocstringSection
    if section is not IMPLICIT_SECTION
    for alias in section.aliases
)

# The same headings as an author writes them. Format detection carried a
# third copy of this vocabulary, hand-written in title case, which had
# drifted from the other two in both directions.
SECTION_HEADINGS: Final[frozenset[str]] = frozenset(
    f"{alias.title()}{SECTION_HEADER_SUFFIX}"
    for section in DocstringSection
    if section is not IMPLICIT_SECTION
    for alias in section.aliases
)


def section_text(sections: Mapping[str, str], section: DocstringSection) -> str:
    """The text under a section, whichever spelling the author used.

    Args:
        sections: Parsed sections, keyed by the alias as written.
        section: Which section to read.

    Returns:
        Its text, or "" when the docstring has no such section.
    """
    for alias in section.aliases:
        text = sections.get(alias)
        if text:
            return text
    return ""
