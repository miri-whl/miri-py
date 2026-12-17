"""The gated tools write only what their plan showed, and only with its token (M4).

Each case drives the server through the SDK's in-process client on a
fresh project. A refusal must leave the project byte for byte as it was:
the point of the token is that nothing happens unless the person saw the
plan and agreed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import pytest

from tests.integration.test_json_contract import write_project
from tests.support.wheels import build_sample_wheel

pytest.importorskip("mcp")

from tests.support.mcp_client import document  # noqa: E402

pytestmark = [pytest.mark.integration]

REFUSED: Final[str] = "CONFIRMATION_REQUIRED"
PROJECT: Final[str] = "proj"
EXAMPLE: Final[str] = '''"""Say hi once."""

from mypkg import hi

print(hi())
'''


def _snapshot(root: Path) -> dict[str, bytes]:
    """Every file under a folder and its bytes.

    Args:
        root: The folder.

    Returns:
        Relative path to content.
    """
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder holding the contract project, served as `miri serve` would.

    Args:
        tmp_path: pytest's per-test folder.
        monkeypatch: Moves into the folder, as `miri serve` does.

    Returns:
        The served folder.
    """
    project = write_project(tmp_path)
    # Generation needs an example to draw usage patterns from.
    examples = project / "src" / "mypkg" / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(EXAMPLE)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _plan(root: Path, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call a plan tool and check it returned a token.

    Args:
        root: The served folder.
        tool: The plan tool.
        arguments: Its arguments.

    Returns:
        The plan document.
    """
    planned = document(root, tool, arguments)
    assert planned["ok"] is True, planned
    assert planned["confirm"]
    return planned


class TestNothingWithoutAToken:
    """A gated tool called first writes nothing and names its plan tool."""

    @pytest.mark.parametrize(
        ("tool", "arguments"),
        [
            ("init", {"path": PROJECT}),
            ("generate", {"path": PROJECT}),
            ("build", {"path": PROJECT}),
        ],
    )
    def test_the_call_is_refused_untouched(
        self, served: Path, tool: str, arguments: dict[str, Any]
    ) -> None:
        """An empty token is the commonest mistake."""
        before = _snapshot(served)
        body = document(served, tool, {**arguments, "confirm": ""})
        assert body["error"]["code"] == REFUSED
        assert f"plan_{tool}" in body["error"]["message"]
        assert _snapshot(served) == before

    def test_score_execute_runs_nothing_without_one(self, served: Path) -> None:
        """No example runs and no checks start."""
        wheel = build_sample_wheel(served)
        body = document(
            served, "score_execute", {"wheel": wheel.name, "confirm": "nope"}
        )
        assert body["error"]["code"] == REFUSED


class TestPlanThenRun:
    """With the plan's token, the run does what the plan said, once."""

    def test_init_writes_what_its_plan_listed(self, served: Path) -> None:
        """The run's payload is the plan it executed."""
        planned = _plan(served, "plan_init", {"path": PROJECT})
        ran = document(served, "init", {"path": PROJECT, "confirm": planned["confirm"]})
        assert ran["ok"] is True, ran
        assert ran["planned"] == planned["planned"]
        assert (served / PROJECT / "src" / "mypkg" / "_miri.py").is_file()

    def test_a_token_starts_one_run(self, served: Path) -> None:
        """A client that retries the call does not write twice."""
        planned = _plan(served, "plan_generate", {"path": PROJECT})
        arguments = {"path": PROJECT, "confirm": planned["confirm"]}
        first = document(served, "generate", arguments)
        assert first["ok"] is True, first
        second = document(served, "generate", arguments)
        assert second["error"]["code"] == REFUSED
        assert "already started a run" in second["error"]["message"]

    def test_other_arguments_are_refused(self, served: Path) -> None:
        """A token for a run without --force does not open one with it."""
        planned = _plan(served, "plan_init", {"path": PROJECT})
        before = _snapshot(served)
        body = document(
            served,
            "init",
            {"path": PROJECT, "force": True, "confirm": planned["confirm"]},
        )
        assert "other arguments" in body["error"]["message"]
        assert _snapshot(served) == before

    def test_a_project_that_changed_since_the_plan_is_refused(
        self, served: Path
    ) -> None:
        """A file appeared that the plan would have created: the run is not the plan."""
        planned = _plan(served, "plan_init", {"path": PROJECT})
        reference = served / PROJECT / "src" / "mypkg" / "docs" / "api_reference.md"
        reference.parent.mkdir(parents=True)
        reference.write_text("# written after the plan\n")
        before = _snapshot(served)

        body = document(
            served, "init", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert "changed since the plan" in body["error"]["message"]
        assert _snapshot(served) == before


@pytest.mark.slow
class TestScoreExecute:
    """Running a wheel's code, once the person agreed."""

    def test_the_plan_names_the_package_and_the_run_executes(
        self, served: Path
    ) -> None:
        """The report says execution ran, which a static score never does."""
        wheel = build_sample_wheel(served)
        planned = _plan(served, "plan_score_execute", {"wheel": wheel.name})
        assert planned["package"]
        report = document(
            served,
            "score_execute",
            {"wheel": wheel.name, "confirm": planned["confirm"]},
        )
        assert report["run"]["execution"] is True
