"""
Comprehensive docstring parser for MIRI Standard

Parses and extracts structured information from Python docstrings in multiple formats:
- Google style docstrings
- NumPy/SciPy style docstrings
- Sphinx style docstrings
- Epytext style docstrings

Provides detailed extraction of parameters, returns, raises, examples, and code blocks.
"""

import ast
import re
from collections.abc import Callable
from enum import Enum
from typing import Final

from ..constants.metadata import COMPLEXITY_MODERATE, COMPLEXITY_SIMPLE
from ..core.types import CodeSection, ExampleMetadata
from .docstring_models import (
    DEFAULT_CODE_LANGUAGE,
    SECTION_HEADER_SUFFIX,
    SECTION_HEADERS,
    SECTION_HEADINGS,
    CodeBlock,
    CodeBlockKind,
    DocstringSection,
    DocstringStyle,
    DocstringValidation,
    ExceptionDoc,
    ParameterDoc,
    ParsedDocstring,
    ReturnDoc,
    section_text,
)

# A doctest line opens with a prompt and continues with a continuation
# marker; the source follows one space later. Stripping the prompt was
# written as `line.strip()[4:]`, which hardcodes the width of ">>> " in
# a slice that says nothing about what it removes.
DOCTEST_PROMPT: Final[str] = ">>>"
DOCTEST_CONTINUATION: Final[str] = "..."
PROMPT_SEPARATOR: Final[str] = " "

# How a parameter's type or description says it is optional.
OPTIONAL_MARKER: Final[str] = "optional"
DEFAULT_MARKER: Final[str] = "default"

# What separates a name, or an exception, from its description.
DESCRIPTION_SEPARATOR: Final[str] = ":"

# Up to this many parameters, an example counts as simple.
SIMPLE_PARAMETER_LIMIT: Final[int] = 3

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


UNTITLED: Final[str] = "Untitled"
USE_CASE_DOCUMENTATION: Final[str] = "documentation"


def _doctest_block(lines: list[str]) -> CodeBlock:
    """One doctest, as a code block.

    Args:
        lines: Its lines, prompts included, in order.

    Returns:
        The block.
    """
    return CodeBlock(
        code="\n".join(lines),
        type=CodeBlockKind.DOCTEST,
        executable=True,
    )


def _without_prompt(line: str) -> str:
    """One doctest line with its prompt removed.

    Args:
        line: The line as written, prompt included.

    Returns:
        The Python source after the prompt, keeping the indentation a
        continuation line carries.
    """
    stripped = line.strip()
    if stripped.startswith(DOCTEST_PROMPT):
        return stripped.removeprefix(DOCTEST_PROMPT).removeprefix(PROMPT_SEPARATOR)
    return stripped.removeprefix(DOCTEST_CONTINUATION).removeprefix(PROMPT_SEPARATOR)


def _doctest_source(code: str) -> str:
    """The Python a doctest runs, without its prompts or its output.

    Args:
        code: The doctest block, prompts and expected output included.

    Returns:
        The source, or "" when the block carries no prompted lines.
    """
    return "\n".join(
        _without_prompt(line)
        for line in code.split("\n")
        if line.strip().startswith((DOCTEST_PROMPT, DOCTEST_CONTINUATION))
    )


def _syntax_error_in(source: str) -> str:
    """Whether a fragment parses, and why not when it does not.

    Args:
        source: Python source.

    Returns:
        The parse error, or "" when it parses.
    """
    try:
        ast.parse(source)
    except SyntaxError as error:
        return str(error)
    return ""


class DocstringFormat(Enum):
    """Supported docstring formats."""

    GOOGLE = "google"
    NUMPY = "numpy"
    SPHINX = "sphinx"
    EPYTEXT = "epytext"
    AUTO = "auto"  # Auto-detect format


# `ParameterInfo`, `ReturnInfo` and `ExceptionInfo` were hand-rolled
# classes here whose only job was to be flattened by `to_dict()` on the
# way out — so this parser had real types internally and threw them away
# at its own boundary, leaving every consumer to index a dict whose keys
# no longer matched the attributes they came from. They are models in
# `docstring_models` now, and the parser returns them.
ParameterInfo = ParameterDoc
ReturnInfo = ReturnDoc
ExceptionInfo = ExceptionDoc


