"""Every check id in the PDF links to its definition on the standard."""

from pathlib import Path

import pytest

from miri_py.linter.checks import CheckRegistry
from miri_py.linter.checks.constants import CHECKS_SOURCE_TREE
from miri_py.linter.checks.pdf_report import _presentation_rows
from miri_py.linter.checks.report import build_lint_report
from miri_py.linter.checks.runner import run_checks
from tests.unit.linter.checks.test_implementations import build_wheel


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


@pytest.mark.unit
class TestCheckIdsLinkOut:
    """A report that names a check says where the check is defined."""

    def test_every_row_carries_a_docs_url(self, tmp_path: Path, registry):
        """Only the root failures linked anywhere before this: a passing
        or skipped id was plain text, and a cascade-blocked failure card
        linked to its parent and nowhere else."""
        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        categories, failures = _presentation_rows(report, registry)

        rows = [row for table in categories for row in table.rows]
        assert rows
        assert all(row.docs_url for row in rows)
        assert all(row.docs_url.endswith(f"{row.check_id}.html") for row in rows)
        assert all(failure.docs_url for failure in failures)

    def test_the_source_link_pins_the_same_sha_the_report_does(
        self, tmp_path: Path, registry
    ):
        """The footer's sha is only checkable if it points at the tree
        at that sha rather than at whatever main says today."""
        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        sha = report.checklist.checks_commit_sha
        assert sha
        assert sha in CHECKS_SOURCE_TREE.format(sha=sha)


@pytest.mark.unit
class TestTemplateFieldsResolve:
    """A renamed field must fail the render, not blank a line."""

    def test_rendering_is_strict(self, tmp_path: Path, registry):
        """`report.checklist.version` did not exist — the model declares
        `checklist_version` — so every PDF said "Checklist  @ <sha>"
        with the version silently missing."""
        import jinja2

        from miri_py.linter.checks import pdf_report as module

        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        source = module.resources.files(module.TEMPLATE_PACKAGE)
        text = (source / module.TEMPLATE_DIR / module.TEMPLATE_NAME).read_text()
        categories, failures = _presentation_rows(report, registry)

        jinja2.Environment(
            autoescape=True, undefined=jinja2.StrictUndefined
        ).from_string(text).render(
            report=report,
            categories=categories,
            failures=failures,
            sections=module._section_bars(report),
            first_move=module._first_move(
                report, registry, module._failed_ids(report)
            ),
            skip_summary=module._skip_summary(report),
            verdict_line=module._verdict_line(report),
            core_line=module._core_line(report),
            bronze_threshold=50,
            silver_threshold=75,
            gold_threshold=90,
            checks_source_url="https://example.invalid",
            generated_display="x",
            logo_base64="",
        )
