"""Running black and isort in check mode.

`_run_black_analysis` and `_run_isort_analysis` were the same twenty
lines twice over — the same availability guard, the same return-code
branch, the same compliance division — differing only in which stream
carries the count, what to count in it, and what the report calls the
non-compliant total. `_has_black` and `_has_isort` were the same five
lines twice.

The difference is data on `FormatterTool` now, so there is one body.
The published key names are preserved: black reports
`files_needing_format`, isort reports `files_needing_sort`.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.findings import FormatterCheck, FormatterTool


class TestToolVocabulary:
    """What distinguishes the two formatters."""

    def test_black(self) -> None:
        """black counts reformat notices on stdout."""
        assert FormatterTool.BLACK.count_key == "files_needing_format"
        assert FormatterTool.BLACK.marker == "would reformat"
        assert FormatterTool.BLACK.reads_stderr is False

    def test_isort(self) -> None:
        """isort counts errors on stderr."""
        assert FormatterTool.ISORT.count_key == "files_needing_sort"
        assert FormatterTool.ISORT.marker == "ERROR:"
        assert FormatterTool.ISORT.reads_stderr is True

    def test_each_tool_has_its_own_key(self) -> None:
        """The two count keys must not collide."""
        keys = {tool.count_key for tool in FormatterTool}

        assert len(keys) == len(list(FormatterTool))

    @pytest.mark.parametrize("tool", list(FormatterTool))
    def test_note_names_the_tool(self, tool: FormatterTool) -> None:
        """The unavailable note is derived, not written per tool."""
        assert tool.note == f"{tool.value} not available"


class TestCompliance:
    """The division both bodies used to do."""

    def test_all_files_compliant(self) -> None:
        """Nothing to change is full compliance."""
        check = FormatterCheck(tool=FormatterTool.BLACK, total_files=10)

        assert check.compliance() == 100.0

    def test_some_files_need_changing(self) -> None:
        """(total - needing) / total * 100."""
        check = FormatterCheck(
            tool=FormatterTool.ISORT, files_needing_change=2, total_files=10
        )

        assert check.compliance() == 80.0

    def test_no_files_is_not_a_division(self) -> None:
        """An empty package is compliant, not an error."""
        assert FormatterCheck(tool=FormatterTool.BLACK).compliance() == 100.0

    def test_an_unavailable_tool_measures_nothing(self) -> None:
        """None rather than a number.

        A number here would let an unmeasured tool read as a perfect
        one, which is the mistake the old `.get(key, 100.0)` default
        would have made had it ever fired.
        """
        assert FormatterCheck.unavailable(FormatterTool.BLACK).compliance() is None


class TestPublishedShape:
    """The details documents, unchanged from the dict literals."""

    def test_black_compliant(self) -> None:
        """Black's clean shape."""
        assert FormatterCheck(
            tool=FormatterTool.BLACK, total_files=10
        ).as_details().as_document() == {
            "compliance": 100.0,
            "files_needing_format": 0,
            "total_files": 10,
        }

    def test_isort_with_findings(self) -> None:
        """isort's dirty shape, including the diff."""
        details = (
            FormatterCheck(
                tool=FormatterTool.ISORT,
                files_needing_change=2,
                total_files=10,
                diff="a diff",
            )
            .as_details()
            .as_document()
        )

        assert details == {
            "compliance": 80.0,
            "files_needing_sort": 2,
            "total_files": 10,
            "diff_output": "a diff",
        }

    @pytest.mark.parametrize("tool", list(FormatterTool))
    def test_unavailable_shape(self, tool: FormatterTool) -> None:
        """Two keys and the reason, as before."""
        assert FormatterCheck.unavailable(tool).as_details().as_document() == {
            "compliance": None,
            "note": f"{tool.value} not available",
        }

    def test_no_diff_key_when_there_is_no_diff(self) -> None:
        """A compliant run published no `diff_output`."""
        assert (
            "diff_output"
            not in FormatterCheck(tool=FormatterTool.BLACK, total_files=1)
            .as_details()
            .as_document()
        )
