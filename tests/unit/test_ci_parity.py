"""`make test-ci` runs CI's test job, and stays that job when CI changes.

`make test` was the local gate, and it is narrower than CI in two ways:
it skips the tests marked slow and runs the unit suite in parallel. A
change that passed it could still fail CI, and the stage 3 falsify of
0.12.0 found the gates run by hand drifting from CI's command. The third
difference is the interpreter: CI runs one Python version, and PR #75
failed there on a signature that only that version reports.

`make/test.mk` holds CI's command and version as two variables. These
tests read both files, as `test_every_source_root_is_gated.py` does, so
editing one without the other fails here rather than in CI.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Final

import pytest
import yaml

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
CI_WORKFLOW: Final[Path] = ROOT / ".github" / "workflows" / "ci.yml"
TEST_MAKEFILE: Final[Path] = ROOT / "make" / "test.mk"
#: The CI step that runs the test suite, and the one that installs what it needs.
TEST_STEP: Final[str] = "Test with coverage"
FIXTURE_STEP: Final[str] = "Install consumption fixture wheels"
#: The `fixtures` target's recipe runs the same script as CI's fixture step.
FIXTURE_SCRIPT: Final[str] = "scripts/build_fixture_wheels.py --install"


def _variable(name: str) -> str:
    """A variable `make/test.mk` assigns with `:=`.

    Args:
        name: The variable.

    Returns:
        Its value.
    """
    text = TEST_MAKEFILE.read_text(encoding="utf-8")
    found = re.search(rf"^{name} := (.+)$", text, re.MULTILINE)
    assert found, f"make/test.mk assigns no {name}"
    return found.group(1).strip()


def _steps() -> list[dict[str, Any]]:
    """The CI test job's steps, in order.

    Returns:
        The step mappings.
    """
    workflow = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    job = next(iter(workflow["jobs"].values()))
    steps: list[dict[str, Any]] = job["steps"]
    return steps


def _step(name: str) -> dict[str, Any]:
    """The CI step with this name.

    Args:
        name: The step's name.

    Returns:
        The step.
    """
    return next(step for step in _steps() if step.get("name") == name)


@pytest.mark.unit
class TestTheTargetIsCi:
    """`make test-ci` runs what CI runs, on the version CI names."""

    def test_the_pytest_command_is_cis(self) -> None:
        """CI's test step is `poetry run pytest` with the target's arguments."""
        command = f"poetry run pytest {_variable('CI_PYTEST_ARGS')}"
        assert _step(TEST_STEP)["run"].strip() == command

    def test_the_python_version_is_cis(self) -> None:
        """The version the target warns about is the one CI sets up."""
        versions = [
            str(step["with"]["python-version"])
            for step in _steps()
            if str(step.get("uses", "")).startswith("actions/setup-python")
        ]
        assert versions == [_variable("CI_PYTHON")]

    def test_the_fixture_wheels_come_first(self) -> None:
        """CI installs the fixture wheels before testing, and so does the target."""
        names = [step.get("name") for step in _steps()]
        text = TEST_MAKEFILE.read_text(encoding="utf-8")
        assert names.index(FIXTURE_STEP) < names.index(TEST_STEP)
        assert FIXTURE_SCRIPT in _step(FIXTURE_STEP)["run"]
        assert FIXTURE_SCRIPT in text
        assert re.search(r"^test-ci: fixtures\b", text, re.MULTILINE)
