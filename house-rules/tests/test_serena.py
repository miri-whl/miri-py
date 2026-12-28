"""`house-rules serena`: the shared files, the checkout's setup and the hooks.

The hooks reach everyone who clones a repo, so without `.serena/enabled`, which
the setup writes, they do nothing. No test starts Serena: a small stand-in
answers in its place, over the same messages.
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
import yaml

from conftest import FixtureRepo
from house_rules.cli import main
from house_rules.config import ConfigError, KnownCall, load_settings
from house_rules.jsonio import ToolError
from house_rules.serena import checkout, shared
from house_rules.serena.checkout import TRUST_KEY, with_trust
from house_rules.serena.guard import ENABLED_FILE, PROJECT_VARIABLE, ToolCall

OLD: Final[str] = "src/old.py"
WORKTREE_FILE: Final[str] = ".claude/worktrees/agent-1/old.py"
CHECKOUT: Final[Path] = Path("/work/app")
OTHER: Final[str] = "/work/other"
KNOWN: Final[str] = (
    '\n[serena]\nmethod = "Report/render"\nfile = "src/app.py"\n' f'caller = "{OLD}"\n'
)
#: Answers as Serena does: a session id, then the callers it is told to find.
STAND_IN: Final[str] = """\
#!{python}
import json, sys
answers = {{
    "initialize": {{}},
    "initial_instructions": "Your session id is `abc123`.",
    "serena_repl": {callers!r},
}}
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    name = message["params"].get("name", message["method"])
    if name == "serena_repl":
        assert message["params"]["arguments"]["session"] == "abc123"
    result = {{"content": [{{"type": "text", "text": answers[name]}}]}}
    print(json.dumps({{"id": message["id"], "result": result}}), flush=True)
