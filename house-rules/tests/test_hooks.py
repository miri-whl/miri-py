"""`house-rules hook edit` and `hook stop`, fed Claude Code's JSON on stdin."""

from __future__ import annotations

import io
import json
import os
import shlex
import sys
import time

import pytest

from conftest import SETTINGS, SOURCE, FixtureRepo
from house_rules.cli import main
from house_rules.constants import JUST_EDITED_SECONDS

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


def test_edit_lists_only_the_line_it_wrote(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One more copy of old code is listed on its line, and the old one isn't.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "print(1)\n")
    repo.snapshot()
    repo.write(SOURCE, "print(1)\nprint(1)\n")

    code, _, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, SOURCE))

    assert code == 2
    assert "line 2: Call the logger, not print." in err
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


def unnamed_payload(repo: FixtureRepo) -> str:
    """The PostToolUse JSON of a tool that names no file, such as Serena's.

    Args:
        repo: The fixture repo.

    Returns:
        The JSON.
    """
    return json.dumps(
        {
            "cwd": str(repo.root),
            "tool_name": "mcp__serena__serena_repl",
            "tool_input": {"code": "s.edit.replace_content(...)"},
        }
    )


def test_edit_judges_what_an_unnamed_tool_just_wrote(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A tool call that names no file is judged by each file it changed.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "x = 1\n")
    repo.snapshot()
    repo.write(SOURCE, "print(1)\n")
    repo.write("src/new.py", "print(1)\n")

    code, _, err = run_hook(capsys, monkeypatch, "edit", unnamed_payload(repo))

    assert code == 2
    assert f"{SOURCE}: no-print has 1 findings in this file, 0 at HEAD." in err
    assert "src/new.py: no-print has 1 findings in this file, 0 at HEAD." in err


def test_edit_leaves_older_changes_to_the_stop_hook(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A call that names no file isn't blamed for a change made long before it.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "x = 1\n")
    repo.snapshot()
    repo.write(SOURCE, "print(1)\n")
    before = time.time() - 2 * JUST_EDITED_SECONDS
    os.utime(repo.root / SOURCE, (before, before))

    code, _, err = run_hook(capsys, monkeypatch, "edit", unnamed_payload(repo))

    assert (code, err) == (0, "")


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


def test_stop_lists_only_what_the_turn_added(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The failing rule's findings HEAD already had are left out of the list.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("house-rules.toml", CEILING_ONE)
    repo.write(SOURCE, "print(1)\n")
    repo.snapshot()
    repo.write(SOURCE, "print(1)\nprint(2)\n")

    code, _, err = run_hook(capsys, monkeypatch, "stop", stop_payload(repo))

    assert code == 2
    assert "src/app.py:2: [no-print]" in err
    assert "src/app.py:1: [no-print]" not in err
    assert "`house-rules check --all` lists every one" in err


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


def test_edit_blocks_a_bare_ignore_the_edit_added(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bare comment that lowers the count still blocks, with check's message.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "print('old')\n")
    repo.snapshot()
    repo.write(SOURCE, "print('old')  # ast-grep-ignore\n")

    code, _, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, SOURCE))

    assert code == 2
    assert (
        "src/app.py:1: `# ast-grep-ignore` names no rule, so it hides every rule "
        "on its line. Name one: `# ast-grep-ignore: <id>`." in err
    )
    assert "findings in this file" not in err


def test_edit_lets_a_bare_ignore_head_has_be(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bare comment HEAD already has doesn't block an edit elsewhere.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write(SOURCE, "print('old')  # ast-grep-ignore\n")
    repo.snapshot()
    repo.write(SOURCE, "import logging\nprint('old')  # ast-grep-ignore\n")

    code, out, err = run_hook(capsys, monkeypatch, "edit", edit_payload(repo, SOURCE))

    assert (code, out, err) == (0, "", "")


def test_edit_blocks_a_bare_ignore_in_a_new_file(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file HEAD doesn't have counts its bare comments from zero.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("src/new.py", "x = 1  # ast-grep-ignore\n")

    code, _, err = run_hook(
        capsys, monkeypatch, "edit", edit_payload(repo, "src/new.py")
    )

    assert code == 2
    assert "src/new.py:1: `# ast-grep-ignore` names no rule" in err


def test_edit_reads_no_comment_in_a_file_no_rule_reads(
    repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bare comment in a file ast-grep skips is left alone, as `check` does.

    ast-grep reads no `.txt` file, so `check` never sees the comment either.

    Args:
        repo: The fixture repo.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    repo.write("src/notes.txt", "# ast-grep-ignore\n")

    code, _, err = run_hook(
        capsys, monkeypatch, "edit", edit_payload(repo, "src/notes.txt")
    )

    assert (code, err) == (0, "")


def test_edit_stays_silent_with_no_commit(
    unborn_repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no HEAD to compare with, the edit hook lets every edit pass.

    Args:
        unborn_repo: The fixture repo, with no commit.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    unborn_repo.write(SOURCE, "print(1)  # ast-grep-ignore\nprint(2)\n")

    result = run_hook(capsys, monkeypatch, "edit", edit_payload(unborn_repo, SOURCE))

    assert result == (0, "", "")


def test_stop_still_checks_with_no_commit(
    unborn_repo: FixtureRepo,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no HEAD, every file is new, so the stop hook runs the whole check.

    Args:
        unborn_repo: The fixture repo, with no commit.
        capsys: pytest's output capture.
        monkeypatch: pytest's patcher.
    """
    unborn_repo.write("house-rules.toml", CEILING_ONE)
    unborn_repo.write(SOURCE, "print(1)\nprint(2)\n")

    code, _, err = run_hook(capsys, monkeypatch, "stop", stop_payload(unborn_repo))

    assert code == 2
    assert "no-print: 2 findings, above the ceiling of 1" in err
    assert "src/app.py:1: [no-print]" in err
