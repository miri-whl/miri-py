"""Unit tests for the miri score CLI command."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri
from tests.unit.linter.checks.test_deprecation_coherence import COHERENT_OVERRIDES
from tests.unit.linter.checks.test_examples_discovery import RICH_OVERRIDES
from tests.unit.linter.checks.test_implementations import build_wheel

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORT_SCHEMA = json.loads(
    (
        REPO_ROOT / "standards-contribution" / "schemas" / "lint-report-v1.json"
    ).read_text()
)


def silver_wheel(tmp_path: Path) -> Path:
    """The maximal offline fixture: Silver, conforming."""
    return build_wheel(tmp_path, {**RICH_OVERRIDES, **COHERENT_OVERRIDES})


@pytest.mark.unit
@pytest.mark.cli
class TestScoreCommand:
    """miri score runs the standard checks and reports both scores."""

    def test_conforming_wheel_exits_zero(self, tmp_path: Path):
        """A conforming wheel renders the summary and exits 0."""
        result = CliRunner().invoke(miri, ["score", str(silver_wheel(tmp_path))])
        assert result.exit_code == 0, result.output
        assert "SILVER" in result.output
        assert "CONFORMING" in result.output

    def test_non_conforming_wheel_exits_one(self, tmp_path: Path):
        """The bare fixture forfeits too much weight to conform."""
        result = CliRunner().invoke(miri, ["score", str(build_wheel(tmp_path))])
        assert result.exit_code == 1
        assert "NON-CONFORMING" in result.output

    def test_json_output_validates_against_draft(self, tmp_path: Path):
        """--format json emits a valid lint-report-v1 document."""
        import jsonschema

        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--format", "json"]
        )
        assert result.exit_code == 0, result.output
        report = json.loads(result.output)
        jsonschema.validate(report, REPORT_SCHEMA)
        assert report["scores"]["conformance"]["band"] == "silver"

    def test_output_file_written(self, tmp_path: Path):
        """-o writes the JSON report to the given path."""
        target = tmp_path / "report.json"
        result = CliRunner().invoke(
            miri,
            [
                "score",
                str(silver_wheel(tmp_path)),
                "--format",
                "json",
                "-o",
                str(target),
            ],
        )
        assert result.exit_code == 0, result.output
        assert json.loads(target.read_text())["report_version"] == "1.0"

    def test_unknown_profile_rejected(self, tmp_path: Path):
        """An unknown profile is a usage error from click's choice type."""
        result = CliRunner().invoke(
            miri,
            ["score", str(silver_wheel(tmp_path)), "--profile", "balanced@99"],
        )
        assert result.exit_code == 2


@pytest.mark.unit
@pytest.mark.cli
class TestPreviousReleaseFlag:
    """--previous-release must actually reach the runner (regression)."""

    def test_silent_removal_detected_via_cli(self, tmp_path: Path):
        """A removal without prior deprecation fails 030 through the CLI."""
        from tests.unit.linter.checks.test_history import wheel_with_api

        previous = wheel_with_api(tmp_path, "prev", ["api", "doomed"])
        current = wheel_with_api(tmp_path, "curr", ["api"])
        result = CliRunner().invoke(
            miri,
            [
                "score",
                str(current),
                "--previous-release",
                str(previous),
                "--format",
                "json",
            ],
        )
        report = json.loads(result.output)
        outcome = next(
            entry for entry in report["outcomes"] if entry["check_id"] == "MIRI-PY-030"
        )
        assert outcome["status"] == "failed"
        assert "doomed" in outcome["violations"][0]["message"]
