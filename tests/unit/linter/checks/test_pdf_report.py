"""Unit tests for the branded PDF report renderer."""

import json
from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry
from miri_py.linter.checks.pdf_report import (
    PdfRenderError,
    _presentation_rows,
    render_pdf,
)
from miri_py.linter.checks.report import build_report
from miri_py.linter.checks.runner import run_checks
from tests.unit.linter.checks.test_deprecation_coherence import COHERENT_OVERRIDES
from tests.unit.linter.checks.test_examples_discovery import RICH_OVERRIDES
from tests.unit.linter.checks.test_implementations import build_wheel


def chrome_available() -> bool:
    """Whether a Chrome/Chromium/Edge binary is discoverable."""
    from miri_py.linter.checks.chrome_pdf import find_chrome

    return find_chrome() is not None


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def silver_report(tmp_path: Path, registry: CheckRegistry) -> dict:
    """A lint-report-v1 document for the maximal offline fixture."""
    wheel = build_wheel(tmp_path, {**RICH_OVERRIDES, **COHERENT_OVERRIDES})
    outcomes = run_checks(wheel, registry)
    return build_report(outcomes, registry, "example-pkg", "1.2.0")


@pytest.mark.unit
class TestPresentationRows:
    """The renderer shapes report data without recomputing anything."""

    def test_rows_cover_every_outcome_in_checklist_order(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Category groups cover all 40 outcomes in definition order."""
        categories, _failures = _presentation_rows(
            silver_report(tmp_path, registry), registry
        )
        row_count = sum(len(rows) for _category, rows in categories)
        assert row_count == 40
        assert categories[0][0] == "Packaging Baseline"

    def test_failures_carry_committee_fixes(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Failed checks pair their violations with suggested_fix."""
        report = build_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        _categories, failures = _presentation_rows(report, registry)
        assert failures
        assert all(failure["suggested_fix"] for failure in failures)
        assert all(failure["why"] for failure in failures)
        assert all(failure["compliant"] for failure in failures)
        assert all(
            failure["docs_url"].endswith(f"{failure['check_id'].lower()}.html")
            for failure in failures
        )

    def test_section_bars_precompute_percentages(
        self, tmp_path: Path, registry: CheckRegistry
    ):
        """Bar rows mirror the report's sections with derived percentages."""
        from miri_py.linter.checks.pdf_report import _section_bars

        report = silver_report(tmp_path, registry)
        bars = _section_bars(report)
        assert len(bars) == len(report["sections"])
        assert all(0.0 <= bar["percent"] <= 100.0 for bar in bars)


@pytest.mark.unit
@pytest.mark.skipif(not chrome_available(), reason="no Chrome/Chromium found")
class TestPdfRendering:
    """Actual PDF output (needs an installed browser)."""

    def test_renders_valid_pdf(self, tmp_path: Path, registry: CheckRegistry):
        """The rendered file is a real PDF document."""
        target = tmp_path / "report.pdf"
        render_pdf(silver_report(tmp_path, registry), registry, target)
        assert target.read_bytes()[:5] == b"%PDF-"


@pytest.mark.unit
class TestGracefulDegradation:
    """Without a browser, rendering raises the installation hint."""

    def test_missing_browser_raises_hint(
        self, tmp_path: Path, registry: CheckRegistry, monkeypatch
    ):
        """No discoverable browser yields PdfRenderError with the hint."""
        from miri_py.linter.checks import chrome_pdf

        monkeypatch.setattr(chrome_pdf, "find_chrome", lambda: None)
        with pytest.raises(PdfRenderError, match="Chrome"):
            render_pdf(silver_report(tmp_path, registry), registry, tmp_path / "x.pdf")
