"""Unit tests for the miri score CLI command."""

import json
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner, Result

from miri_py.app.cli import miri
from miri_py.features.score.cli.score import HTML_REPORT_SUFFIX, PDF_REPORT_SUFFIX
from miri_py.features.score.engine import CheckRegistry, pdf_report
from miri_py.features.score.engine.lint_report import LintReport
from tests.unit.linter.checks.test_deprecation_coherence import COHERENT_OVERRIDES
from tests.unit.linter.checks.test_examples_discovery import RICH_OVERRIDES
from tests.unit.linter.checks.test_implementations import build_wheel

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORT_SCHEMA = json.loads(
    (REPO_ROOT / "src" / "miri_py" / "schemas" / "lint-report-v1.json").read_text()
)


def silver_wheel(tmp_path: Path) -> Path:
    """The maximal offline fixture.

    Silver and conforming until 0.5.0. Offline it now reports
    `undetermined`: MIRI-PY-015, 036 and 040 are MUST-level, require
    execution, and are not conditional, so a static run forfeits three
    MUSTs and cannot claim conformance. The standard calls this the
    correct answer rather than a defect — a wheel's runtime behaviour
    cannot be verified without running it.
    """
    return build_wheel(tmp_path, {**RICH_OVERRIDES, **COHERENT_OVERRIDES})


@pytest.mark.unit
@pytest.mark.cli
class TestScoreCommand:
    """miri score runs the standard checks and reports both scores."""

    def test_a_wheel_with_no_failures_exits_zero(self, tmp_path: Path):
        """Nothing failed, so nothing is reported as failing.

        Exit 1 is reserved for a MUST that FAILED. A static run cannot
        assess three execution-gated MUSTs, which withholds the verdict
        without asserting one — the same tri-state `check-update` uses
        when it cannot reach the index.
        """
        result = CliRunner().invoke(miri, ["score", str(silver_wheel(tmp_path))])
        assert result.exit_code == 0, result.output
        assert "UNDETERMINED" in result.output
        # The denominator travels with the percentage: 100% of 55 and
        # 100% of 73 are the same score over different evidence.
        assert "100% of" in result.output

    def test_non_conforming_wheel_exits_one(self, tmp_path: Path):
        """The bare fixture forfeits too much weight to conform."""
        result = CliRunner().invoke(miri, ["score", str(build_wheel(tmp_path))])
        assert result.exit_code == 1
        assert "NON-CONFORMING" in result.output

    def test_json_output_validates_against_draft(self, tmp_path: Path):
        """--format json emits a valid lint-report-v1 document."""
        import jsonschema

        result = CliRunner().invoke(
            miri, ["score", str(silver_wheel(tmp_path)), "--json"]
        )
        assert result.exit_code == 0, result.output
        report = json.loads(result.output)
        jsonschema.validate(report, REPORT_SCHEMA)
        scores = report["scores"]
        assert scores["conformance_detail"]["band"] == "undetermined"
        # The three fields 0.5.0 made required, carried together: the
        # number alone is not interpretable, because 80 out of 100 and
        # 80 out of 58 are different claims.
        assert scores["effective_denominator"] > 0
        assert scores["conformance"] <= 100
        assert scores["excluded"] >= 0
        assert scores["forfeited"] >= scores["undetermined"] > 0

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
        written = json.loads(target.read_text())
        assert written["schema_version"] == "1"
        # The schema requires only schema_version; the redundant
        # report_version duplicate is gone (round-3 C4).
        assert "report_version" not in written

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
        # Channels kept apart. `wheel_with_api` builds every wheel as
        # example_pkg-1.2.0, so this pair IS the same version and now
        # draws the #51 warning. That warning belongs on stderr, and
        # MIRI-CLI-008/009 require stdout to stay pure JSON regardless —
        # which a mixed runner cannot tell us, and which is the stronger
        # thing to assert here.
        result = CliRunner(mix_stderr=False).invoke(
            miri,
            [
                "score",
                str(current),
                "--previous-release",
                str(previous),
                "--json",
            ],
        )
        report = json.loads(result.stdout)
        outcome = next(
            entry for entry in report["outcomes"] if entry["check_id"] == "MIRI-PY-030"
        )
        assert outcome["status"] == "fail"
        assert "doomed" in outcome["violation_detail"][0]["message"]


