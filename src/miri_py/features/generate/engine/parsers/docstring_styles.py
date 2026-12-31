"""Reading a docstring in each of the styles the standard recognises.

Split out of `docstring_parser.py`, which had reached 796 lines. This is
the per-style half — Google, NumPy, Sphinx, Epytext and plain — which
`DocstringParser._parser_for` dispatches to; the half that stays behind
reads structure common to all of them.

The five Sphinx patterns were instance attributes assigned in
`_setup_patterns`, so every `DocstringParser()` recompiled them. They
are compiled once here.

Three more were compiled the same way and never read at all:
`google_section_pattern`, `numpy_section_pattern`, and `doctest_pattern`
— the last left behind when `_extract_doctests` was rewritten to scan
lines instead. They are gone rather than moved.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Final, NamedTuple

from .docstring_models import (
    SECTION_HEADER_SUFFIX,
    SECTION_HEADERS,
    CodeBlock,
    DocstringSection,
    ExceptionDoc,
    ParameterDoc,
    ParsedDocstring,
    ReturnDoc,
    section_text,
)

SPHINX_PARAM: Final[re.Pattern[str]] = re.compile(
    r":param\s+(\w+)\s+(\w+):\s*(.+)", re.MULTILINE
)
SPHINX_TYPE: Final[re.Pattern[str]] = re.compile(r":type\s+(\w+):\s*(.+)", re.MULTILINE)
SPHINX_RETURN: Final[re.Pattern[str]] = re.compile(
    r":returns?:\s*(?P<description>.+)", re.MULTILINE
)
SPHINX_RTYPE: Final[re.Pattern[str]] = re.compile(
    r":rtype:\s*(?P<type>.+)", re.MULTILINE
)
SPHINX_RAISES: Final[re.Pattern[str]] = re.compile(
    r":raises\s+(\w+):\s*(.+)", re.MULTILINE
)


# How a parameter's type or description says it is optional.
OPTIONAL_MARKER: Final[str] = "optional"

DEFAULT_MARKER: Final[str] = "default"

# What separates a name, or an exception, from its description.
DESCRIPTION_SEPARATOR: Final[str] = ":"

# A Sphinx directive line opens with this.
SPHINX_DIRECTIVE_PREFIX: Final[str] = ":"

# A parameter description continues on a line indented past its name.
CONTINUATION_INDENT: Final[str] = "    "

# A parameter entry opens with a name, then a parenthesised type or a
# colon; the second form is a name and colon with no indentation.
_PARAMETER_ENTRY: Final[re.Pattern[str]] = re.compile(r"^\s*\w+\s*[(:)]")

_PARAMETER_NAME: Final[re.Pattern[str]] = re.compile(r"^\s*\w+\s*:")


def _opens_a_parameter(line: str) -> bool:
    """Whether a line names a parameter or continues the one above.

    Args:
        line: One line of a parameters section.

    Returns:
        True when the line starts a new entry.
    """
    if DESCRIPTION_SEPARATOR not in line:
        return False
    if _PARAMETER_ENTRY.match(line):
        return True
    if line.startswith(CONTINUATION_INDENT):
        return False
    return bool(_PARAMETER_NAME.match(line))


class _Opening(NamedTuple):
    """The summary a docstring opens with.

    Attributes:
        summary: The summary on one line; empty when there is none.
        ends_at: The index of the line after it.
    """

    summary: str = ""
    ends_at: int = 0


def _opening_of(lines: list[str]) -> _Opening:
    """The summary a docstring opens with, and where the rest begins.

    Args:
        lines: The docstring's lines.

    Returns:
        The summary, and where it ends.
    """
    summary: list[str] = []
    for index, line in enumerate(lines):
        text = line.strip()
        if text:
            summary.append(text)
            if text.endswith(".") or index == len(lines) - 1:
                return _Opening(" ".join(summary), index + 1)
        elif summary:
            return _Opening(" ".join(summary), index)
    return _Opening()


class DocstringStyleParsing(ABC):
    """The per-style parsers, and what they need from the parser proper.

    The abstract members state the seam: a style parser builds a result
    and delegates the example section, which is style-independent.
    """

    @abstractmethod
    def _empty_result(self) -> ParsedDocstring:
        """A result for a docstring with nothing in it."""

    @abstractmethod
    def _parse_examples_section(self, examples_text: str) -> list[CodeBlock]:
        """The code blocks an examples section carries."""

    def _parse_google_style(self, docstring: str) -> ParsedDocstring:
        """Parse Google style docstring."""
        result = self._empty_result()

        lines = docstring.split("\n")
        if not lines:
            return result

        opening = _opening_of(lines)
        result.summary = opening.summary

        # Parse sections
        sections = self._parse_google_sections(lines[opening.ends_at :])

        result.description = section_text(sections, DocstringSection.DESCRIPTION)
        result.notes = section_text(sections, DocstringSection.NOTES)

        params_text = section_text(sections, DocstringSection.ARGS)
        if params_text:
            result.parameters = self._parse_google_parameters(params_text)

        returns_text = section_text(sections, DocstringSection.RETURNS)
        if returns_text:
            result.returns = self._parse_google_returns(returns_text)

        yields_text = section_text(sections, DocstringSection.YIELDS)
        if yields_text:
            result.yields = self._parse_google_returns(yields_text)

        raises_text = section_text(sections, DocstringSection.RAISES)
        if raises_text:
            result.raises = self._parse_google_raises(raises_text)

        examples_text = section_text(sections, DocstringSection.EXAMPLES)
        if examples_text:
            result.examples = self._parse_examples_section(examples_text)

        return result

    def _parse_google_sections(self, lines: list[str]) -> dict[str, str]:
        """Parse Google style sections from docstring lines."""
        sections = {}
        current_section = "description"
        current_content: list[str] = []

        for line in lines:
            line_lower = line.strip().lower()

            # Check if this line is a section header
            if line_lower in SECTION_HEADERS and line_lower.endswith(
                SECTION_HEADER_SUFFIX
            ):
                # Save previous section
                if current_content:
                    sections[current_section] = "\n".join(current_content).strip()

                # Start new section
                current_section = line_lower.removesuffix(SECTION_HEADER_SUFFIX)
                current_content = []
            else:
                current_content.append(line)

        # Save final section
        if current_content:
            sections[current_section] = "\n".join(current_content).strip()

        return sections

    def _parse_google_parameters(self, params_text: str) -> list[ParameterDoc]:
        """Parse Google style parameters section."""
        parameters = []

        # Pattern: param_name (type): description
        # Also supports: param_name: description
        param_lines = []
        current_param: list[str] = []

        for line in params_text.split("\n"):
            if not line.strip() and not current_param:
                continue

            if not line.strip() or not _opens_a_parameter(line):
                current_param.append(line)
                continue

            if current_param:
                param_lines.append("\n".join(current_param))
            current_param = [line]

        if current_param:
            param_lines.append("\n".join(current_param))

        for param_text in param_lines:
            param_info = self._parse_single_parameter(param_text.strip())
            if param_info:
                parameters.append(param_info)

        return parameters

    def _parse_single_parameter(self, param_text: str) -> ParameterDoc | None:
        """Parse a single parameter from text."""
        if not param_text or ":" not in param_text:
            return None

        # Try pattern: name (type): description
        match = re.match(r"(\w+)\s*\(([^)]+)\):\s*(.*)", param_text, re.DOTALL)
        if match:
            name, type_hint, description = match.groups()
            return ParameterDoc(
                name=name.strip(),
                type_hint=type_hint.strip(),
                description=description.strip(),
                optional=OPTIONAL_MARKER in type_hint.lower()
                or DEFAULT_MARKER in description.lower(),
            )

        # Try pattern: name: description
        match = re.match(r"(\w+):\s*(.*)", param_text, re.DOTALL)
        if match:
            name, description = match.groups()
            return ParameterDoc(name=name.strip(), description=description.strip())

        return None

    def _parse_google_returns(self, returns_text: str) -> ReturnDoc | None:
        """Parse Google style returns section."""
        if not returns_text.strip():
            return None

        # Try pattern: type: description
        match = re.match(r"([^:]+):\s*(.*)", returns_text.strip(), re.DOTALL)
        if match:
            type_hint, description = match.groups()
            return ReturnDoc(
                type_hint=type_hint.strip(), description=description.strip()
            )

        # Just description
        return ReturnDoc(description=returns_text.strip())

    def _parse_google_raises(self, raises_text: str) -> list[ExceptionDoc]:
        """Parse Google style raises section."""
        exceptions = []

        for line in raises_text.split("\n"):
            line = line.strip()
            if not line:
                continue

            # Pattern: ExceptionType: description
            if ":" in line:
                parts = line.split(":", 1)
                exceptions.append(
                    ExceptionDoc(
                        exception_type=parts[0].strip(), description=parts[1].strip()
                    )
                )
            else:
                exceptions.append(ExceptionDoc(exception_type=line.strip()))

        return exceptions

    def _parse_numpy_style(self, docstring: str) -> ParsedDocstring:
        """Parse NumPy style docstring (simplified implementation)."""
        # For now, fall back to Google style parsing with some adaptations
        # Full NumPy parsing would require more complex section detection
        return self._parse_google_style(docstring)

    def _parse_sphinx_style(self, docstring: str) -> ParsedDocstring:
        """Parse Sphinx style docstring."""
        result = self._empty_result()

        # Extract summary and description
        lines = docstring.split("\n")
        summary_lines: list[str] = []
        desc_lines = []

        # The `in_description` flag that guarded this loop was only ever
        # cleared on the line before `break`, so it was true at every
        # point it was read.
        for line in lines:
            if line.startswith(SPHINX_DIRECTIVE_PREFIX):
                break
            if not line.strip():
                desc_lines.append(line)
                continue
            if not summary_lines:
                summary_lines.append(line.strip())
                continue
            desc_lines.append(line.strip())

        result.summary = " ".join(summary_lines)
        result.description = "\n".join(desc_lines).strip()

        # Parse Sphinx directives
        result.parameters = self._parse_sphinx_parameters(docstring)
        result.returns = self._parse_sphinx_returns(docstring)
        result.raises = self._parse_sphinx_raises(docstring)

        return result

    def _parse_sphinx_parameters(self, docstring: str) -> list[ParameterDoc]:
        """Parse Sphinx :param: directives."""
        parameters = []

        # Find all :param: directives
        param_matches = SPHINX_PARAM.findall(docstring)
        type_matches = {match[0]: match[1] for match in SPHINX_TYPE.findall(docstring)}

        for param_type, param_name, description in param_matches:
            type_hint = type_matches.get(param_name, param_type)
            parameters.append(
                ParameterDoc(
                    name=param_name,
                    type_hint=type_hint,
                    description=description.strip(),
                )
            )

        return parameters

    def _parse_sphinx_returns(self, docstring: str) -> ReturnDoc | None:
        """Parse Sphinx :returns: directive."""
        return_match = SPHINX_RETURN.search(docstring)
        rtype_match = SPHINX_RTYPE.search(docstring)

        if return_match:
            return ReturnDoc(
                type_hint=rtype_match.group("type") if rtype_match else None,
                description=return_match.group("description").strip(),
            )

        return None

    def _parse_sphinx_raises(self, docstring: str) -> list[ExceptionDoc]:
        """Parse Sphinx :raises: directives."""
        exceptions = []

        raises_matches = SPHINX_RAISES.findall(docstring)
        for exception_type, description in raises_matches:
            exceptions.append(
                ExceptionDoc(
                    exception_type=exception_type, description=description.strip()
                )
            )

        return exceptions

    def _parse_epytext_style(self, docstring: str) -> ParsedDocstring:
        """Parse Epytext style docstring (simplified implementation)."""
        # For now, fall back to basic parsing
        return self._parse_basic_style(docstring)

    def _parse_basic_style(self, docstring: str) -> ParsedDocstring:
        """Parse basic/unstructured docstring."""
        result = self._empty_result()

        lines = docstring.split("\n")
        if lines:
            result.summary = lines[0].strip()
            if len(lines) > 1:
                result.description = "\n".join(lines[1:]).strip()

        return result
