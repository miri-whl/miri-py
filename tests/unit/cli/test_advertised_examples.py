"""Every example a command advertises must actually run.

`miri build --help` advertised `--no-miri-suffix`, which does not exist:
the option is a flag, not a `--/--no-` pair, so the advertised command
errored with "No such option". A help example is a promise.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

from miri_py.app.cli import miri

#: These exercise the real product end to end: scoring a built wheel
#: with every vendored check, or spawning the CLI as a child process.
#: They are integration tests that happened to live under `unit/`, and
#: seven such files were 112 seconds of a 134-second "unit" run while
#: the other ~2,900 tests took 22. Marked `slow` so the fast gate
#: skips them; CI runs the whole suite with no marker filter, so
#: nothing loses coverage.
pytestmark = [pytest.mark.slow]


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PACKAGE_DIR = PROJECT_ROOT / "src/miri_py"

# `miri <command> --flag [value] ...` inside a docstring or help string.
EXAMPLE = re.compile(r"`miri ([a-z-]+)((?: --[a-z-]+(?:[ =][^\s`]+)?)*)`")


def command_modules() -> list[Path]:
    """The group in `app/` and every feature's command modules.

    Returns:
        The files, sorted: `app/*.py`, each `features/<x>/cli.py` and
        everything under each `features/<x>/cli/`.
    """
    paths = [
        *PACKAGE_DIR.glob("app/*.py"),
        *PACKAGE_DIR.glob("features/*/cli.py"),
        *PACKAGE_DIR.glob("features/*/cli/**/*.py"),
    ]
    return sorted(paths)


def advertised_examples() -> list[tuple[str, str, tuple[str, ...]]]:
    """Every advertised example that names at least one flag.

    Returns:
        (file under the package, command, flags) for each example.
    """
    found = []
    for path in command_modules():
        text = path.read_text(encoding="utf-8")
        source = path.relative_to(PACKAGE_DIR).as_posix()
        for command, args in EXAMPLE.findall(text):
            flags = tuple(a for a in args.split() if a.startswith("--"))
            if flags:
                found.append((source, command, flags))
    return found


@pytest.mark.unit
class TestAdvertisedExamples:
    """A flag named in help exists on the command that names it."""

    def test_examples_were_found(self):
        """A regex that matches nothing would pass the test below."""
        assert advertised_examples(), "no advertised examples found to check"

    @pytest.mark.parametrize(
        ("source", "command", "flags"),
        advertised_examples(),
        ids=lambda value: value if isinstance(value, str) else "-".join(value),
    )
    def test_every_advertised_flag_exists(
        self, source: str, command: str, flags: tuple[str, ...]
    ):
        """The command's own --help must name it."""
        assert command in miri.commands, (source, command)
        result = subprocess.run(
            [sys.executable, "-m", "miri_py.app.cli", command, "--help"],
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
        )
        text = result.stdout + result.stderr
        for flag in flags:
            assert flag in text, (source, command, flag)
