"""The tool section reads the layer that holds the tool results.

Both blocks at the foot of the Standard WHL panel took that panel's own
result, but only one of them belongs to that layer. The four
`*_result` tool fields are declared on `StandardWHLResult` as well as on
`ExternalToolsResult`, so reading the wrong one type-checked, never
raised, and always found `None` — the Standard WHL validator does not
populate them. The panel therefore listed all four tools as missing on a
machine where all four had run.

External Tools has no panel of its own, which is why its results are
rendered here rather than beside it.
"""

from __future__ import annotations

import pytest
from rich.console import Console

from miri_py.linter.integrations.protocol import ExternalToolResult
from miri_py.linter.layers import ValidationLayer
from miri_py.linter.models.report import LinterReport
from miri_py.linter.reporting.enhanced_console import EnhancedConsoleReporter

pytestmark = pytest.mark.unit

TOOL_FIELDS = (
    "check_wheel_contents_result",
    "twine_check_result",
    "pydistcheck_result",
    "pyroma_result",
)


def _ran(passed: bool = True) -> ExternalToolResult:
    """A tool that was present and ran."""
    return ExternalToolResult(passed=passed, available=True)


@pytest.fixture
def report_with_tools(sample_report: LinterReport) -> LinterReport:
    """A report whose four tools ran, recorded where they belong."""
    report = sample_report.model_copy(deep=True)
    for field in TOOL_FIELDS:
        setattr(report.external_tools_result, field, _ran())
        # Explicitly absent on Standard WHL, which is what the real
        # pipeline produces and what made the misread invisible.
        setattr(report.standard_whl_result, field, None)
    return report


def _panel_text(report: LinterReport) -> str:
    """The Standard WHL panel, rendered."""
    console = Console(record=True, width=100, force_terminal=False)
    reporter = EnhancedConsoleReporter(console)
    breakdown = reporter.analyzer.analyze(report)
    reporter._render_layer_panel(report, ValidationLayer.STANDARD_WHL, breakdown, False)
    return console.export_text()


class TestIntegrationPanel:
    """Which layer's tool results the Standard WHL panel shows."""

    def test_tools_that_ran_are_not_reported_missing(
        self, report_with_tools: LinterReport
    ) -> None:
        """The four tools ran, so none is offered an install command.

        Reading `standard_whl_result` here finds four `None`s and prints
        the install hints, which is the defect this pins.
        """
        text = _panel_text(report_with_tools)
        assert "Missing Tools" not in text, (
            "the panel offered install commands for tools that ran - it is "
            "reading the layer that does not hold the results"
        )

    def test_tools_that_are_absent_are_still_reported_missing(
        self, sample_report: LinterReport
    ) -> None:
        """The other direction: nothing ran, so the hints do appear.

        Without this, a panel that rendered no tool section at all would
        satisfy the test above.
        """
        text = _panel_text(sample_report)
        assert "Missing Tools" in text

    def test_the_standard_whl_copies_are_never_consulted(
        self, report_with_tools: LinterReport
    ) -> None:
        """Populating the Standard WHL copies changes nothing.

        They exist on the model and the validator leaves them unset. If
        the panel ever reads them again, this diverges.
        """
        before = _panel_text(report_with_tools)
        decoyed = report_with_tools.model_copy(deep=True)
        for field in TOOL_FIELDS:
            setattr(decoyed.standard_whl_result, field, _ran(passed=False))
        assert _panel_text(decoyed) == before