@pytest.mark.unit
@pytest.mark.cli
class TestArgumentEnvelope:
    """MIRI-CLI-013: argument failures route through the JSON envelope."""

    def test_missing_wheel_json_emits_envelope(self):
        """A nonexistent path yields the error envelope, not Click prose."""
        result = CliRunner().invoke(miri, ["score", "/nope.whl", "--json"])
        assert result.exit_code == 2
        payload = json.loads(result.stdout)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "VALIDATION"
        assert payload["error"]["legacy_code"] == "INVALID_PACKAGE_PATH"

    def test_missing_wheel_rich_stays_human(self):
        """Without --json the failure is a plain human message, exit 2."""
        result = CliRunner().invoke(miri, ["score", "/nope.whl"])
        assert result.exit_code == 2
        assert "not a wheel file" in result.output

    def test_missing_previous_release_is_validated_too(self, tmp_path: Path):
        """--previous-release paths go through the same envelope."""
        result = CliRunner().invoke(
            miri,
            [
                "score",
                str(silver_wheel(tmp_path)),
                "--previous-release",
                "/gone.whl",
                "--json",
            ],
        )
        assert result.exit_code == 2
        assert json.loads(result.stdout)["error"]["code"] == "VALIDATION"


@pytest.mark.unit
@pytest.mark.cli
class TestExecuteConfirmationGate:
    """The --execute consent gate: every path requires explicit opt-in."""

    def _invoke(self, tmp_path, args, monkeypatch, **kwargs):
        """Run score with run_checks stubbed to mark gate passage."""
        from unittest.mock import MagicMock

        from miri_py.features.score.service import score as score_service

        gate_passed = MagicMock(side_effect=SystemExit(0))
        monkeypatch.setattr(score_service, "run_checks", gate_passed)
        wheel = silver_wheel(tmp_path)
        result = CliRunner().invoke(miri, ["score", str(wheel), *args], **kwargs)
        return result, gate_passed

    def test_non_tty_without_consent_aborts(self, tmp_path, monkeypatch):
        """Non-interactive --execute without --yes/env REFUSES (exit 2)."""
        monkeypatch.delenv("MIRI_EXECUTE", raising=False)
        result, gate = self._invoke(tmp_path, ["--execute"], monkeypatch)
        assert result.exit_code == 2
        assert not gate.called
        assert "refusing --execute" in result.output

    def test_non_tty_json_refusal_is_enveloped(self, tmp_path, monkeypatch):
        """The machine channel gets the refusal as an error envelope."""
        monkeypatch.delenv("MIRI_EXECUTE", raising=False)
        result, gate = self._invoke(tmp_path, ["--execute", "--json"], monkeypatch)
        assert result.exit_code == 2
        assert not gate.called
        payload = json.loads(result.stdout)
        assert payload["error"]["code"] == "CONFIRMATION_REQUIRED"
        assert payload["error"]["legacy_code"] == "EXECUTE_NOT_CONFIRMED"

    def test_yes_flag_is_consent(self, tmp_path, monkeypatch):
        """--yes passes the gate (run_checks is reached)."""
        monkeypatch.delenv("MIRI_EXECUTE", raising=False)
        result, gate = self._invoke(tmp_path, ["--execute", "--yes"], monkeypatch)
        assert result.exit_code == 0
        assert gate.called

    def test_env_var_is_consent(self, tmp_path, monkeypatch):
        """MIRI_EXECUTE=1 passes the gate for CI environments."""
        monkeypatch.setenv("MIRI_EXECUTE", "1")
        result, gate = self._invoke(tmp_path, ["--execute"], monkeypatch)
        assert result.exit_code == 0
        assert gate.called

    def test_tty_decline_aborts(self, tmp_path, monkeypatch):
        """On a terminal, answering no aborts before any execution."""
        from types import SimpleNamespace

        from miri_py.features.score.cli import score as score_cmd

        monkeypatch.delenv("MIRI_EXECUTE", raising=False)
        monkeypatch.setattr(
            score_cmd,
            "sys",
            SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: True)),
        )
        result, gate = self._invoke(tmp_path, ["--execute"], monkeypatch, input="n\n")
        assert result.exit_code == 2
        assert not gate.called

    def test_tty_accept_proceeds(self, tmp_path, monkeypatch):
        """On a terminal, answering yes passes the gate."""
        from types import SimpleNamespace

        from miri_py.features.score.cli import score as score_cmd

        monkeypatch.delenv("MIRI_EXECUTE", raising=False)
        monkeypatch.setattr(
            score_cmd,
            "sys",
            SimpleNamespace(stdin=SimpleNamespace(isatty=lambda: True)),
        )
        result, gate = self._invoke(tmp_path, ["--execute"], monkeypatch, input="y\n")
        assert result.exit_code == 0
        assert gate.called


