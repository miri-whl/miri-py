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

from ..constants.metadata import LearnerLevel
from ..core.types import ExampleMetadata
from .docstring_models import (
    DEFAULT_CODE_LANGUAGE,
    SECTION_HEADINGS,
    CodeBlock,
    CodeBlockKind,
    DocstringStyle,
    DocstringValidation,
    ExceptionDoc,
    ParameterDoc,
    ParsedDocstring,
    ReturnDoc,
)
from .docstring_styles import DocstringStyleParsing

# A doctest line opens with a prompt and continues with a continuation
# marker; the source follows one space later. Stripping the prompt was
# written as `line.strip()[4:]`, which hardcodes the width of ">>> " in
# a slice that says nothing about what it removes.
# A fenced code block, with an optional language tag. Was compiled
# per instance in `_setup_patterns` alongside three patterns nothing
# ever read.
CODE_BLOCK: Final[re.Pattern[str]] = re.compile(
    r"```(?P<language>\w+)?\n(?P<code>.*?)```", re.DOTALL
)

DOCTEST_PROMPT: Final[str] = ">>>"
DOCTEST_CONTINUATION: Final[str] = "..."
PROMPT_SEPARATOR: Final[str] = " "


# Up to this many parameters, an example counts as simple.
SIMPLE_PARAMETER_LIMIT: Final[int] = 3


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


class DocstringParser(DocstringStyleParsing):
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
        for match in CODE_BLOCK.finditer(docstring):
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
                block.as_code_section() for block in parsed.runnable_examples()
            ],
            # These were `COMPLEXITY_SIMPLE` and `COMPLEXITY_MODERATE`,
            # which are *code* levels — `ExampleMetadata.complexity` is
            # published as `usage-patterns-v1`'s `complexity`, whose
            # enum is the three learner levels and holds neither. The
            # field was a plain `str`, so nothing said so. The
            # threshold's meaning is unchanged: few parameters is the
            # easier read.
            complexity=(
                LearnerLevel.BEGINNER
                if len(parsed.parameters) <= SIMPLE_PARAMETER_LIMIT
                else LearnerLevel.INTERMEDIATE
            ),
            tags=[],
            use_case=USE_CASE_DOCUMENTATION,
        )
