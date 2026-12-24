"""`house-rules hook edit` and `hook stop`, fed Claude Code's JSON on stdin."""

from __future__ import annotations

import io
import json
import shlex
import sys

import pytest

from conftest import SETTINGS, SOURCE, FixtureRepo
from house_rules.cli import main

CEILING_ONE = SETTINGS + "\n[ceilings]\nno-print = { count = 1, revision = 1 }\n"


def run_hook(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    payload: str,
) -> tuple[int, str, str]:
    """Run a hook with a payload on stdin.

    Args:
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher, for stdin.
        mode: `edit` or `stop`.
        payload: Standard input.

    Returns:
        The exit code, stdout and stderr.
    """
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
    code = main(["hook", mode])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def edit_payload(repo: FixtureRepo, relative: str) -> str:
    """The PostToolUse JSON for an edit to one file.

    Args:
        repo: The fixture repo.
        relative: The edited file, relative to the root.

    Returns:
        The JSON.
    """
    return json.dumps(
        {
            "cwd": str(repo.root),
            "tool_name": "Edit",
            "tool_input": {"file_path": str(repo.root / relative)},
        }
    )


def stop_payload(repo: FixtureRepo, active: bool = False) -> str:
    """The Stop JSON.

    Args:
        repo: The fixture repo.
        active: Whether a Stop hook already blocked this turn.

    Returns:
        The JSON.
    """
    return json.dumps({"cwd": str(repo.root), "stop_hook_active": active})


def test_edit_blocks_a_finding_the_edit_added(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An edit that adds a finding exits 2 with the rule, line and message.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "print('old')\n")
    repo.snapshot()
    repo.write(SOURCE, "print('old')\nx = 1\nprint('new')\n")

    code, _, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, SOURCE))

    assert code == 2
    assert "src/app.py: no-print has 2 findings in this file, 1 at HEAD." in err
    assert "line 3: Call the logger, not print." in err
    assert "line 1:" not in err


def test_edit_lets_old_findings_be(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An edit to a file with old findings that adds none is not blocked.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "print('old')\n")
    repo.snapshot()
    repo.write(SOURCE, "# a comment\nprint('old')\n")

    code, out, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, SOURCE))

    assert (code, out, err) == (0, "", "")


def test_edit_blocks_a_new_file_with_a_finding(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file HEAD doesn't have counts from zero.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("src/new.py", "print(1)\n")

    code, _, err = run_hook(
        capsys, monkeypatch, "edit", edit_payload(repo, "src/new.py")
    )

    assert code == 2
    assert "1 findings in this file, 0 at HEAD" in err


@pytest.mark.parametrize(
    "relative", ["tools/script.py", "src/pkg/_gen.py", "src/boundary.py"]
)
def test_edit_ignores_files_outside_the_rules(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    relative: str,
) -> None:
    """Files outside `paths`, excluded, or exempt are not judged.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        relative: The edited file.
    """
    repo.write(
        "house-rules.toml",
        'exclude = ["**/_gen.py"]\n'
        + SETTINGS
        + '\n[exempt]\nno-print = ["src/boundary.py"]\n',
    )
    repo.write(relative, "print(1)\n")

    code, _, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, relative))

    assert (code, err) == (0, "")


@pytest.mark.parametrize("mode", ["edit", "stop"])
@pytest.mark.parametrize("payload", ["not json", "[1, 2]"])
def test_hooks_let_unreadable_input_pass(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    payload: str,
) -> None:
    """Input a hook can't read lets the agent go on.

    Args:
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        mode: The hook.
        payload: Standard input.
    """
    assert run_hook(capsys, monkeypatch, mode, payload)[0] == 0


@pytest.mark.parametrize("mode", ["edit", "stop"])
def test_hooks_let_a_broken_setup_pass(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """A settings file the runner can't read lets the agent go on.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
        mode: The hook.
    """
    repo.write("house-rules.toml", "paths = [\n")
    repo.write(SOURCE, "print(1)\n")
    payload = edit_payload(repo, SOURCE) if mode == "edit" else stop_payload(repo)

    assert run_hook(capsys, monkeypatch, mode, payload)[0] == 0


def test_stop_passes_when_nothing_changed(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the working tree at HEAD, the stop hook runs nothing.

    The fixture's rule has no ceiling, so a check would fail: passing shows
    the hook didn't run one.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    assert run_hook(capsys, monkeypatch, "stop", stop_payload(repo)) == (0, "", "")


def test_stop_blocks_once_on_a_failing_check(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing check blocks the turn once, then only reports.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("house-rules.toml", CEILING_ONE)
    repo.snapshot()
    repo.write(SOURCE, "print(1)\nprint(2)\n")

    code, _, err = run_hook(capsys, monkeypatch, "stop", stop_payload(repo))
    assert code == 2
    assert "src/app.py:2: [no-print]" in err
    assert "no-print: 2 findings, above the ceiling of 1" in err

    code, out, err = run_hook(capsys, monkeypatch, "stop", stop_payload(repo, True))
    assert (code, err) == (0, "")
    assert "(Not blocking twice.)" in json.loads(out)["systemMessage"]


def test_stop_runs_the_extra_commands(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing `stop-also` command blocks; one that can't start is skipped.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    failing = shlex.join([sys.executable, "-c", "import sys; sys.exit('gate red')"])
    passing = shlex.join([sys.executable, "-c", "pass"])
    hooks = f"\n[hooks]\nstop-also = [{json.dumps(failing)}, {json.dumps(passing)}"
    repo.write(
        "house-rules.toml",
        CEILING_ONE + hooks + ', "no-such-command-anywhere"]\n',
    )
    repo.snapshot()
    repo.write(SOURCE, "print(1)\n")

    code, _, err = run_hook(capsys, monkeypatch, "stop", stop_payload(repo))

    assert code == 2
    assert "gate red" in err
    assert "house-rules check" not in err
    assert "no-such-command" not in err


def test_stop_passes_a_clean_turn(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A changed file that keeps every rule at its ceiling passes.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("house-rules.toml", CEILING_ONE)
    repo.snapshot()
    repo.write(SOURCE, "print(1)\n")

    assert run_hook(capsys, monkeypatch, "stop", stop_payload(repo)) == (0, "", "")