class DocstringParser:
    """Comprehensive docstring parser supporting multiple formats.

    Supports parsing of:
    - Google style docstrings
    - NumPy/SciPy style docstrings
    - Sphinx style docstrings
    - Epytext style docstrings

    Provides detailed extraction of parameters, returns, raises, examples, and code blocks.
    """

    def __init__(
        self, format_preference: DocstringFormat = DocstringFormat.AUTO
    ) -> None:
        """Initialize docstring parser.

        Args:
            format_preference: Preferred docstring format for parsing
        """
        self.format_preference = format_preference
        self._setup_patterns()

    def _setup_patterns(self) -> None:
        """Set up regex patterns for different docstring formats."""
        # Google style patterns
        self.google_section_pattern = re.compile(r"^(\s*)(\w+):\s*$", re.MULTILINE)

        # NumPy style patterns
        self.numpy_section_pattern = re.compile(
            r"^(\s*)(\w+)\s*\n\s*-+\s*$", re.MULTILINE
        )

        # Sphinx style patterns
        self.sphinx_param_pattern = re.compile(
            r":param\s+(\w+)\s+(\w+):\s*(.+)", re.MULTILINE
        )
        self.sphinx_type_pattern = re.compile(r":type\s+(\w+):\s*(.+)", re.MULTILINE)
        self.sphinx_return_pattern = re.compile(
            r":returns?:\s*(?P<description>.+)", re.MULTILINE
        )
        self.sphinx_rtype_pattern = re.compile(r":rtype:\s*(?P<type>.+)", re.MULTILINE)
        self.sphinx_raises_pattern = re.compile(
            r":raises\s+(\w+):\s*(.+)", re.MULTILINE
        )

        # Code block patterns
        self.code_block_pattern = re.compile(
            r"```(?P<language>\w+)?\n(?P<code>.*?)```", re.DOTALL
        )
        self.doctest_pattern = re.compile(r">>>\s+(.+?)(?=\n(?!\s*\.{3})|$)", re.DOTALL)

    def parse_docstring(
        self, docstring: str, format_hint: DocstringFormat | None = None
    ) -> ParsedDocstring:
        """Parse a docstring and extract comprehensive structured information.

        Args:
            docstring: Raw docstring text
            format_hint: Optional format hint to override auto-detection

        Returns:
            Comprehensive parsed docstring information including:
            - summary: Brief one-line description
            - description: Detailed description
            - parameters: List of parameter information
            - returns: Return value information
            - yields: Yield information for generators
            - raises: Exception information
            - examples: Code examples and doctests
            - notes: Additional notes
            - references: References and citations
            - see_also: Related functions/classes
            - format: Detected docstring format
            - code_blocks: Extracted code blocks
            - validation: Validation results for examples
        """
        if not docstring or not docstring.strip():
            return self._empty_result()

        cleaned_docstring = self._clean_docstring(docstring)

        # AUTO means detect. It was truthy, so `format_hint or detect()`
        # took it as an answer rather than a request, skipped detection,
        # fell through to basic parsing and then raised ValueError
        # converting "auto" to a DocstringStyle.
        requested = format_hint or DocstringFormat.AUTO
        detected_format = (
            self._detect_format(cleaned_docstring)
            if requested is DocstringFormat.AUTO
            else requested
        )

        result = self._parser_for(detected_format)(cleaned_docstring)

        # Add metadata
        result.format = DocstringStyle(detected_format.value)
        result.raw_docstring = docstring

        # Extract and validate code examples
        result.code_blocks = self._extract_code_blocks(cleaned_docstring)
        result.doctests = self._extract_doctests(cleaned_docstring)
        result.validation = self._validate_examples(result.code_blocks, result.doctests)

        return result

    def _parser_for(self, style: DocstringFormat) -> Callable[[str], ParsedDocstring]:
        """The parser for one format.

        Args:
            style: The format to parse as.

        Returns:
            Its parse method, or basic parsing when the format has no
            dedicated parser.
        """
        parsers: dict[DocstringFormat, Callable[[str], ParsedDocstring]] = {
            DocstringFormat.GOOGLE: self._parse_google_style,
            DocstringFormat.NUMPY: self._parse_numpy_style,
            DocstringFormat.SPHINX: self._parse_sphinx_style,
            DocstringFormat.EPYTEXT: self._parse_epytext_style,
        }
        return parsers.get(style, self._parse_basic_style)

    def _empty_result(self) -> ParsedDocstring:
        """A docstring that declared nothing.

        The fourteen keys this used to spell out are the model's
        defaults now, so the empty case and the declared shape cannot
        drift apart.

        Returns:
            The empty result.
        """
        return ParsedDocstring()

    def _clean_docstring(self, docstring: str) -> str:
        """Clean and normalize docstring text."""
        # Remove common indentation
        lines = docstring.expandtabs().splitlines()
        if not lines:
            return ""

        # Find minimum indentation (excluding first line and empty lines)
        indents = []
        for line in lines[1:]:
            stripped = line.lstrip()
            if stripped:
                indents.append(len(line) - len(stripped))

        if indents:
            min_indent = min(indents)
            # Remove common indentation
            lines = [lines[0]] + [
                line[min_indent:] if len(line) >= min_indent else line
                for line in lines[1:]
            ]

        return "\n".join(lines).strip()

    def _detect_format(self, docstring: str) -> DocstringFormat:
        """Auto-detect docstring format based on patterns."""
        # Check for Sphinx style (most specific patterns first)
        if (
            re.search(r":param\s+\w+:", docstring)
            or re.search(r":returns?:", docstring)
            or re.search(r":raises\s+\w+:", docstring)
        ):
            return DocstringFormat.SPHINX

        # Check for NumPy style (section headers with underlines)
        if re.search(r"\w+\s*\n\s*-{3,}", docstring):
            return DocstringFormat.NUMPY

        # Check for Google style (section headers with colons)
        if any(heading in docstring for heading in SECTION_HEADINGS):
            return DocstringFormat.GOOGLE

        # Check for Epytext style
        if re.search(r"@\w+:", docstring):
            return DocstringFormat.EPYTEXT

        # Google is the fallback. The check that stood here asked whether
        # the text mentioned "args", "returns" or "raises" and returned
        # GOOGLE — above a line that returns GOOGLE regardless, so it
        # decided nothing and the BASIC case it was written for was
        # already unreachable.
        return DocstringFormat.GOOGLE

    def _parse_google_style(self, docstring: str) -> ParsedDocstring:
        """Parse Google style docstring."""
        result = self._empty_result()

        lines = docstring.split("\n")
        if not lines:
            return result

        # Extract summary (first non-empty line)
        summary_lines: list[str] = []
        desc_start = 0

        for i, line in enumerate(lines):
            if line.strip():
                summary_lines.append(line.strip())
                if line.strip().endswith(".") or i == len(lines) - 1:
                    desc_start = i + 1
                    break
            elif summary_lines:
                desc_start = i
                break

        result.summary = " ".join(summary_lines)

        # Parse sections
        sections = self._parse_google_sections(lines[desc_start:])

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

    def _parse_single_parameter(self, param_text: str) -> ParameterInfo | None:
        """Parse a single parameter from text."""
        if not param_text or ":" not in param_text:
            return None

        # Try pattern: name (type): description
        match = re.match(r"(\w+)\s*\(([^)]+)\):\s*(.*)", param_text, re.DOTALL)
        if match:
            name, type_hint, description = match.groups()
            return ParameterInfo(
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
            return ParameterInfo(name=name.strip(), description=description.strip())

        return None

    def _parse_google_returns(self, returns_text: str) -> ReturnDoc | None:
        """Parse Google style returns section."""
        if not returns_text.strip():
            return None

        # Try pattern: type: description
        match = re.match(r"([^:]+):\s*(.*)", returns_text.strip(), re.DOTALL)
        if match:
            type_hint, description = match.groups()
            return ReturnInfo(
                type_hint=type_hint.strip(), description=description.strip()
            )

        # Just description
        return ReturnInfo(description=returns_text.strip())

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
                    ExceptionInfo(
                        exception_type=parts[0].strip(), description=parts[1].strip()
                    )
                )
            else:
                exceptions.append(ExceptionInfo(exception_type=line.strip()))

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
        param_matches = self.sphinx_param_pattern.findall(docstring)
        type_matches = {
            match[0]: match[1] for match in self.sphinx_type_pattern.findall(docstring)
        }

        for param_type, param_name, description in param_matches:
            type_hint = type_matches.get(param_name, param_type)
            parameters.append(
                ParameterInfo(
                    name=param_name,
                    type_hint=type_hint,
                    description=description.strip(),
                )
            )

        return parameters

    def _parse_sphinx_returns(self, docstring: str) -> ReturnDoc | None:
        """Parse Sphinx :returns: directive."""
        return_match = self.sphinx_return_pattern.search(docstring)
        rtype_match = self.sphinx_rtype_pattern.search(docstring)

        if return_match:
            return ReturnInfo(
                type_hint=rtype_match.group("type") if rtype_match else None,
                description=return_match.group("description").strip(),
            )

        return None

    def _parse_sphinx_raises(self, docstring: str) -> list[ExceptionDoc]:
        """Parse Sphinx :raises: directives."""
        exceptions = []

        raises_matches = self.sphinx_raises_pattern.findall(docstring)
        for exception_type, description in raises_matches:
            exceptions.append(
                ExceptionInfo(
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

    def _parse_examples_section(self, examples_text: str) -> list[CodeBlock]:
        """Parse examples section and extract code examples."""
        examples = []

        # Split by common example separators
        example_blocks = re.split(r"\n\s*(?:Example|>>>|\.\.\. )", examples_text)

        for i, block in enumerate(example_blocks):
            if block.strip():
                examples.append(
                    CodeBlock(
                        title=f"Example {i + 1}",
                        code=block.strip(),
                        language=DEFAULT_CODE_LANGUAGE,
                        executable=DOCTEST_PROMPT in block,
                        type=CodeBlockKind.EXAMPLE,
                    )
                )

        return examples

    def _extract_code_blocks(self, docstring: str) -> list[CodeBlock]:
        """Extract code blocks from docstring."""
        code_blocks = []

        # Find markdown-style code blocks
        for match in self.code_block_pattern.finditer(docstring):
            language = match.group("language") or DEFAULT_CODE_LANGUAGE
            code = match.group("code").strip()

            code_blocks.append(
                CodeBlock(
                    language=language,
                    code=code,
                    type=CodeBlockKind.CODE_BLOCK,
                    executable=language.lower() == DEFAULT_CODE_LANGUAGE,
                )
            )

        return code_blocks

    def _extract_doctests(self, docstring: str) -> list[CodeBlock]:
        """Every doctest a docstring carries.

        A prompt opens a test; continuation and blank lines extend it;
        the first ordinary line after a prompt is its expected output
        and closes it. A closed test stays pending until the next
        prompt or the end of the docstring, so its output is not lost.

        Args:
            docstring: The raw docstring.

        Returns:
            The doctests, in order.
        """
        doctests: list[CodeBlock] = []
        current: list[str] = []
        in_test = False

        for line in docstring.split("\n"):
            stripped = line.strip()

            if stripped.startswith(DOCTEST_PROMPT):
                if current and not in_test:
                    doctests.append(_doctest_block(current))
                    current = []
                current.append(line)
                in_test = True
                continue

            if not in_test:
                # Prose between tests. The branch that stood here also
                # tried to flush a pending test, which it could never
                # do: reaching it required `in_test` to be false, and
                # the flush was guarded on it being true.
                continue

            if not stripped or stripped.startswith(DOCTEST_CONTINUATION):
                current.append(line)
                continue

            current.append(line)
            in_test = False

        if current:
            doctests.append(_doctest_block(current))

        return doctests

    def _validate_examples(
        self, code_blocks: list[CodeBlock], doctests: list[CodeBlock]
    ) -> DocstringValidation:
        """Whether the docstring's own examples parse.

        Args:
            code_blocks: Fenced blocks found in the docstring.
            doctests: Doctest blocks found in the docstring.

        Returns:
            The verdict, listing what failed.
        """
        validation = DocstringValidation()

        for index, block in enumerate(code_blocks, start=1):
            if not block.executable:
                continue
            if block.language != DEFAULT_CODE_LANGUAGE:
                continue
            error = _syntax_error_in(block.code)
            if not error:
                continue
            validation.valid = False
            validation.errors.append(f"Code block {index}: {error}")

        for index, test in enumerate(doctests, start=1):
            if not test.executable:
                continue
            source = _doctest_source(test.code)
            if not source:
                continue
            error = _syntax_error_in(source)
            if not error:
                continue
            validation.valid = False
            validation.errors.append(f"Doctest {index}: {error}")

        return validation

    def extract_metadata(self, docstring: str) -> ExampleMetadata:
        """Extract metadata for MIRI Standard from docstring.

        Args:
            docstring: Raw docstring text

        Returns:
            ExampleMetadata object with extracted information
        """
        parsed = self.parse_docstring(docstring)

        return ExampleMetadata(
            title=parsed.summary or UNTITLED,
            description=parsed.description,
            code_sections=[
                CodeSection(
                    code=block.code,
                    language=block.language,
                    title=block.title,
                    executable=block.executable,
                )
                for block in parsed.runnable_examples()
            ],
            complexity=(
                COMPLEXITY_SIMPLE
                if len(parsed.parameters) <= SIMPLE_PARAMETER_LIMIT
                else COMPLEXITY_MODERATE
            ),
            tags=[],
            use_case=USE_CASE_DOCUMENTATION,
        )
