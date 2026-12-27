"""The shared Serena setup works in any checkout, and holds back until it is on.

The hooks in `.claude/settings.json` reach everyone who clones the repo, so
without `.serena/enabled`, which `make serena-setup` writes, they must do
nothing. With it, the guard blocks an edit of existing Python that goes
around Serena, and nothing else.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest
import yaml
from scripts.setup.serena import TRUST_KEY, SetupError, with_trust

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
GUARD: Final[Path] = ROOT / ".claude" / "hooks" / "serena_python_guard.py"
SETTINGS: Final[Path] = ROOT / ".claude" / "settings.json"
SHARED_CONFIG: Final[Path] = ROOT / ".serena" / "project.yml"
PROJECT_VARIABLE: Final[str] = "CLAUDE_PROJECT_DIR"
OLD: Final[str] = "src/old.py"
WORKTREE_FILE: Final[str] = ".claude/worktrees/agent-1/old.py"
CHECKOUT: Final[Path] = Path("/work/miri-py")
OTHER: Final[str] = "/work/other"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project with Serena turned on and existing files to edit.

    Args:
        tmp_path: Pytest's temporary folder.

    Returns:
        The project's folder.
    """
    for name in (OLD, WORKTREE_FILE, "README.md", ".serena/enabled"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    return tmp_path


def blocked(project: Path, tool: str, field: str, value: str) -> bool:
    """Whether the guard denies one tool call.

    Args:
        project: The project the call is made in.
        tool: The tool's name.
        field: The input field the guard reads.
        value: That field's value.

    Returns:
        True when the guard denies it.
    """
    call = {"tool_name": tool, "tool_input": {field: value}, "cwd": str(project)}
    done = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(call),
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, PROJECT_VARIABLE: str(project)},
    )
    return '"deny"' in done.stdout


@pytest.mark.unit
class TestTheGuard:
    """Only an edit of existing Python that goes around Serena is blocked."""

    @pytest.mark.parametrize("tool", ["Edit", "Write"])
    def test_an_edit_of_existing_python_is_blocked(
        self, project: Path, tool: str
    ) -> None:
        """Edit and Write are blocked on a Python file that exists.

        Args:
            project: The project.
            tool: The editing tool.
        """
        assert blocked(project, tool, "file_path", OLD)

    @pytest.mark.parametrize("path", ["src/new.py", "README.md", WORKTREE_FILE])
    def test_other_files_are_allowed(self, project: Path, path: str) -> None:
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
    def test_a_shell_edit_is_blocked(self, project: Path, command: str) -> None:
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
        ],
    )
    def test_a_command_that_edits_no_python_is_allowed(
        self, project: Path, command: str
    ) -> None:
        """Reading Python, and editing anything else, is allowed.

        Args:
            project: The project.
            command: The shell command.
        """
        assert not blocked(project, "Bash", "command", command)

    def test_it_does_nothing_until_serena_is_set_up(self, project: Path) -> None:
        """Someone without Serena can edit Python as usual.

        Args:
            project: The project.
        """
        (project / ".serena" / "enabled").unlink()

        assert not blocked(project, "Edit", "file_path", OLD)


@pytest.mark.unit
class TestWhatIsShared:
    """The files everyone gets name no one's machine."""

    @pytest.mark.parametrize("path", [SHARED_CONFIG, SETTINGS, GUARD])
    def test_no_home_folder_is_named(self, path: Path) -> None:
        """A path into someone's home folder would work for them alone.

        Args:
            path: The shared file.
        """
        text = path.read_text(encoding="utf-8")

        assert "/Users/" not in text
        assert "/home/" not in text

    def test_the_reminder_waits_for_the_setup(self) -> None:
        """Serena's reminder runs only when `.serena/enabled` exists."""
        lines = SETTINGS.read_text(encoding="utf-8").splitlines()
        reminders = [line for line in lines if "serena-hooks remind" in line]

        assert len(reminders) == 1
        assert ".serena/enabled" in reminders[0]


@pytest.mark.unit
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
        read = yaml.safe_load(changed)

        assert read == {"a": 1, "b": 2, TRUST_KEY: trusted}
        assert "# note" in changed
        assert with_trust(changed, CHECKOUT) == changed

    def test_trusting_everything_is_enough(self) -> None:
        """Settings that trust every project are left alone."""
        config = f'{TRUST_KEY}: ["**"]\n'

        assert with_trust(config, CHECKOUT) == config

    def test_an_inline_list_is_left_to_the_person(self) -> None:
        """A list the text edit can't extend is refused, not damaged."""
        with pytest.raises(SetupError):
            with_trust(f'{TRUST_KEY}: ["{OTHER}"]\n', CHECKOUT)