# The silver fixture's distribution name and version, which name a report
# file when the caller gives no path.
FIXTURE_REPORT_STEM: Final[str] = "example-pkg-1.2.0"


@pytest.mark.unit
@pytest.mark.cli
class TestReportFileNames:
    """Without -o, a PDF or HTML report is named for the wheel scored."""

    def _score_in(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, report_format: str
    ) -> tuple[Result, Path]:
        """Score the silver fixture from an empty working directory.

        Args:
            tmp_path: Where the wheel is built.
            monkeypatch: Moves the working directory.
            report_format: The `--format` value.

        Returns:
            The run, and the directory the report is written to.
        """
        wheel = silver_wheel(tmp_path)
        out = tmp_path / "out"
        out.mkdir()
        monkeypatch.chdir(out)
        result = CliRunner().invoke(
            miri, ["score", str(wheel), "--format", report_format]
        )
        return result, out

    def test_html_is_named_for_the_wheel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The HTML file takes the wheel's name and version.

        Args:
            tmp_path: Where the wheel is built.
            monkeypatch: Moves the working directory.
        """
        result, out = self._score_in(tmp_path, monkeypatch, "html")

        assert result.exit_code == 0, result.output
        assert [path.name for path in out.iterdir()] == [
            f"{FIXTURE_REPORT_STEM}{HTML_REPORT_SUFFIX}"
        ]

    def test_pdf_is_named_for_the_wheel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The PDF file takes the wheel's name and version.

        Args:
            tmp_path: Where the wheel is built.
            monkeypatch: Moves the working directory and stands in for Chrome.
        """

        def write_pdf(
            report: LintReport, registry: CheckRegistry, target: Path
        ) -> None:
            """Write a placeholder where the PDF would go.

            Args:
                report: Unused.
                registry: Unused.
                target: The file to write.
            """
            target.write_bytes(b"%PDF")

        monkeypatch.setattr(pdf_report, "render_pdf", write_pdf)

        result, out = self._score_in(tmp_path, monkeypatch, "pdf")

        assert result.exit_code == 0, result.output
        assert [path.name for path in out.iterdir()] == [
            f"{FIXTURE_REPORT_STEM}{PDF_REPORT_SUFFIX}"
        ]

    def test_a_pdf_that_cannot_render_exits_two(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No browser means exit 2, the reason printed and no file written.

        Args:
            tmp_path: Where the wheel is built.
            monkeypatch: Moves the working directory and removes Chrome.
        """

        def no_browser(
            report: LintReport, registry: CheckRegistry, target: Path
        ) -> None:
            """Fail as a machine with no browser does.

            Args:
                report: Unused.
                registry: Unused.
                target: Unused.

            Raises:
                PdfRenderError: Always.
            """
            raise pdf_report.PdfRenderError("no browser here")

        monkeypatch.setattr(pdf_report, "render_pdf", no_browser)

        result, out = self._score_in(tmp_path, monkeypatch, "pdf")

        assert result.exit_code == 2
        assert "no browser here" in result.output
        assert not list(out.iterdir())
