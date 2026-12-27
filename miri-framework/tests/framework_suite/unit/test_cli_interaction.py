"""MIRI-CLI-006, against subjects that answer as scripted or wait.

The rule runs each command the run policy allows with stdin closed, and a
run still going at the deadline fails it. These tests shorten the deadline
and give the subject a command that sleeps past it. The subject logs each
argument list it is started with, so a test can show a command never ran.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from miri_framework.cli_checks import check_non_interactive, interaction
from miri_framework.cli_checks.interaction import plan
from miri_framework.engine.findings import OutcomeStatus, SkipReason
from miri_framework.json_types import JsonObject
from miri_framework.operators.cli_subject import CliSubject
from miri_framework.operators.described import Described

from .test_cli_identity import named

NON_INTERACTIVE = named("Non-interactive default")
#: Logs each argument list, answers it as told, and sleeps first on the
#: ones listed.
WAITING_SCRIPT = """
import json, sys, time
answers, waits = json.loads(sys.argv[1]), json.loads(sys.argv[2])
key = " ".join(sys.argv[4:])
with open(sys.argv[3], "a") as log:
    log.write(key + "\\n")
if key in waits:
    time.sleep(10)
out, err, code = answers.get(key, ["", "no such command", 2])
sys.stdout.write(out)
sys.stderr.write(err)
sys.exit(code)
"""
SAFE = {
    "mutating": False,
    "destructive": False,
    "open_world": False,
    "uses_model": False,
}
DONE = (json.dumps({"schema_version": "1", "ok": True}), "", 0)
#: `list` is safe to run bare; `sync` declares a --dry-run; `push` neither.
COMMANDS: list[JsonObject] = [
    {"name": "list", **SAFE},
    {"name": "sync", "mutating": True, "flags": [{"name": "--dry-run"}]},
    {"name": "push", "mutating": True},
]


def subject(
    commands: list[JsonObject],
    waits: list[str] | None = None,
    log: Path | None = None,
    schema: str = "2",
) -> CliSubject:
    """A subject whose commands finish at once, but the ones that wait.

    Args:
        commands: Its command entries.
        waits: Space-joined argv that sleep past a short deadline.
        log: Where it logs each argument list; nowhere kept when None.
        schema: Its `--describe` schema_version.

    Returns:
        The subject.
    """
    answers = {
        "--describe": (
            json.dumps({"schema_version": schema, "commands": commands}),
            "",
            0,
        ),
        "list": DONE,
        "sync --dry-run": DONE,
        "review --dry-run": DONE,
    }
    return CliSubject(
        (
            sys.executable,
            "-c",
            WAITING_SCRIPT,
            json.dumps(answers),
            json.dumps(waits or []),
            str(log) if log is not None else os.devnull,
        )
    )


@pytest.fixture
def short_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give a run one second, so a sleeping command fails fast.

    Args:
        monkeypatch: pytest's patcher.
    """
    monkeypatch.setattr(interaction, "PROMPT_TIMEOUT_SECONDS", 1.0)


@pytest.mark.unit
class TestNonInteractiveDefault:
    """006: no command waits for input when stdin is closed."""

    def test_the_run_policy(self) -> None:
        """Bare when safe, --dry-run when declared, and otherwise not at all."""
        document = Described.model_validate({"commands": COMMANDS})

        planned = plan(document)

        assert planned.runs == (("list",), ("sync", "--dry-run"))
        assert planned.unrun == ("push",)

    def test_commands_that_finish_pass(self, short_deadline: None) -> None:
        """Both runs end at once; the evidence names what didn't run."""
        outcome = check_non_interactive(subject(COMMANDS), NON_INTERACTIVE)

        assert outcome.status is OutcomeStatus.PASSED
        assert "ran 2 commands" in outcome.evidence
        assert "push" in outcome.evidence

    def test_a_command_that_waits_fires(self, short_deadline: None) -> None:
        """sync --dry-run sleeps past the deadline, as a prompt would."""
        outcome = check_non_interactive(
            subject(COMMANDS, waits=["sync --dry-run"]), NON_INTERACTIVE
        )

        assert [v.message for v in outcome.violations] == [
            "sync --dry-run: with stdin closed, it had not finished after 1 s, so "
            "it is waiting for input or hung"
        ]

    def test_nothing_may_run(self) -> None:
        """No command is safe or offers --dry-run: the rule can't judge."""
        outcome = check_non_interactive(
            subject([{"name": "push", "mutating": True}]), NON_INTERACTIVE
        )

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE

    def test_no_describe(self) -> None:
        """A subject with no --describe never let the rule run."""
        broken = CliSubject((sys.executable, "-c", "import sys; sys.exit(2)"))

        outcome = check_non_interactive(broken, NON_INTERACTIVE)

        assert not outcome.ran_on_subject()

    def test_a_command_that_uses_a_model_never_starts(self, tmp_path: Path) -> None:
        """review declares uses_model and a --dry-run; the rule leaves it alone."""
        log = tmp_path / "started.log"
        review: JsonObject = {
            "name": "review",
            **SAFE,
            "uses_model": True,
            "flags": [{"name": "--dry-run"}],
        }

        outcome = check_non_interactive(
            subject([*COMMANDS, review], log=log), NON_INTERACTIVE
        )

        started = log.read_text(encoding="utf-8").splitlines()
        assert outcome.status is OutcomeStatus.PASSED
        assert "list" in started
        assert all(not line.startswith("review") for line in started)
        assert "ran 2 commands" in outcome.evidence
        assert "declares that it calls a model: review" in outcome.evidence

    def test_only_model_commands_is_not_a_pass(self, tmp_path: Path) -> None:
        """With every command calling a model, nothing runs and nothing passes."""
        log = tmp_path / "started.log"
        review: JsonObject = {
            "name": "review",
            "uses_model": True,
            "flags": [{"name": "--dry-run"}],
        }

        outcome = check_non_interactive(subject([review], log=log), NON_INTERACTIVE)

        assert outcome.skip_reason is SkipReason.COMPARISON_NOT_POSSIBLE
        assert log.read_text(encoding="utf-8").splitlines() == ["--describe"]

    def test_undeclared_model_use_is_said(self) -> None:
        """A describe-v1 entry runs its --dry-run, and the evidence says so."""
        sync: JsonObject = {"name": "sync", "flags": [{"name": "--dry-run"}]}

        outcome = check_non_interactive(subject([sync], schema="1"), NON_INTERACTIVE)

        assert outcome.status is OutcomeStatus.PASSED
        assert "model use undeclared for sync" in outcome.evidence
