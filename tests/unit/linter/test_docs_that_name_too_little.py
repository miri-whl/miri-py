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

from miri_framework.reporting.lint_report import LintReport, SubstanceDocument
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


def _docs_row(folder: Path) -> SubstanceDocument:
    """Score a wheel whose one guide names one function of many.

    Args:
        folder: Where to build the wheel and write the report.

    Returns:
        The docs row of the report.
    """
    wheel = build_sample_wheel(folder)
    with zipfile.ZipFile(wheel, "a") as archive:
        archive.writestr("sample_pkg/actions.py", MODULE)
        archive.writestr("sample_pkg/docs/guide.md", GUIDE)
    report = folder / "report.json"

    result = CliRunner().invoke(
        miri, ["score", str(wheel), "--format", "json", "-o", str(report)]
    )

    assert not isinstance(result.exception, KeyError), result.exception
    parsed = LintReport.model_validate_json(report.read_text(encoding="utf-8"))
    assert parsed.scores.substance is not None
    rows = {row.name: row for row in parsed.scores.substance.documents}
    return rows["docs/"]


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
        row = _docs_row(tmp_path)

        assert "name 1 of 21" in row.fix
        assert "Cover first: action_" in row.fix
        assert "{" not in row.fix
        assert "example" not in row.fix
