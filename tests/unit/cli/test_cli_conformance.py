"""Conformance pins for miri-py's own CLI against the MIRI-CLI family.

miri-py does not implement a MIRI-CLI scorer — that tool does not exist
yet. These tests are how the conformance claim stays honest in the
meantime: each pins one check id against the real CLI, so when the
scorer arrives it should find the behavior already in place, and any
regression fails here first.

Checks are cited by id; `scripts/conformance_map.py` reports which of the
43 are pinned and which are still unclaimed.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from miri_py.cli.main import miri

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture()
def runner():
    return CliRunner(mix_stderr=False)


def _run(*argv: str, stdin: str = "") -> subprocess.CompletedProcess:
    """Invoke the installed CLI as a real subprocess.

    Args:
        *argv: Arguments after the program name.
        stdin: Text to feed on stdin (empty means closed).

    Returns:
        The completed process.
    """
    return subprocess.run(
        [sys.executable, "-m", "miri_py.cli.main", *argv],
        capture_output=True,
        text=True,
        input=stdin,
        cwd=REPO_ROOT,
        timeout=120,
    )


class TestBaselineConventions:
    """MIRI-CLI-001..007: the grammar every shell and agent assumes."""

    @pytest.mark.conformance("MIRI-CLI-002")
    def test_help_goes_to_stdout_and_exits_zero(self, runner):
        """--help is stdout + exit 0, never a pager, never stderr."""
        result = runner.invoke(miri, ["--help"])
        assert result.exit_code == 0
        assert result.stdout.strip()
        assert not result.stderr

    @pytest.mark.conformance("MIRI-CLI-003")
    def test_version_is_one_parseable_line(self, runner):
        """--version prints `<name> <version>` to stdout and exits 0."""
        result = runner.invoke(miri, ["--version"])
        assert result.exit_code == 0
        line = result.stdout.strip()
        assert len(line.splitlines()) == 1
        name, _, version = line.partition(" ")
        assert name == "miri" and version

    @pytest.mark.conformance("MIRI-CLI-004")
    def test_every_subcommand_has_help(self, runner):
        """`miri <sub> --help` works for every registered subcommand."""
        for name in miri.commands:
            result = runner.invoke(miri, [name, "--help"])
            assert result.exit_code == 0, name
            assert result.stdout.strip(), name

    @pytest.mark.conformance("MIRI-CLI-001")
    def test_double_dash_terminates_options(self, runner):
        """An operand after `--` is an operand, even if it looks like a flag."""
        result = runner.invoke(miri, ["score", "--", "--not-a-flag.whl"])
        # It must be TREATED as a path (and rejected as such), never parsed
        # as an unknown option.
        assert "no such option" not in result.stderr.lower()

    @pytest.mark.conformance("MIRI-CLI-006")
    def test_no_command_blocks_on_a_prompt_without_a_tty(self):
        """With stdin closed, no command may wait for input.

        A blocked command in CI hangs the pipeline rather than failing it,
        which is why this is a MUST.
        """
        for argv in (["doctor"], ["version"], ["changelog"], ["--describe"]):
            completed = _run(*argv)
            assert completed.returncode is not None


class TestMachineOutputDiscipline:
    """MIRI-CLI-009/010/011: one flag, one stamp, a clean stream."""

    @pytest.mark.conformance("MIRI-CLI-009")
    def test_one_output_flag_spelling_everywhere(self, runner):
        """--json is the single spelling; no per-command variants."""
        described = json.loads(runner.invoke(miri, ["--describe"]).stdout)
        for command in described["commands"]:
            names = {flag["name"] for flag in command["flags"]}
            assert not (names & {"--out-json", "--format-json", "--as-json"})

    @pytest.mark.conformance("MIRI-CLI-010")
    def test_every_json_payload_carries_schema_version(self, runner):
        """The stamp is on the envelope, success or failure."""
        for argv in (["version"], ["changelog"], ["--describe"]):
            result = runner.invoke(miri, ["--json", *argv])
            payload = json.loads(result.stdout)
            assert payload["schema_version"]

    @pytest.mark.conformance("MIRI-CLI-011")
    def test_json_stdout_carries_no_ansi_or_prose(self):
        """stdout in machine mode parses whole — nothing else rides along."""
        completed = _run("--json", "version")
        assert "\x1b[" not in completed.stdout
        json.loads(completed.stdout)  # the WHOLE stream must parse


class TestDeprecationChannel:
    """MIRI-CLI-034: a grace-period warning is never stdout's business."""

    @pytest.mark.conformance("MIRI-CLI-034")
    def test_deprecation_warning_stays_off_stdout(self, tmp_path):
        """Invoking the deprecated surface warns on stderr only.

        On stdout the warning would corrupt a machine consumer's parse of
        the very output it came to read. Note the distinction the check
        draws: help TEXT may describe a surface as deprecated (031/038
        want it discoverable) — it is the runtime WARNING that must not
        touch stdout.
        """
        target = tmp_path / "pkg"
        target.mkdir()
        completed = _run("--json", "lint", str(target))
        assert "use `miri score`" not in completed.stdout
        assert "use `miri score`" in completed.stderr

    @pytest.mark.conformance("MIRI-CLI-034")
    def test_help_text_may_still_describe_the_deprecation(self, runner):
        """Documentation is not a warning; the surface stays discoverable."""
        result = runner.invoke(miri, ["lint", "--help"])
        assert "DEPRECATED" in result.stdout
