"""A make target that names a tool nobody installed is a broken target.

`make black-fix` exited 2 on `Command not found: black`. So did
`black-check`, `isort-fix`, `format`, `qa-fix`, `style-check`, `lint`,
`quality-gate`, `security-check`, `complexity-check` and every `twine`
and `bump2version` target. Three of the four tool variables in the
Makefile — BLACK, ISORT, FLAKE8 — pointed at binaries declared nowhere
in pyproject.toml, and ruff had replaced all three years of habit ago.

`scripts/qa/quality_dashboard.py` had already recorded the lesson in a
comment; the makefiles were the copies nobody updated. Nothing related
what a recipe runs to what the environment actually has, so the only
signal was a developer hitting it.

Two properties, both read off the venv's own bin directory so that
neither test carries a hand-written list of tool names:

1. every tool invoked through `poetry run` resolves there, and
2. no recipe invokes one of those tools bare, which would silently take
   whatever is on PATH — or nothing, as `bandit` and `radon` did.

A third test keeps CLAUDE.md's command list honest, since that list is
where a new contributor starts.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from typing import Final

import pytest

#: Repository root, from this file rather than the working directory.
ROOT: Final[Path] = Path(__file__).resolve().parents[2]

#: The venv's script directory — the ground truth for "installed".
BIN_DIR: Final[Path] = Path(sys.executable).parent

#: `poetry run <tool>` in a recipe.
POETRY_RUN: Final[re.Pattern[str]] = re.compile(r"poetry run ([a-z][a-z0-9_.-]*)")

#: A recipe line: a tab, optional @ / - / + prefixes, then the command.
RECIPE: Final[re.Pattern[str]] = re.compile(r"^\t[@+-]*\s*([a-zA-Z][a-zA-Z0-9_.-]*)")

#: `make <target>` in prose, including the `a / b` pairs CLAUDE.md uses.
#: Matching only the first name of a pair is what hid `format-fix` from
#: a grep during the original investigation.
DOCUMENTED: Final[re.Pattern[str]] = re.compile(
    r"^make ([a-z0-9-]+(?:\s*/\s*[a-z0-9-]+)*)", re.MULTILINE
)

#: Interpreters that legitimately appear bare because a make variable or
#: the shell supplies them, not the venv.
SHELL_PROVIDED: Final[frozenset[str]] = frozenset({"python3", "sh", "bash"})


def _makefiles() -> list[Path]:
    """Every makefile in the project.

    Returns:
        The root Makefile and each include under make/.
    """
    return sorted([ROOT / "Makefile", *(ROOT / "make").glob("*.mk")])


def _installed_tools() -> set[str]:
    """Console scripts the project's environment actually provides.

    Returns:
        Executable names in the venv's bin directory.
    """
    return {
        entry.name
        for entry in BIN_DIR.iterdir()
        if entry.is_file() and entry.stat().st_mode & 0o111
    }


@pytest.mark.unit
class TestEveryInvokedToolIsInstalled:
    """`poetry run <tool>` must find <tool>."""

    def test_no_recipe_runs_a_tool_the_environment_lacks(self) -> None:
        """The regression: black, isort, flake8, twine, bump2version."""
        missing: dict[str, list[str]] = {}
        for makefile in _makefiles():
            for tool in set(POETRY_RUN.findall(makefile.read_text())):
                if shutil.which(tool, path=str(BIN_DIR)):
                    continue
                missing.setdefault(tool, []).append(makefile.name)

        assert not missing, (
            "make recipes run tools that are not installed: "
            + "; ".join(
                f"{tool} ({', '.join(files)})" for tool, files in missing.items()
            )
            + " — declare it in pyproject.toml's dev group or use a tool that is"
        )


@pytest.mark.unit
class TestToolsRunInsideTheEnvironment:
    """A bare tool name takes PATH's copy, or none at all."""

    def test_no_recipe_invokes_a_project_tool_without_poetry_run(self) -> None:
        """`bandit`, `radon` and `pre-commit` were invoked bare.

        All three are declared dev dependencies, so they exist — in the
        venv, which a bare call does not consult. Two exited 2 with
        `command not found`; the third silently used a different copy.
        """
        tools = _installed_tools() - SHELL_PROVIDED
        bare: dict[str, list[str]] = {}
        for makefile in _makefiles():
            for number, line in enumerate(makefile.read_text().splitlines(), start=1):
                match = RECIPE.match(line)
                if match is None or match.group(1) not in tools:
                    continue
                bare.setdefault(match.group(1), []).append(f"{makefile.name}:{number}")

        assert not bare, (
            "make recipes invoke project tools outside the environment: "
            + "; ".join(f"{tool} at {', '.join(sites)}" for tool, sites in bare.items())
            + " — prefix with `poetry run`"
        )


@pytest.mark.unit
class TestDocumentedTargetsExist:
    """CLAUDE.md is where a new contributor starts."""

    def test_every_make_target_claude_md_names_is_defined(self) -> None:
        """It named `miri-lint-project` after the rename to `-score-`."""
        documented = {
            name.strip()
            for group in DOCUMENTED.findall((ROOT / "CLAUDE.md").read_text())
            for name in group.split("/")
        }
        defined: set[str] = set()
        for makefile in _makefiles():
            for line in makefile.read_text().splitlines():
                if line.startswith(("\t", "#", " ")) or ":" not in line:
                    continue
                defined.update(line.split(":", 1)[0].split())

        assert documented <= defined, (
            f"CLAUDE.md names targets that do not exist: "
            f"{sorted(documented - defined)}"
        )
