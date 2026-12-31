"""The release comparison: a name nobody accepted dropping fails the audit."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from scripts.removed_names_audit import (
    AcceptedRemovals,
    ComparisonError,
    Outcome,
    ScoreReport,
    Violation,
    audit,
    main,
)

from miri_framework.engine.skips import SkipReason

CHECK = "DEMO-REMOVALS"
PREVIOUS = "1.0.0"
WHEEL = f"demo-{PREVIOUS}-py3-none-any.whl"


def _report(*names: str) -> ScoreReport:
    """A report whose check found these names gone.

    Args:
        names: The removed names.

    Returns:
        The report.
    """
    findings = tuple(
        Violation(
            message=f"public interface '{name}' removed without prior deprecation"
        )
        for name in names
    )
    outcome = Outcome(
        id=CHECK, status="fail" if names else "pass", violation_detail=findings
    )
    return ScoreReport(outcomes=(outcome,), must_failures=(CHECK, "DEMO-OTHER"))


def _run(
    monkeypatch: pytest.MonkeyPatch, folder: Path, report: ScoreReport, *flags: str
) -> int:
    """Run the audit's command on a report written to disk.

    Args:
        monkeypatch: Sets the command line.
        folder: Where the report and the list are.
        report: The report.
        flags: Extra options.

    Returns:
        The exit code.
    """
    path = folder / "report.json"
    path.write_text(report.model_dump_json())
    arguments = ["audit", str(path), "--previous", WHEEL, "--check", CHECK]
    listed = ["--accepted", str(folder / "accepted.json")]
    monkeypatch.setattr(sys, "argv", [*arguments, *listed, *flags])
    return main()


class TestAudit:
    """Which removals the list answers for."""

    def test_an_accepted_removal_passes(self) -> None:
        """A name on the list may go."""
        accepted = AcceptedRemovals(previous_release=PREVIOUS, names=("Old.gone",))
        assert audit(_report("Old.gone"), CHECK, PREVIOUS, accepted) == []

    def test_only_the_unlisted_name_is_reported(self) -> None:
        """The list doesn't hide a removal it doesn't name."""
        accepted = AcceptedRemovals(previous_release=PREVIOUS, names=("Old.gone",))
        found = audit(_report("Old.gone", "Kept.name"), CHECK, PREVIOUS, accepted)
        assert found == ["Kept.name"]

    def test_the_list_lapses_with_the_next_release(self) -> None:
        """A name accepted since one release isn't accepted since another."""
        accepted = AcceptedRemovals(previous_release="0.9.0", names=("Old.gone",))
        assert audit(_report("Old.gone"), CHECK, PREVIOUS, accepted) == ["Old.gone"]

    @pytest.mark.parametrize(
        "outcome",
        [
            Outcome(
                id=CHECK,
                status="skipped",
                skip_reason=SkipReason.PREVIOUS_RELEASE_UNAVAILABLE,
            ),
            Outcome(
                id=CHECK,
                status="skipped",
                skip_reason=SkipReason.COMPARISON_NOT_POSSIBLE,
            ),
            Outcome(
                id=CHECK,
                status="fail",
                violation_detail=(Violation(message="worded another way"),),
            ),
            Outcome(id="DEMO-OTHER", status="pass"),
        ],
        ids=["unavailable", "not-comparable", "reworded", "absent"],
    )
    def test_no_comparison_is_an_error(self, outcome: Outcome) -> None:
        """A run that compared nothing never reads as nothing removed.

        Args:
            outcome: The report's only outcome.
        """
        with pytest.raises(ComparisonError):
            audit(ScoreReport(outcomes=(outcome,)), CHECK, PREVIOUS, AcceptedRemovals())


class TestCommand:
    """What the make target sees."""

    def test_accept_writes_a_list_that_then_passes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The list `--accept` writes covers the report it was made from.

        Args:
            tmp_path: Holds the report and the list.
            monkeypatch: Sets the command line.
        """
        report = _report("Old.gone", "Old")
        assert _run(monkeypatch, tmp_path, report, "--accept") == 0
        assert _run(monkeypatch, tmp_path, report) == 0

    def test_a_new_removal_fails_and_is_named(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The run fails, and says which name went.

        Args:
            tmp_path: Holds the report and the list.
            monkeypatch: Sets the command line.
            capsys: Reads what was printed.
        """
        assert _run(monkeypatch, tmp_path, _report("Old"), "--accept") == 0
        assert _run(monkeypatch, tmp_path, _report("Old", "Kept.name")) == 1
        assert "Kept.name" in capsys.readouterr().err

    def test_a_release_that_removes_nothing_passes(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The check skips a release that removed nothing, which is no error.

        Args:
            tmp_path: Holds the report and the list.
            monkeypatch: Sets the command line.
            capsys: Reads what was printed.
        """
        nothing_gone = Outcome(
            id=CHECK,
            status="skipped",
            skip_reason=SkipReason.CONDITION_NOT_APPLICABLE,
        )
        listed = AcceptedRemovals(previous_release=PREVIOUS, names=("Old.gone",))
        (tmp_path / "accepted.json").write_text(listed.model_dump_json())
        assert _run(monkeypatch, tmp_path, ScoreReport(outcomes=(nothing_gone,))) == 0
        assert "0 public names removed" in capsys.readouterr().out

    def test_an_empty_report_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A score that crashed leaves no comparison, so the audit fails.

        Args:
            tmp_path: Holds the empty report and the list.
            monkeypatch: Sets the command line.
        """
        listed = tmp_path / "accepted.json"
        listed.write_text(AcceptedRemovals().model_dump_json())
        empty = tmp_path / "report.json"
        empty.write_text("")
        arguments = [str(empty), "--previous", WHEEL, "--check", CHECK]
        monkeypatch.setattr(
            sys, "argv", ["audit", *arguments, "--accepted", str(listed)]
        )
        assert main() == 1
