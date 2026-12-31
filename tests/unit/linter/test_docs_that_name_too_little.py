"""Docs with code in every page that still name almost none of the package.

The docs row filled the text written for examples, and left out three of its
values. `miri score` stopped with `KeyError: 'gap'` on such a wheel, and the
text would have told its reader to write examples.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_framework.reporting.lint_report import (
    LintReport,
    SubstanceDocument,
    SubstanceMetrics,
)
from miri_py.app.cli import miri
from tests.support.wheels import build_sample_wheel

#: Enough functions that naming one of them is under the 10% floor.
FUNCTIONS: Final[int] = 20
MODULE: Final[str] = "\n\n".join(
    f'def action_{number}() -> int:\n    """Return {number}."""\n    return {number}'
    for number in range(FUNCTIONS)
)
GUIDE: Final[str] = (
    "# Guide\n\n```python\nfrom sample_pkg.actions import action_0\n\n"
    "action_0()\n```\n"
)


def _substance(folder: Path, guide: str = GUIDE) -> SubstanceMetrics:
    """Score a wheel with many functions and at most one guide.

    Args:
        folder: Where to build the wheel and write the report.
        guide: The guide's text; empty for a wheel without one.

    Returns:
        The report's coverage lenses.
    """
    wheel = build_sample_wheel(folder)
    with zipfile.ZipFile(wheel, "a") as archive:
        archive.writestr("sample_pkg/actions.py", MODULE)
        if guide:
            archive.writestr("sample_pkg/docs/guide.md", guide)
    report = folder / "report.json"

    result = CliRunner().invoke(
        miri, ["score", str(wheel), "--format", "json", "-o", str(report)]
    )

    assert not isinstance(result.exception, KeyError), result.exception
    parsed = LintReport.model_validate_json(report.read_text(encoding="utf-8"))
    assert parsed.scores.substance is not None
    return parsed.scores.substance


def _docs_row(substance: SubstanceMetrics) -> SubstanceDocument:
    """The docs row.

    Args:
        substance: The report's coverage lenses.

    Returns:
        The row.
    """
    return next(row for row in substance.documents if row.name == "docs/")


@pytest.mark.unit
class TestDocsThatNameTooLittle:
    """The row says what is missing, in words about docs."""

    def test_the_wheel_is_scored_and_the_fix_is_about_docs(
        self, tmp_path: Path
    ) -> None:
        """The report is written, and its advice fits a page that exists.

        Args:
            tmp_path: Where the wheel and the report go.
        """
        row = _docs_row(_substance(tmp_path))

        assert "name 1 of 21" in row.fix
        assert "Cover first: action_" in row.fix
        assert "{" not in row.fix
        assert "example" not in row.fix

    def test_it_does_not_ask_for_a_symbol_the_docs_name(self, tmp_path: Path) -> None:
        """The list was worked out from the examples, whatever the docs said.

        Args:
            tmp_path: Where the wheel and the report go.
        """
        fix = _docs_row(_substance(tmp_path)).fix

        asked = fix.partition("Cover first: ")[2].split(", ")
        assert "action_1" in asked
        assert "action_0" not in asked


@pytest.mark.unit
class TestTheWorkOrderListsTheDocs:
    """A docs row with a fix is work, and the work order lists it."""

    @pytest.mark.parametrize(
        ("guide", "unit"),
        [
            (GUIDE, "doc file(s) to edit"),
            ("", "doc file(s) to write"),
        ],
    )
    def test_a_fix_is_at_least_one_file(
        self, tmp_path: Path, guide: str, unit: str
    ) -> None:
        """Both of these fixes were priced at nothing and left out.

        Args:
            tmp_path: Where the wheel and the report go.
            guide: The guide's text; empty for none.
            unit: What the row counts.
        """
        substance = _substance(tmp_path, guide)
        row = _docs_row(substance)

        assert (row.effort, row.effort_unit) == (1, unit)
        assert row in substance.work_order()