"""


@pytest.fixture
def project(repo: FixtureRepo, monkeypatch: pytest.MonkeyPatch) -> FixtureRepo:
    """A repo with the hooks on and existing files to edit.

    Args:
        repo: The fixture repo.
        monkeypatch: pytest's patcher.

    Returns:
        The repo.
    """
    for name in (OLD, WORKTREE_FILE, "README.md", ENABLED_FILE):
        repo.write(name, "")
    monkeypatch.setenv(PROJECT_VARIABLE, str(repo.root))
    return repo


@dataclass(frozen=True)
class Person:
    """One person's machine, with a stand-in for Serena.

    Attributes:
        config: Their own Serena settings.
        commands: The folder their commands are in.
    """

    config: Path
    commands: Path

    def install(self, name: str, text: str) -> None:
        """Install a command.

        Args:
            name: The command.
            text: Its script.
        """
        path = self.commands / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def install_serena(self, callers: str) -> None:
        """Install a Serena that finds these callers.

        Args:
            callers: Its answer.
        """
        self.install("serena", STAND_IN.format(python=sys.executable, callers=callers))


@pytest.fixture
def person(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Person:
    """A machine of its own, so no test reads or writes the real settings.

    Args:
        tmp_path_factory: pytest's temporary folders.
        monkeypatch: pytest's patcher.

    Returns:
        The machine.
    """
    home = tmp_path_factory.mktemp("home")
    config = home / "serena_config.yml"
    config.write_text(f"{TRUST_KEY}: []\n", encoding="utf-8")
    monkeypatch.setenv("SERENA_HOME", str(home))
    monkeypatch.setattr(checkout, "_USER_BIN", home)
    found = Person(config, home)
    found.install("uvx", "#!/bin/sh\n")
    return found


def run(capsys: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """Run `house-rules serena`.

    Args:
        capsys: pytest's output capture.
        *arguments: What follows `serena`.

    Returns:
        The exit code, stdout and stderr.
    """
    code = main(["serena", *arguments])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def payload(project: FixtureRepo, tool: str, field: str, value: str) -> str:
    """What Claude Code sends a hook before a call.

    Args:
        project: The project the call is made in.
        tool: The tool's name.
        field: The one input field the call has.
        value: That field's value.

    Returns:
        The JSON.
    """
    call = {"tool_name": tool, "tool_input": {field: value}, "cwd": str(project.root)}
    return json.dumps(call)


def blocked(project: FixtureRepo, tool: str, field: str, value: str) -> bool:
    """Whether the guard would block a call.

    Args:
        project: The project the call is made in.
        tool: The tool's name.
        field: The one input field the call has.
        value: That field's value.

    Returns:
        True when the call edits existing Python.
    """
    return bool(ToolCall.read(payload(project, tool, field, value)).edited_files())


class TestTheGuard:
    """Only an edit of existing Python that goes around Serena is blocked."""

    @pytest.mark.parametrize("tool", ["Edit", "Write"])
    def test_an_edit_of_existing_python_is_blocked(
        self, project: FixtureRepo, tool: str
    ) -> None:
        """Edit and Write are blocked on a Python file that exists.

        Args:
            project: The project.
            tool: The editing tool.
        """
        assert blocked(project, tool, "file_path", OLD)

    @pytest.mark.parametrize("path", ["src/new.py", "README.md", WORKTREE_FILE])
    def test_other_files_are_allowed(self, project: FixtureRepo, path: str) -> None:
        """A new file, other file types and an agent's worktree are allowed.

        Args:
            project: The project.
            path: The file written.
        """
        assert not blocked(project, "Write", "file_path", path)

    @pytest.mark.parametrize(
        "command",
        [
            f"sed -i '' 's/a/b/' {OLD}",
            f"git status && sed -E -i.bak 's/a/b/' {OLD}",
            f"perl -pi -e 's/a/b/' {OLD}",
            f"echo x >> {OLD}",
            f"cat notes | tee {OLD}",
            f"cat > {OLD} <<'E'\nx = 1\nE",
        ],
    )
    def test_a_shell_edit_is_blocked(self, project: FixtureRepo, command: str) -> None:
        """The common ways to edit a file from the shell are blocked.

        Args:
            project: The project.
            command: The shell command.
        """
        assert blocked(project, "Bash", "command", command)

    @pytest.mark.parametrize(
        "command",
        [
            f"sed -n 1,20p {OLD}",
            f"grep -n x {OLD} > out.txt",
            f"poetry run ruff check {OLD}",
            "sed -i '' 's/a/b/' README.md",
            f"cat > notes.md <<'E'\nsed -i x {OLD}\nE",
            "echo 'an open quote",
        ],
    )
    def test_a_command_that_edits_no_python_is_allowed(
        self, project: FixtureRepo, command: str
    ) -> None:
        """Reading Python, and editing anything else, is allowed.

        Args:
            project: The project.
            command: The shell command.
        """
        assert not blocked(project, "Bash", "command", command)

    @pytest.mark.parametrize("is_on", [True, False])
    def test_the_command_speaks_only_when_the_setup_ran(
        self,
        project: FixtureRepo,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        is_on: bool,
    ) -> None:
        """It prints Claude Code's own shape, and nothing without the setup.

        Args:
            project: The project.
            capsys: pytest's output capture.
            monkeypatch: pytest's patcher.
            is_on: Whether `.serena/enabled` exists.
        """
        if not is_on:
            (project.root / ENABLED_FILE).unlink()
        call = payload(project, "Edit", "file_path", OLD)
        monkeypatch.setattr(sys, "stdin", io.StringIO(call))

        code, out, _ = run(capsys, "guard")

        assert code == 0
        if not is_on:
            assert out == ""
            return
        answer = json.loads(out)["hookSpecificOutput"]
        assert answer["hookEventName"] == "PreToolUse"
        assert answer["permissionDecision"] == "deny"
        assert OLD in answer["permissionDecisionReason"]


class TestTheReminder:
    """Serena hears only of calls about Python."""

    @pytest.mark.parametrize(
        ("tool", "field", "value"),
        [
            ("Read", "file_path", OLD),
            ("Grep", "pattern", "x"),
            ("Bash", "command", f"cat {OLD}"),
            ("Bash", "command", f"cat a.log; sed -n 1,9p {OLD} | head"),
            ("Bash", "command", "grep -rn thing src"),
            ("Bash", "command", "cd src && rg thing"),
            ("mcp__serena__serena_repl", "code", "1"),
        ],
    )
    def test_python_counts(
        self, project: FixtureRepo, tool: str, field: str, value: str
    ) -> None:
        """A read or search of Python is passed on, and so is a Serena call.

        Args:
            project: The project.
            tool: The tool.
            field: Its input field.
            value: That field's value.
        """
        assert ToolCall.read(payload(project, tool, field, value)).is_about_python()

    @pytest.mark.parametrize(
        ("tool", "field", "value"),
        [
            ("Read", "file_path", "house-rules.toml"),
            ("Grep", "path", "docs/index.md"),
            ("Bash", "command", "cat out.log .claude/settings.json"),
            ("Bash", "command", "make test | tail -5"),
            ("Bash", "command", "make test 2>&1 | grep FAILED"),
            ("Bash", "command", "awk '/x/' Makefile.mk"),
            ("Bash", "command", "grep -n thing README.md pyproject.toml"),
            ("Edit", "file_path", OLD),
        ],
    )
    def test_anything_else_does_not(
        self, project: FixtureRepo, tool: str, field: str, value: str
    ) -> None:
        """Logs, settings and another program's output are not code.

        Args:
            project: The project.
            tool: The tool.
            field: Its input field.
            value: That field's value.
        """
        call = ToolCall.read(payload(project, tool, field, value))

        assert not call.is_about_python()

    def test_serenas_hook_gets_the_call_as_it_came(
        self,
        project: FixtureRepo,
        person: Person,
        capfd: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """What Serena's hook prints reaches Claude Code.

        Args:
            project: The project.
            person: The machine.
            capfd: pytest's capture, which sees other programs too.
            monkeypatch: pytest's patcher.
        """
        person.install("serena-hooks", '#!/bin/sh\necho "$@"\ncat\n')
        call = payload(project, "Read", "file_path", OLD)
        monkeypatch.setattr(sys, "stdin", io.StringIO(call))

        assert main(["serena", "remind"]) == 0
        assert capfd.readouterr().out == f"remind --client claude-code\n{call}"


class TestTheSharedFiles:
    """`init` writes what is missing and keeps what a repo changed."""

    def test_a_new_repo_gets_every_file(
        self, repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The settings name the repo, and the hooks wait for the setup.

        Args:
            repo: The fixture repo.
            capsys: pytest's output capture.
        """
        code, _, _ = run(capsys, "init")

        assert code == 0
        assert yaml.safe_load(repo.read(shared.PROJECT_FILE))["project_name"] == "repo"
        assert "/enabled" in repo.read(shared.IGNORE_FILE).splitlines()
        assert repo.read(shared.SKILL_FILE) == shared.shipped("SKILL.md")
        groups = json.loads(repo.read(shared.CLAUDE_SETTINGS))["hooks"]["PreToolUse"]
        commands = [hook["command"] for group in groups for hook in group["hooks"]]
        assert len(commands) == 2
        for command in commands:
            assert command.startswith('[ ! -f "$CLAUDE_PROJECT_DIR"/.serena/enabled ]')
            assert command.endswith("|| true")

    def test_a_second_run_changes_nothing(
        self, repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Running it again is safe.

        Args:
            repo: The fixture repo.
            capsys: pytest's output capture.
        """
        run(capsys, "init")
        before = repo.read(shared.CLAUDE_SETTINGS)

        _, out, _ = run(capsys, "init")

        assert ": written" not in out
        assert repo.read(shared.CLAUDE_SETTINGS) == before

    def test_a_repos_own_choices_stay(
        self, repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Its settings, other hooks and edited skill are kept; `--update` asks.

        Args:
            repo: The fixture repo.
            capsys: pytest's output capture.
        """
        repo.write(shared.PROJECT_FILE, "project_name: mine\n")
        repo.write(shared.IGNORE_FILE, "/cache\n")
        repo.write(shared.SKILL_FILE, "my own\n")
        repo.write(shared.CLAUDE_SETTINGS, '{"model": "x", "hooks": {"Stop": []}}')

        _, out, _ = run(capsys, "init")

        assert repo.read(shared.PROJECT_FILE) == "project_name: mine\n"
        assert repo.read(shared.IGNORE_FILE) == (
            "/cache\n/memories\n/project.local.yml\n/enabled\n"
        )
        assert repo.read(shared.SKILL_FILE) == "my own\n"
        assert "--update" in out
        settings = json.loads(repo.read(shared.CLAUDE_SETTINGS))
        assert settings["model"] == "x"
        assert sorted(settings["hooks"]) == ["PreToolUse", "Stop"]

        run(capsys, "init", "--update")

        assert repo.read(shared.SKILL_FILE) == shared.shipped("SKILL.md")

    def test_memories_a_repo_shares_stay_shared(
        self, repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A line the repo turned around with `!` is not added again.

        Args:
            repo: The fixture repo.
            capsys: pytest's output capture.
        """
        repo.write(shared.IGNORE_FILE, "/cache\n!/memories\n")

        run(capsys, "init")

        lines = repo.read(shared.IGNORE_FILE).splitlines()
        assert "/memories" not in lines
        assert "/enabled" in lines

    def test_settings_it_cannot_add_to_stop_it_before_it_writes(
        self, repo: FixtureRepo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Nothing is half done.

        Args:
            repo: The fixture repo.
            capsys: pytest's output capture.
        """
        repo.write(shared.CLAUDE_SETTINGS, '{"hooks": []}')

        code, _, err = run(capsys, "init")

        assert code == 2
        assert shared.CLAUDE_SETTINGS in err
        assert not (repo.root / shared.PROJECT_FILE).exists()


class TestTheCheckout:
    """The hooks come on only after Serena found the known caller."""

    @pytest.fixture
    def ready(self, repo: FixtureRepo) -> FixtureRepo:
        """A repo with everything the check needs.

        Args:
            repo: The fixture repo.

        Returns:
            The repo.
        """
        repo.write(OLD, "")
        repo.write(".venv/pyvenv.cfg", "")
        repo.write("house-rules.toml", repo.read("house-rules.toml") + KNOWN)
        repo.write(shared.PROJECT_FILE, "")
        return repo

    def test_setup_trusts_checks_and_turns_the_hooks_on(
        self, ready: FixtureRepo, person: Person, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """All three steps happen.

        Args:
            ready: The repo.
            person: The machine.
            capsys: pytest's output capture.
        """
        person.install_serena(callers=f"['{OLD}']")

        code, out, err = run(capsys, "setup")

        assert (code, err) == (0, "")
        assert f"found the caller in {OLD}" in out
        assert str(ready.root) in person.config.read_text("utf-8")
        assert (ready.root / ENABLED_FILE).is_file()

    @pytest.mark.parametrize("trusts", [True, False])
    def test_check_says_when_the_checkout_is_not_trusted(
        self,
        ready: FixtureRepo,
        person: Person,
        capsys: pytest.CaptureFixture[str],
        trusts: bool,
    ) -> None:
        """A right answer before the setup doesn't pass for a finished setup.

        Args:
            ready: The repo.
            person: The machine.
            capsys: pytest's output capture.
            trusts: Whether Serena's settings trust the repo's folder.
        """
        person.install_serena(callers=f"['{OLD}']")
        if trusts:
            pattern = f'{TRUST_KEY}:\n- "{ready.root.parent}/**"\n'
            person.config.write_text(pattern, encoding="utf-8")

        code, out, _ = run(capsys, "check")

        assert code == 0
        assert f"found the caller in {OLD}" in out
        assert ("house-rules serena setup" in out) is not trusts

    def test_a_missed_caller_leaves_the_hooks_off(
        self, ready: FixtureRepo, person: Person, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Hooks that were on go off when Serena stops finding callers.

        Args:
            ready: The repo.
            person: The machine.
            capsys: pytest's output capture.
        """
        person.install_serena(callers="[]")
        ready.write(ENABLED_FILE, "")

        code, _, err = run(capsys, "setup")

        assert code == 2
        assert f"missed the caller in {OLD}" in err
        assert not (ready.root / ENABLED_FILE).exists()

    def test_a_serena_that_stops_is_reported(
        self, ready: FixtureRepo, person: Person, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A crash is one line, not a traceback or a wait.

        Args:
            ready: The repo.
            person: The machine.
            capsys: pytest's output capture.
        """
        person.install("serena", "#!/bin/sh\nexit 3\n")

        code, _, err = run(capsys, "check")

        assert code == 2
        assert "Serena stopped" in err

    def test_a_repo_that_names_no_call_is_told_to(
        self, repo: FixtureRepo, person: Person, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Without a known answer the check would prove nothing.

        Args:
            repo: The fixture repo.
            person: The machine.
            capsys: pytest's output capture.
        """
        code, _, err = run(capsys, "check")

        assert code == 2
        assert "has no [serena] table" in err


class TestTheKnownCall:
    """The `[serena]` table is read whole, or refused."""

    def test_it_is_read(self, repo: FixtureRepo) -> None:
        """Each key reaches the settings.

        Args:
            repo: The fixture repo.
        """
        repo.write(OLD, "")
        repo.write("house-rules.toml", KNOWN)

        known = load_settings(repo.root).known_call

        assert known == KnownCall("Report/render", "src/app.py", OLD)

    @pytest.mark.parametrize(
        ("table", "reason"),
        [
            ('method = "a"\n', "needs method, file, caller"),
            ('method = "a"\nfile = "no.py"\ncaller = "src/app.py"\n', "names no.py"),
            ('method = 1\nfile = "a"\ncaller = "b"\n', "list of strings"),
        ],
    )
    def test_a_broken_table_is_refused(
        self, repo: FixtureRepo, table: str, reason: str
    ) -> None:
        """The message says what is wrong.

        Args:
            repo: The fixture repo.
            table: The table's lines.
            reason: Part of the message.
        """
        repo.write("house-rules.toml", f"[serena]\n{table}")

        with pytest.raises(ConfigError, match=reason):
            load_settings(repo.root)


class TestTrustingTheCheckout:
    """The checkout joins Serena's trusted projects once, and the rest stays."""

    @pytest.mark.parametrize(
        ("config", "trusted"),
        [
            (f"a: 1\n{TRUST_KEY}: []\n# note\nb: 2\n", [str(CHECKOUT)]),
            (f"a: 1\n{TRUST_KEY}:\n# note\nb: 2\n", [str(CHECKOUT)]),
            (
                f'a: 1\n{TRUST_KEY}:\n- "{OTHER}"\n# note\nb: 2\n',
                [str(CHECKOUT), OTHER],
            ),
            ("a: 1\n# note\nb: 2\n", [str(CHECKOUT)]),
        ],
    )
    def test_it_is_added(self, config: str, trusted: list[str]) -> None:
        """Every way the setting is written gains the checkout.

        Args:
            config: Serena's settings before.
            trusted: The projects trusted after.
        """
        changed = with_trust(config, CHECKOUT)

        assert yaml.safe_load(changed) == {"a": 1, "b": 2, TRUST_KEY: trusted}
        assert "# note" in changed
        assert with_trust(changed, CHECKOUT) == changed

    @pytest.mark.parametrize("pattern", ["**", "/work/**"])
    def test_a_pattern_that_covers_it_is_enough(self, pattern: str) -> None:
        """Settings that already trust the folder are left alone.

        Args:
            pattern: A trusted pattern that matches the checkout.
        """
        config = f'{TRUST_KEY}: ["{pattern}"]\n'

        assert with_trust(config, CHECKOUT) == config

    def test_a_folder_with_brackets_in_its_name_can_be_trusted(self) -> None:
        """The entry is a glob to Serena, and the path still counts as named."""
        folder = Path("/work/app[1]")

        changed = with_trust(f"{TRUST_KEY}: []\n", folder)

        assert with_trust(changed, folder) == changed

    def test_an_inline_list_is_left_to_the_person(self) -> None:
        """A list the text edit can't extend is refused, not damaged."""
        with pytest.raises(ToolError):
            with_trust(f'{TRUST_KEY}: ["{OTHER}"]\n', CHECKOUT)
