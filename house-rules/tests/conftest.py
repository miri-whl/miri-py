"""Small fixture repos for the runner's tests.

Each test gets a git repo in pytest's temporary folder with one source file
and one local rule, `no-print`. The shipped rules are pointed at an empty
folder, so a test's counts don't move when a shipped rule changes. The
fixture builds HEAD with `git fast-import`, so no test
stages or commits anything with the porcelain commands, and nothing outside
the temporary folder is touched.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from house_rules import catalog

NO_PRINT: Final[str] = "no-print"
NO_PRINT_RULE: Final[str] = """\
id: no-print
language: python
severity: error
message: Call the logger, not print.
rule:
  pattern: print($$$ARGS)
metadata:
  revision: {revision}
"""
NO_EVAL: Final[str] = "no-eval"
NO_EVAL_RULE: Final[str] = """\
id: no-eval
language: python
severity: warning
message: Do not call eval.
rule:
  pattern: eval($$$ARGS)
metadata:
  revision: 1
"""
LOCAL_DIR: Final[str] = "rules-local"
SOURCE: Final[str] = "src/app.py"
CLEAN_SOURCE: Final[str] = "import logging\n\nlogging.info('ready')\n"
SETTINGS: Final[str] = """\
# The fixture's settings.
paths = ["src"]
local-rules = ["rules-local"]
"""
_BRANCH: Final[str] = "refs/heads/main"
_COMMITTER: Final[str] = "committer Fixture <fixture@example.invalid> 0 +0000"
_MESSAGE: Final[bytes] = b"fixture"


@dataclass(frozen=True)
class FixtureRepo:
    """A git repo in a temporary folder, with helpers to change it.

    Attributes:
        root: The repo's root, also the working directory during the test.
    """

    root: Path

    def write(self, relative: str, text: str) -> Path:
        """Write a file, making its folders.

        Args:
            relative: The file, relative to the root.
            text: Its text.

        Returns:
            The file's path.
        """
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def read(self, relative: str) -> str:
        """Read a file.

        Args:
            relative: The file, relative to the root.

        Returns:
            Its text.
        """
        return (self.root / relative).read_text(encoding="utf-8")

    def snapshot(self) -> None:
        """Make HEAD hold every file in the working tree, as a new commit.

        Built with `git fast-import` and `git read-tree`, so the index matches
        HEAD and the working tree is clean afterwards.
        """
        files = sorted(
            path
            for path in self.root.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(self.root).parts
        )
        has_head = _git(self.root, "rev-parse", "--verify", "-q", _BRANCH).returncode
        stream = [f"commit {_BRANCH}\n{_COMMITTER}\n".encode()]
        stream.append(b"data %d\n%s\n" % (len(_MESSAGE), _MESSAGE))
        if has_head == 0:
            stream.append(f"from {_BRANCH}^0\n".encode())
        stream.append(b"deleteall\n")
        for path in files:
            data = path.read_bytes()
            name = path.relative_to(self.root).as_posix().encode()
            stream.append(
                b"M 100644 inline %s\ndata %d\n%s\n" % (name, len(data), data)
            )
        subprocess.run(
            ["git", "fast-import", "--quiet"],
            cwd=self.root,
            input=b"".join(stream),
            check=True,
        )
        _git(self.root, "symbolic-ref", "HEAD", _BRANCH, check=True)
        _git(self.root, "read-tree", "HEAD", check=True)

    def tag(self, name: str) -> None:
        """Point a tag at HEAD, for a command that compares with a ref.

        Args:
            name: The tag's name.
        """
        _git(self.root, "update-ref", f"refs/tags/{name}", "HEAD", check=True)


def _git(
    root: Path, *arguments: str, check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run git in the fixture repo.

    Args:
        root: The repo.
        *arguments: git's arguments.
        check: Raise when git fails.

    Returns:
        The finished process.
    """
    return subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=check
    )


def no_print_rule(revision: int = 1) -> str:
    """The `no-print` rule's YAML at a revision.

    Args:
        revision: The revision its metadata names.

    Returns:
        The YAML.
    """
    return NO_PRINT_RULE.format(revision=revision)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FixtureRepo]:
    """A committed repo with a clean source file and the `no-print` rule.

    The shipped rules are pointed at an empty package folder, so the tests
    don't depend on the rules the wheel ships.

    Args:
        tmp_path: pytest's temporary folder.
        monkeypatch: pytest's patcher, for the working directory.

    Yields:
        The repo, with the working directory at its root.
    """
    fixture = _lay_out(tmp_path, monkeypatch)
    fixture.snapshot()
    yield fixture


@pytest.fixture
def unborn_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[FixtureRepo]:
    """The same repo with no commit yet, so HEAD names nothing.

    Args:
        tmp_path: pytest's temporary folder.
        monkeypatch: pytest's patcher, for the working directory.

    Yields:
        The repo, with the working directory at its root.
    """
    yield _lay_out(tmp_path, monkeypatch)


def _lay_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FixtureRepo:
    """Write the fixture repo's files, with no commit.

    Args:
        tmp_path: pytest's temporary folder.
        monkeypatch: pytest's patcher, for the shipped rules and the
            working directory.

    Returns:
        The repo, with the working directory at its root.
    """
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", check=True)
    fixture = FixtureRepo(root=root)
    fixture.write(SOURCE, CLEAN_SOURCE)
    fixture.write(f"{LOCAL_DIR}/{NO_PRINT}.yml", no_print_rule())
    fixture.write("house-rules.toml", SETTINGS)
    shipped = shipped_package(tmp_path / "shipped", {})
    monkeypatch.setattr(catalog, "shipped_dir", lambda: shipped)
    monkeypatch.chdir(root)
    return fixture


def shipped_package(folder: Path, rules: dict[str, str]) -> Path:
    """Build a stand-in for the installed package's rules and manifest.

    Args:
        folder: Where to build it.
        rules: Each shipped rule's YAML, by id; each is revision 1 and
            severity error in the manifest.

    Returns:
        The folder, laid out as the package is.
    """
    (folder / "rules").mkdir(parents=True)
    entries = []
    for rule_id, text in rules.items():
        (folder / "rules" / f"{rule_id}.yml").write_text(text, encoding="utf-8")
        entries.append(
            f'{{"id": "{rule_id}", "revision": 1, "severity": "error", '
            f'"replaces": "a test"}}'
        )
    (folder / "manifest.json").write_text(
        '{"rules": [' + ", ".join(entries) + "]}", encoding="utf-8"
    )
    return folder
