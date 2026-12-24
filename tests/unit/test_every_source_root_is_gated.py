"""A gate scoped to one directory stops covering the tree when a second arrives.

`miri-framework/src` holds the MCP surface and the consume engine, and
every lint, type and security gate in this repo named `src/` alone. The
framework was therefore checked by nothing but its own tests from the
release that split it out until 0.10.4, and when it was finally pointed
at, mypy reported 21 errors in it.

This is the same defect as the scan cache's module list (reported as
X3): a scope written when one directory existed, correct that day, and
never revisited when the second arrived. Line coverage does not catch
it, because the gate runs and passes.

These assert the wiring, the way `test_release_is_gated_by_ci.py` does,
because what has to be prevented is a root being added later and no one
remembering the list of places that have to learn about it.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Final

import pytest
import yaml

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
WORKFLOWS: Final[Path] = ROOT / ".github" / "workflows"
#: Every directory holding shipped Python. A new one is added here and
#: to `ALL_SRC` in the Makefile together, and this fails until it is.
SOURCE_ROOTS: Final[tuple[str, ...]] = ("src", "miri-framework/src")
#: Directories that hold a `src/` but are not shipped from this repo.
NOT_SHIPPED: Final[frozenset[str]] = frozenset(
    {".generated", ".tmp", ".venv", "validation-frameworks"}
)
#: Folders built as their own wheel, each gated by its own workflow so the
#: folder and its workflow can move to another repo together
#: (docs/project/house-rules/plan.md). Each workflow must lint and
#: type-check its folder's `src/`.
OWN_WORKFLOW: Final[dict[str, str]] = {"house-rules": "house-rules.yml"}


def _roots_on_disk() -> list[str]:
    """Every `src` directory this repository actually holds.

    Read from disk rather than from a list, because a list is the
    thing that goes stale. `SOURCE_ROOTS` above is a list, so one test
    has to compare it against something that is not. A folder in
    `OWN_WORKFLOW` is left out here and checked against its workflow.

    Returns:
        Repo-relative source roots, sorted.
    """
    found = {"src"} if (ROOT / "src").is_dir() else set()
    for candidate in ROOT.glob("*/src"):
        name = candidate.parent.name
        if not candidate.is_dir() or name in NOT_SHIPPED or name in OWN_WORKFLOW:
            continue
        found.add(f"{name}/src")
    return sorted(found)


def _ci_steps() -> list[dict[str, Any]]:
    """The CI job's steps, in order.

    Returns:
        The step mappings.
    """
    workflow = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
    job = next(iter(workflow["jobs"].values()))
    steps: list[dict[str, Any]] = job["steps"]
    return steps


def _step_named(fragment: str) -> str:
    """One CI step's script.

    Args:
        fragment: Text appearing in the step's name.

    Returns:
        The step's `run` script.

    Raises:
        StopIteration: When no step's name holds the fragment.
    """
    step = next(
        step for step in _ci_steps() if fragment in (step.get("name") or "").lower()
    )
    run: str = step.get("run", "")
    return run


def _makefile_variable(name: str) -> list[str]:
    """One `:=` assignment from the Makefile, split into words.

    Args:
        name: The variable's name.

    Returns:
        Its words, or an empty list when it is not assigned.
    """
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    match = re.search(rf"^{re.escape(name)}\s*:=\s*(.+)$", text, re.MULTILINE)
    return match.group(1).split() if match else []


@pytest.mark.unit
class TestNoSourceRootGoesUnnoticed:
    """The list is checked against the tree, not only against itself."""

    def test_every_root_on_disk_is_declared(self) -> None:
        """A third `src/` appearing is what has to be caught.

        Comparing the Makefile to a constant in this file catches a
        Makefile edited without the constant, and the reverse. It does
        not catch a new directory that neither has heard of, which is
        the case that actually happened: `miri-framework/src` existed
        for nine releases while every gate named `src/`.
        """
        assert _roots_on_disk() == sorted(SOURCE_ROOTS), (
            f"source roots on disk are {_roots_on_disk()} but "
            f"SOURCE_ROOTS declares {sorted(SOURCE_ROOTS)}. Add the new "
            f"root here, to ALL_SRC and LINT_PATHS in the Makefile, and "
            f"to the ruff and mypy steps in ci.yml."
        )


@pytest.mark.unit
class TestTheMakefileKnowsEverySourceRoot:
    """`ALL_SRC` is the single list the lint targets read."""

    def test_all_src_holds_every_root(self) -> None:
        """A root missing here is a root nothing type-checks."""
        assert _makefile_variable("ALL_SRC") == list(SOURCE_ROOTS)

    def test_lint_paths_holds_every_root_and_its_tests(self) -> None:
        """Formatting and import order cover the tests too."""
        assert _makefile_variable("LINT_PATHS") == [
            "src",
            "miri-framework/src",
            "tests",
            "miri-framework/tests",
        ]

    @pytest.mark.parametrize("tool", ["mypy", "ruff check", "bandit -r", "radon cc"])
    def test_no_lint_target_is_scoped_to_one_root(self, tool: str) -> None:
        """`$(SRC_DIR)` is the spelling that caused this.

        It is still right for the targets that genuinely mean the
        shipped package, so this checks the checkers rather than
        banning the variable.

        Args:
            tool: The command whose scope is checked.
        """
        text = (ROOT / "make" / "lint.mk").read_text(encoding="utf-8")

        assert f"{tool} $(SRC_DIR)" not in text


@pytest.mark.unit
class TestCIGatesEverySourceRoot:
    """The workflow names both roots, not just the one it started with."""

    @pytest.mark.parametrize("root", SOURCE_ROOTS)
    def test_ruff_covers_the_root(self, root: str) -> None:
        """Formatting and lint, which is the step that read `src/`.

        Args:
            root: The source root that must appear.
        """
        script = _step_named("lint (ruff)")

        assert f"{root}/" in script

    @pytest.mark.parametrize("root", SOURCE_ROOTS)
    def test_mypy_covers_the_root(self, root: str) -> None:
        """The ceiling means nothing over a partial tree.

        Args:
            root: The source root that must appear.
        """
        script = _step_named("mypy")

        assert root in script

    def test_the_mypy_ceiling_is_still_zero(self) -> None:
        """Adding a root is not a reason to raise it.

        Widening a gate and relaxing it in the same change leaves no
        one able to tell which of the two the next failure came from.
        """
        script = _step_named("mypy")
        ceiling = re.search(r"CEILING\s*=\s*(\d+)", script)

        assert ceiling is not None
        assert int(ceiling.group(1)) == 0


@pytest.mark.unit
class TestAFolderWithItsOwnWorkflowIsGatedThere:
    """A `src/` kept out of `SOURCE_ROOTS` still has a gate: its own job."""

    @pytest.mark.parametrize(("folder", "workflow"), sorted(OWN_WORKFLOW.items()))
    def test_its_workflow_lints_and_type_checks_it(
        self, folder: str, workflow: str
    ) -> None:
        """The folder's job runs in the folder, with ruff over `src` and mypy.

        Args:
            folder: The folder that holds the `src/`.
            workflow: Its workflow file's name.
        """
        assert (ROOT / folder / "src").is_dir()
        document = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))
        job = next(iter(document["jobs"].values()))
        scripts = " ".join(step.get("run", "") for step in job["steps"])

        assert job["defaults"]["run"]["working-directory"] == folder
        assert "ruff check src" in scripts
        assert "mypy" in scripts
