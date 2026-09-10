"""The report says which MIRI Standard release it scores against."""

import pytest

from miri_py.linter.checks import CheckRegistry


@pytest.mark.unit
class TestStandardVersion:
    """Two different versions, both published, neither mistakable."""

    def test_provenance_records_the_standard_release(self):
        """`sync_checks` reads it from the standard's own site config.

        Only `checklist_version` was recorded, so the release the
        definitions belong to — the number a reader means by "which MIRI
        version" — was nowhere in the tool.
        """
        provenance = CheckRegistry.load().provenance
        assert provenance.standard_version
        assert provenance.standard_version != provenance.checklist_version

    def test_the_report_publishes_both(self, tmp_path):
        """`checklist.standard_version` rides alongside the checklist's."""
        from miri_py.linter.checks.report import build_lint_report
        from miri_py.linter.checks.runner import run_checks
        from tests.unit.linter.checks.test_implementations import build_wheel

        registry = CheckRegistry.load()
        report = build_lint_report(
            run_checks(build_wheel(tmp_path), registry), registry, "pkg", "1.0"
        )
        assert report.checklist.standard_version == (
            registry.provenance.standard_version
        )
        document = report.as_document()
        assert document["checklist"]["standard_version"]
