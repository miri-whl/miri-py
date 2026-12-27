"""`make qa-quick` fails when a test fails, whatever the coverage says."""

import subprocess

import pytest
from scripts.qa import quality_dashboard

COVERED = "TOTAL    100    10    90%\n"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("returncode", "output", "passed"),
    [(0, COVERED, True), (1, COVERED, False), (0, "TOTAL 100 99 1%\n", False)],
)
def test_the_test_row_needs_passing_tests_and_coverage(
    monkeypatch: pytest.MonkeyPatch, returncode: int, output: str, passed: bool
) -> None:
    """The row passes only when pytest passed and the coverage is met.

    Args:
        monkeypatch: Pytest's patcher.
        returncode: What pytest exited with.
        output: What pytest printed.
        passed: Whether the row should pass.
    """
    commands: list[str] = []

    def run(command: str) -> subprocess.CompletedProcess[str]:
        """Stand in for the run, and keep the command.

        Args:
            command: The command the dashboard runs.

        Returns:
            The canned result.
        """
        commands.append(command)
        return subprocess.CompletedProcess(command, returncode, output, "")

    monkeypatch.setattr(quality_dashboard, "run_cmd", run)

    assert quality_dashboard.check_test_coverage().passed is passed
    assert "-n auto" in commands[0]
