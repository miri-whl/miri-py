"""Nested details travel as documents, and the one data-driven key lands.

`StyleDocument.flake8_details` and its five siblings were declared
`dict[str, JsonValue]`, so each producer built its typed details model
and immediately called `as_document()` on it. The models existed; the
dict is what travelled, and a reader reaching into one got no help from
the type checker.

One producer genuinely could not be a model before: `FormatterCheck`
reports its count under a field whose *name* varies by tool — `black`
uses `files_needing_format`, `isort` uses `files_needing_sort` — so it
built a dict keyed by `FormatterTool.count_key`. That name is still
data, but it now lands on a declared field, which is only sound while
every tool's `count_key` names one. That is the first test here.
"""

from __future__ import annotations

import pytest

from miri_py.linter.analyzers.findings.documents import (
    AnnotationDetails,
    BanditDetails,
    Flake8Details,
    FormatterDetails,
    MypyDetails,
    StyleDocument,
)
from miri_py.linter.analyzers.findings.security import BanditFindings
from miri_py.linter.analyzers.findings.style import (
    Flake8Findings,
    FormatterCheck,
    FormatterTool,
)
from miri_py.linter.analyzers.findings.typing_coverage import (
    AnnotationCoverage,
    MypyFindings,
)

pytestmark = pytest.mark.unit


class TestFormatterCountKey:
    """The one field name that is data rather than code."""

    @pytest.mark.parametrize("tool", list(FormatterTool))
    def test_count_key_names_a_declared_field(self, tool: FormatterTool) -> None:
        """Every tool's count key is a field on the details document.

        `FormatterDetails.counting` passes it through `**kwargs`, which
        the type checker cannot verify. A tool whose `count_key` were
        misspelt would raise at construction rather than silently drop
        the count — but only once that tool actually ran, which on a
        machine without it is never.
        """
        assert tool.count_key in FormatterDetails.model_fields

    @pytest.mark.parametrize("tool", list(FormatterTool))
    def test_only_that_tool_s_count_is_published(self, tool: FormatterTool) -> None:
        """One tool's document never carries the other tool's count."""
        published = (
            FormatterCheck(tool=tool, total_files=4, files_needing_change=1)
            .as_details()
            .as_document()
        )

        others = {other.count_key for other in FormatterTool if other is not tool} - {
            tool.count_key
        }
        assert published[tool.count_key] == 1
        assert not (
            others & set(published)
        ), f"{tool.name} published another tool's count key"

    def test_a_diff_is_absent_rather_than_null_when_there_is_none(self) -> None:
        """`exclude_unset` decides this, so the key must stay unset.

        Passing `diff_output=None` would publish a null, which reads as
        "measured, and empty" rather than "not applicable".
        """
        without = (
            FormatterCheck(
                tool=FormatterTool.BLACK, total_files=1, files_needing_change=0
            )
            .as_details()
            .as_document()
        )
        assert "diff_output" not in without

        with_diff = (
            FormatterCheck(
                tool=FormatterTool.BLACK,
                total_files=1,
                files_needing_change=1,
                diff="--- a\n+++ b",
            )
            .as_details()
            .as_document()
        )
        assert with_diff["diff_output"] == "--- a\n+++ b"


class TestNestedDocumentsAreModels:
    """The six nested fields carry documents, not dicts."""

    @pytest.mark.parametrize(
        ("owner", "field", "expected"),
        [
            (StyleDocument, "flake8_details", Flake8Details),
            (StyleDocument, "black_details", FormatterDetails),
            (StyleDocument, "isort_details", FormatterDetails),
        ],
    )
    def test_style_nests_declared_documents(
        self, owner: type, field: str, expected: type
    ) -> None:
        """A nested field names its model, so a reader gets its fields."""
        annotation = owner.model_fields[field].annotation
        assert expected.__name__ in str(
            annotation
        ), f"{owner.__name__}.{field} is {annotation}, not {expected.__name__}"

    def test_producers_return_documents(self) -> None:
        """Each producer hands back its model rather than a flattened copy."""
        assert isinstance(Flake8Findings(file_count=1).as_details(), Flake8Details)
        assert isinstance(BanditFindings(issues=[]).as_details(), BanditDetails)
        assert isinstance(
            AnnotationCoverage(total_functions=1).as_details(), AnnotationDetails
        )
        assert isinstance(MypyFindings().as_metrics(), MypyDetails)
        assert isinstance(
            FormatterCheck(tool=FormatterTool.BLACK, total_files=1).as_details(),
            FormatterDetails,
        )

    def test_nesting_a_document_publishes_the_same_shape(self) -> None:
        """`exclude_unset` recurses, so the nested key set is unchanged.

        This is what the conversion rested on: the parent used to nest
        an already-flattened dict, and now nests a model that the
        parent's own dump flattens. Both must omit unset keys.
        """
        published = (
            AnnotationCoverage(total_functions=4, annotated_functions=3)
            .as_metrics(MypyFindings(score=80.0, errors=1), file_count=2)
            .as_document()
        )

        assert isinstance(published["ast_details"], dict)
        assert isinstance(published["mypy_details"], dict)
        # `note` and `error` are unset on a completed mypy run.
        assert "note" not in published["mypy_details"]
        assert "error" not in published["mypy_details"]
