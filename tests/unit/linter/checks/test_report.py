"""Unit tests: built reports validate against the drafted lint-report-v1 schema."""

import json
from pathlib import Path

import jsonschema
import pytest

from miri_py.linter.checks import (
    CheckOutcome,
    CheckRegistry,
    SkipReason,
    Violation,
)
from miri_py.linter.checks.report import build_report, docs_url_for

REPO_ROOT = Path(__file__).resolve().parents[4]
REPORT_SCHEMA = json.loads(
    (REPO_ROOT / "src" / "miri_py" / "schemas" / "lint-report-v1.json").read_text()
)
SCORING_SCHEMA = json.loads(
    (REPO_ROOT / "src" / "miri_py" / "schemas" / "scoring-v1.json").read_text()
)


@pytest.fixture(scope="module")
def registry() -> CheckRegistry:
    """Load the vendored registry once per module."""
    return CheckRegistry.load()


def worked_example_outcomes(registry: CheckRegistry) -> list:
    """The Wheel A worked example with a population on the examples check."""
    outcomes = {check.id: CheckOutcome.passed(check) for check in registry.active()}
    examples = registry.get("MIRI-PY-015")
    outcomes["MIRI-PY-015"] = CheckOutcome.failed(
        examples,
        [Violation.for_check(examples, "examples/advanced.py raises ImportError")],
        population=40,
    )
    outcomes["MIRI-PY-024"] = CheckOutcome.skipped(
        registry.get("MIRI-PY-024"), SkipReason.CONDITION_NOT_APPLICABLE
    )
    return list(outcomes.values())


@pytest.mark.unit
class TestReportConformance:
    """The builder's output is a valid lint-report-v1 document."""

    def test_report_validates_against_draft_schema(self, registry: CheckRegistry):
        """A full report validates against the drafted schema."""
        report = build_report(
            worked_example_outcomes(registry),
            registry,
            artifact_name="example-package",
            artifact_version="2.1.0",
            purl="pkg:pypi/example-package@2.1.0",
        )
        jsonschema.validate(report, REPORT_SCHEMA)

    def test_scoring_declaration_validates(self, registry: CheckRegistry):
        """The health score's scoring declaration validates against scoring-v1."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        from miri_py.linter.checks.constants import (
            BRONZE_THRESHOLD,
            GOLD_THRESHOLD,
            MUST_FAILURE_SCORE_CAP,
            SILVER_THRESHOLD,
        )

        health = report["scores"]["health_detail"]
        # Assemble the scoring-policy document from the linter's own
        # constants: the implemented policy must fit the standard's shape.
        jsonschema.validate(
            {
                "schema_version": report["schema_version"],
                "conformance": {
                    "must_failure_cap": MUST_FAILURE_SCORE_CAP,
                    "grade_bands": {
                        "gold": GOLD_THRESHOLD,
                        "silver": SILVER_THRESHOLD,
                        "bronze": BRONZE_THRESHOLD,
                    },
                },
                "health": {"method": health["method"], "profile": health["profile"]},
            },
            SCORING_SCHEMA,
        )

    def test_report_covers_every_active_check(self, registry: CheckRegistry):
        """A conforming report has one outcome per active check."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        reported_ids = {entry["check_id"] for entry in report["outcomes"]}
        assert reported_ids == {check.id for check in registry.active()}

    def test_population_included_only_when_present(self, registry: CheckRegistry):
        """population/density appear only on outcomes that carry them."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        by_id = {entry["check_id"]: entry for entry in report["outcomes"]}
        assert by_id["MIRI-PY-015"]["population"] == 40
        assert by_id["MIRI-PY-015"]["violation_density"] == 0.025
        assert "population" not in by_id["MIRI-PY-001"]

    def test_provenance_binds_report_to_pinned_checks(self, registry: CheckRegistry):
        """The report declares checklist version, commit, and content hash."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        checklist = report["checklist"]
        assert checklist["checklist_version"] == registry.provenance.checklist_version
        assert checklist["checks_commit_sha"] == registry.provenance.commit_sha
        assert checklist["content_sha256"] == registry.provenance.content_sha256

    def test_skipped_outcome_carries_reason(self, registry: CheckRegistry):
        """Skipped outcomes always serialize their skip_reason."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        by_id = {entry["check_id"]: entry for entry in report["outcomes"]}
        assert by_id["MIRI-PY-024"]["skip_reason"] == "condition_not_applicable"


@pytest.mark.unit
class TestReportSections:
    """The report carries the per-category score breakdown and docs links."""

    def test_sections_reconcile_with_conformance(self, registry: CheckRegistry):
        """The section view and the score count the same things.

        `possible` summed to a fixed 100 until 0.5.0, because a
        not-applicable check added its weight to both sides. It now sums
        to the effective denominator: the section table and the headline
        describe one calculation, and a section reporting 16 of 25 where
        most of those 25 were never in play described a different one.
        """
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        sections = report["sections"]
        detail = report["scores"]["conformance_detail"]

        assert sum(s["possible"] for s in sections) == detail["effective_denominator"]
        assert sum(s["earned"] for s in sections) == detail["earned"]
        jsonschema.validate(report, REPORT_SCHEMA)

    def test_checklist_declares_docs_base_url(self, registry: CheckRegistry):
        """Per-check docs URLs derive from the declared base URL."""
        report = build_report(
            worked_example_outcomes(registry), registry, "pkg", "1.0.0"
        )
        base = report["checklist"]["docs_base_url"]
        assert docs_url_for("MIRI-PY-015") == f"{base}MIRI-PY-015.html"
