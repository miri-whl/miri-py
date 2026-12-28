"""What git knows about the repo's files."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Final

from house_rules.config import Settings
from house_rules.constants import TEXT_ENCODING
from house_rules.refactor.wire import RefactorError

#: git grep exits 0 with a match and 1 with none.
_GREP_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 1})
_OK: Final[frozenset[int]] = frozenset({0})


def grep(settings: Settings, *arguments: str) -> str:
    """Search the repo's own files for whole words.

    Args:
        settings: The repo's settings.
        *arguments: The output's form and the words.

    Returns:
        What git printed, empty when nothing matches.

    Raises:
        RefactorError: git failed.
    """
    return _git(settings, _GREP_EXIT_CODES, "grep", "-IwF", "--untracked", *arguments)


def repo_files(settings: Settings) -> tuple[Path, ...]:
    """The files git tracks, and new ones it doesn't ignore.

    Args:
        settings: The repo's settings.

    Returns:
        Each file that exists and isn't a link, sorted.

    Raises:
        RefactorError: git failed.
    """
    listed = _git(
        settings, _OK, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    paths = {settings.root / name for name in listed.split("\0") if name}
    return tuple(sorted(p for p in paths if p.is_file() and not p.is_symlink()))


def _git(settings: Settings, expected: frozenset[int], *arguments: str) -> str:
    """Run git at the repo's root.

    Args:
        settings: The repo's settings.
        expected: The exit codes that mean it worked.
        *arguments: git's arguments.

    Returns:
        What it printed.

    Raises:
        RefactorError: It failed.
    """
    done = subprocess.run(  # noqa: S603 - our own arguments
        ["git", *arguments],  # noqa: S607
        cwd=settings.root,
        capture_output=True,
        encoding=TEXT_ENCODING,
        errors="replace",
        check=False,
    )
    if done.returncode not in expected:
        raise RefactorError(f"git {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout
