"""A score of 90 or more graded Silver is shown with the reason.

The band drops when MIRI-PY-005 did not pass. A reader who sees "98%" and
"silver" together, and nothing else, takes it for a mistake.
"""

import io
from pathlib import Path

import pytest
from rich.console import Console

from miri_framework.engine.policy import get_policy
from miri_framework.reporting.pdf_summary import _verdict_line
from miri_framework.reporting.report import build_lint_report
from miri_py.features import score
from miri_py.features.build.service import steps
from miri_py.features.score.cli.render import render_summary
from miri_py.features.score.engine import CheckOutcome, get_registry
from miri_py.features.score.engine.lint_report import LintReport, ReportArtifact
from miri_py.features.score.service.score import ScoreRun

(PROVENANCE,) = get_policy().gold_requires
REASON = f"Silver: Gold also needs {PROVENANCE} to pass"


def _report(*, attested: bool) -> LintReport:
    """A report on a wheel that passes everything, provenance aside.

    Args:
        attested: Whether the provenance check passes too.

    Returns:
        The report.
    """
    registry = get_registry()
    outcomes = [
        (
            CheckOutcome.passed(check)
            if attested or check.id != PROVENANCE
            else CheckOutcome.failed(check, [])
        )
        for check in registry.active()
    ]
    return build_lint_report(outcomes, registry, "demo", "1.0.0")


@pytest.mark.unit
@pytest.mark.parametrize("attested", [True, False])
class TestTheReasonIsShown:
    """Shown when provenance held the wheel back, and only then."""

    def test_on_the_console(self, attested: bool) -> None:
        """The summary panel carries the line.

        Args:
            attested: Whether the provenance check passes.
        """
        console = Console(file=io.StringIO(), width=100)

        render_summary(console, _report(attested=attested), get_registry())

        assert isinstance(console.file, io.StringIO)
        assert (REASON in console.file.getvalue()) is not attested

    def test_in_the_pdf(self, attested: bool) -> None:
        """The verdict under the scale carries it.

        Args:
            attested: Whether the provenance check passes.
        """
        line = _verdict_line(_report(attested=attested))

        assert (REASON in line) is not attested

    def test_in_the_build_output(
        self, attested: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The line that prints the grade carries it.

        Args:
            attested: Whether the provenance check passes.
            tmp_path: Where the wheel would be.
            monkeypatch: Replaces the scoring run with the report above.
        """
        report = _report(attested=attested)
        monkeypatch.setattr(
            score,
            "score_wheel",
            lambda wheel, previous_releases: ScoreRun(
                report=report,
                outcomes=[],
                registry=get_registry(),
                artifact=ReportArtifact(),
            ),
        )
        notes = steps.StepNotes()

        steps.attest_wheels([tmp_path / "demo.whl"], notes, attest=False)

        said = " ".join(note.text for note in notes.notes)
        assert (REASON in said) is not attested
