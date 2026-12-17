"""The section vocabulary, and what reading it wrong cost.

One list of section names was written three times in two files: as a
frozenset of lowercased headings, as eight inline `"args" in sections or
...` chains, and as a title-cased list used for format detection. The
three had drifted, so `Params:` and `Param:` were recognised as headings
and then read by nobody — their parameters were parsed into a section
and dropped on the floor.

`extract_metadata` had a second, unrelated break: it subscripted the
parse result after that result became a model, so every call raised
`TypeError`. Nothing caught it because nothing calls it.
"""

from __future__ import annotations

import pytest

from miri_py.constants.metadata import LearnerLevel
from miri_py.features.generate.engine.parsers.docstring_models import (
    SECTION_ALIASES,
    SECTION_HEADER_SUFFIX,
    SECTION_HEADERS,
    SECTION_HEADINGS,
    DocstringSection,
    DocstringStyle,
    section_text,
)
from miri_py.features.generate.engine.parsers.docstring_parser import (
    DocstringFormat,
    DocstringParser,
    _doctest_source,
    _syntax_error_in,
    _without_prompt,
)


@pytest.fixture
def parser() -> DocstringParser:
    """A parser.

    Returns:
        The parser under test.
    """
    return DocstringParser()


class TestParameterSpellings:
    """Every spelling of the parameters heading is read."""

    @pytest.mark.parametrize(
        "heading", ["Args", "Arguments", "Parameters", "Params", "Param"]
    )
    def test_every_alias_yields_its_parameters(
        self, parser: DocstringParser, heading: str
    ) -> None:
        """A parameters section is read under any of its names."""
        parsed = parser.parse_docstring(
            f"Summary.\n\n    {heading}:\n        alpha (int): The first one.\n"
        )

        assert [p.name for p in parsed.parameters] == ["alpha"]

    def test_every_recognised_heading_has_a_reader(self) -> None:
        """No heading is recognised that nothing then reads.

        This is the invariant the three hand-written copies broke.
        """
        readable = {alias for aliases in SECTION_ALIASES.values() for alias in aliases}
        recognised = {
            header.removesuffix(SECTION_HEADER_SUFFIX) for header in SECTION_HEADERS
        }

        assert recognised <= readable

    def test_the_two_heading_forms_stay_in_step(self) -> None:
        """The matched form and the written form are one vocabulary."""
        assert {h.lower() for h in SECTION_HEADINGS} == SECTION_HEADERS

    def test_description_is_not_a_heading(self) -> None:
        """The implicit leading section is never matched as a heading."""
        assert "description:" not in SECTION_HEADERS


class TestSectionText:
    """Reading a section by identity rather than by spelling."""

    def test_reads_whichever_spelling_is_present(self) -> None:
        """Any alias resolves to the same section."""
        assert section_text({"params": "body"}, DocstringSection.ARGS) == "body"

    def test_absent_section_is_empty(self) -> None:
        """A missing section reads as empty, not as an error."""
        assert section_text({}, DocstringSection.RAISES) == ""

    def test_first_present_alias_wins(self) -> None:
        """Aliases are tried in declared order."""
        sections = {"args": "first", "parameters": "second"}

        assert section_text(sections, DocstringSection.ARGS) == "first"


class TestDoctestPrompts:
    """Stripping a prompt without hardcoding its width."""

    @pytest.mark.parametrize(
        ("line", "expected"),
        [
            (">>> x = 1", "x = 1"),
            (">>>", ""),
            ("...     print(i)", "    print(i)"),
            (">>> ...", "..."),
        ],
    )
    def test_prompt_removal(self, line: str, expected: str) -> None:
        """The source survives, and a continuation keeps its indent."""
        assert _without_prompt(line) == expected

    def test_source_drops_expected_output(self) -> None:
        """Only prompted lines are source; the rest is output."""
        block = ">>> for i in range(2):\n...     print(i)\n0\n1"

        assert _doctest_source(block) == "for i in range(2):\n    print(i)"

    def test_block_without_prompts_has_no_source(self) -> None:
        """Prose alone yields nothing to parse."""
        assert _doctest_source("just words") == ""


class TestSyntaxErrors:
    """What the example validator reports."""

    def test_valid_source_reports_nothing(self) -> None:
        """A fragment that parses returns no error."""
        assert _syntax_error_in("x = 1") == ""

    def test_broken_source_reports_why(self) -> None:
        """A fragment that does not parse says so."""
        assert _syntax_error_in("def (") != ""

    def test_a_broken_doctest_fails_validation(self, parser: DocstringParser) -> None:
        """A doctest that cannot parse is reported."""
        parsed = parser.parse_docstring(
            "Summary.\n\n    Examples:\n        >>> def (\n"
        )

        assert not parsed.validation.valid
        assert parsed.validation.errors


class TestExtractMetadata:
    """The method that raised TypeError on every call."""

    def test_returns_metadata(self, parser: DocstringParser) -> None:
        """It reads the parse result instead of subscripting it."""
        metadata = parser.extract_metadata(
            "Sum.\n\n    Args:\n        a (int): one.\n\n"
            "    Examples:\n        >>> f()\n"
        )

        assert metadata.title == "Sum."
        # Was `COMPLEXITY_SIMPLE`. `ExampleMetadata.complexity` is
        # published as `usage-patterns-v1`'s `complexity`, whose enum
        # holds no code level; the threshold means the same thing.
        assert metadata.complexity is LearnerLevel.BEGINNER
        assert len(metadata.code_sections) == 1

    def test_untitled_when_there_is_no_summary(self, parser: DocstringParser) -> None:
        """An empty docstring still produces a titled record."""
        assert parser.extract_metadata("").title == "Untitled"

    def test_many_parameters_step_up_a_level(self, parser: DocstringParser) -> None:
        """Past the limit, complexity steps up."""
        args = "\n".join(f"        p{i} (int): one." for i in range(4))
        metadata = parser.extract_metadata(f"Sum.\n\n    Args:\n{args}\n")

        assert len(metadata.code_sections) == 0
        assert metadata.complexity is LearnerLevel.INTERMEDIATE


class TestFormatDispatch:
    """Choosing a parser, and what AUTO used to do."""

    def test_auto_hint_still_detects(self, parser: DocstringParser) -> None:
        """AUTO asks for detection rather than answering it.

        `format_hint or self._detect_format(...)` took AUTO as an answer,
        skipped detection, fell through to basic parsing, and then
        raised ValueError converting "auto" to a DocstringStyle.
        """
        parsed = parser.parse_docstring(
            "Summary.\n\n    Args:\n        a (int): one.\n",
            DocstringFormat.AUTO,
        )

        assert parsed.format == DocstringStyle.GOOGLE
        assert len(parsed.parameters) == 1

    def test_no_hint_detects(self, parser: DocstringParser) -> None:
        """Detection is the default."""
        parsed = parser.parse_docstring("Summary.\n\n    :param a: one.\n")

        assert parsed.format == DocstringStyle.SPHINX

    def test_explicit_hint_overrides_detection(self, parser: DocstringParser) -> None:
        """A real format is honoured over what detection would say."""
        parsed = parser.parse_docstring(
            "Summary.\n\n    Args:\n        a (int): one.\n",
            DocstringFormat.SPHINX,
        )

        assert parsed.format == DocstringStyle.SPHINX

    @pytest.mark.parametrize("style", list(DocstringFormat))
    def test_every_format_has_a_parser(
        self, parser: DocstringParser, style: DocstringFormat
    ) -> None:
        """No member of the enum dispatches to nothing."""
        assert parser._parser_for(style) is not None
