"""Every check id in the PDF links to its definition on the standard."""

from pathlib import Path

import pytest

from framework_suite.support import build_wheel, run_checks
from miri_framework.constants import CHECKS_SOURCE_TREE
from miri_framework.engine import CheckRegistry
from miri_framework.reporting.pdf_report import _presentation_rows
from miri_framework.reporting.report import build_lint_report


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
class TestGlossary:
    """Every mark in the tables is explained where it is used."""

    def test_the_glossary_explains_each_mark(self, tmp_path: Path, registry):
        """The one-line legend named the dot and not the arrow, and said
        check ids link to their fix card — which stopped being true when
        the id became a link to the standard and the arrow took over the
        jump."""
        import jinja2

        from miri_framework.reporting import pdf_report as module

        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        source = module.resources.files(module.TEMPLATE_PACKAGE)
        text = (source / module.TEMPLATE_DIR / module.TEMPLATE_NAME).read_text()
        categories, failures = _presentation_rows(report, registry)
        html = (
            jinja2.Environment(autoescape=True, undefined=jinja2.StrictUndefined)
            .from_string(text)
            .render(
                report=report,
                categories=categories,
                failures=failures,
                sections=module._section_bars(report),
                first_move=module._first_move(
                    report, registry, module._failed_ids(report)
                ),
                skip_summary=module._skip_summary(report, registry),
                verdict_line=module._verdict_line(report),
                core_line=module._core_line(report, registry),
                bronze_threshold=50,
                silver_threshold=75,
                gold_threshold=90,
                checks_source_url="https://example.invalid",
                generated_display="x",
                logo_base64="",
            )
        )

        assert "How to read the check tables" in html
        for mark in ("\u2193", "\u25cf", "LVL", "WT", "RESULT"):
            assert mark in html, mark
        for phrase in (
            "not applicable",
            "not assessed",
            "MUST",
            "SHOULD",
            "Miri Core",
        ):
            assert phrase in html, phrase
        # The stale claim must not come back.
        assert "Failed check ids link to their fix card" not in html

        # The footer labels which version is which. Three version-shaped
        # numbers appear in a report — the checklist's, the linter's and
        # the report format's — and an unlabelled footer invited reading
        # the linter's as the standard's.
        for label in (
            "Standard",
            "Checklist",
            "Scored by",
            "Report format",
            "Health scoring",
        ):
            assert f"<dt>{label}</dt>" in html, label
        assert "not the version of the standard" in html
        assert f"lint-report-v{report.schema_version}" in html
        # The standard's own release, which was published nowhere.
        assert report.checklist.standard_version
        assert f"MIRI {report.checklist.standard_version}" in html
        assert report.checklist.standard_version != (
            report.checklist.checklist_version
        ), "the two versions must not be conflated"


@pytest.mark.unit
class TestTemplateFieldsResolve:
    """A renamed field must fail the render, not blank a line."""

    def test_rendering_is_strict(self, tmp_path: Path, registry):
        """`report.checklist.version` did not exist — the model declares
        `checklist_version` — so every PDF said "Checklist  @ <sha>"
        with the version silently missing."""
        import jinja2

        from miri_framework.reporting import pdf_report as module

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
            first_move=module._first_move(report, registry, module._failed_ids(report)),
            skip_summary=module._skip_summary(report, registry),
            verdict_line=module._verdict_line(report),
            core_line=module._core_line(report, registry),
            bronze_threshold=50,
            silver_threshold=75,
            gold_threshold=90,
            checks_source_url="https://example.invalid",
            generated_display="x",
            logo_base64="",
        )
