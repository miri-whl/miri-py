"""A plan names what its run reads, and the token is bound to exactly that (MCP Conformance §6.2).

Each plan tool's result carries `reads`: the paths, relative to the
project, whose contents the confirm token is bound to. A linter judging
MIRI-MCP-010 reads the list from the plan, changes one of those files,
and requires the run to be refused; these tests do the same, from the
refusal side, so no gated run starts. Before standard 0.11.0's rule no
plan carried `reads`, so every test here fails on that code.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
from pydantic import BaseModel, ConfigDict

from miri_framework.json_types import JsonObject
from miri_py.core.mcp import background
from miri_py.core.mcp.background import RunBoard
from tests.integration.test_json_contract import write_project
from tests.support.wheels import build_sample_wheel

pytest.importorskip("mcp")

from tests.support.mcp_client import document  # noqa: E402

pytestmark = [pytest.mark.integration]

PROJECT: Final[str] = "proj"
REFUSED: Final[str] = "CONFIRMATION_REQUIRED"
#: What the refusal says when a file the plan read has changed.
CONTENTS_CHANGED: Final[str] = "contents are not the ones that were confirmed"
EARLIER_REPORT: Final[str] = "reports/earlier.json"
RELEASES: Final[str] = "releases"
EXAMPLE: Final[str] = '''"""Say hi once."""

from mypkg import hi

print(hi())
'''


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder holding the contract project and a wheel, served as `miri serve` would.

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
    build_sample_wheel(tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def board(monkeypatch: pytest.MonkeyPatch) -> RunBoard:
    """A fresh run board, so no run of another test makes this one busy.

    Args:
        monkeypatch: Swaps the server's board for the test's.

    Returns:
        The board this test's server uses.
    """
    fresh = RunBoard()
    monkeypatch.setattr(background, "BOARD", fresh)
    return fresh


class Plan(BaseModel):
    """The slice of a plan tool's result these tests read.

    Attributes:
        ok: Whether the plan was made.
        confirm: The token for the gated tool.
        reads: What the run reads, relative to the project.
    """

    model_config = ConfigDict(frozen=True)

    ok: bool
    confirm: str
    reads: list[str]


class Error(BaseModel):
    """The slice of an error these tests read.

    Attributes:
        code: The machine code.
        message: What went wrong.
    """

    model_config = ConfigDict(frozen=True)

    code: str
    message: str


class Refusal(BaseModel):
    """The slice of a gated tool's refusal these tests read.

    Attributes:
        error: Why the call was refused.
    """

    model_config = ConfigDict(frozen=True)

    error: Error


def _wheel(served: Path) -> str:
    """The sample wheel's path in the served folder.

    Args:
        served: The served folder.

    Returns:
        Its name, which is its path relative to the folder.
    """
    (wheel,) = served.glob("*.whl")
    return wheel.name


def _plan(served: Path, tool: str, arguments: JsonObject) -> Plan:
    """Call a plan tool and check it returned a token.

    Args:
        served: The served folder.
        tool: The plan tool.
        arguments: Its arguments.

    Returns:
        The plan document.
    """
    body = document(served, tool, arguments)
    assert body["ok"] is True, body
    planned = Plan.model_validate(body)
    assert planned.confirm
    return planned


def _refusal(served: Path, tool: str, arguments: JsonObject) -> Refusal:
    """Call a gated tool that should refuse.

    Args:
        served: The served folder.
        tool: The gated tool.
        arguments: Its arguments, the token among them.

    Returns:
        The refusal.
    """
    body = document(served, tool, arguments)
    assert body["ok"] is False, body
    return Refusal.model_validate(body)


def _touch_one(served: Path, read: str) -> None:
    """Change one file the plan declared, as a linter would.

    Args:
        served: The served folder.
        read: One entry of the plan's `reads`; a folder stands for every
            file under it, so the first file in it is changed.
    """
    path = served / read
    if path.is_dir():
        path = min(found for found in path.rglob("*") if found.is_file())
    path.write_bytes(path.read_bytes() + b"\n# changed after the plan\n")


class TestEveryPlanSaysWhatItReads:
    """`reads` is always there, relative to the project."""

    def test_init_reads_the_project_folder(self, served: Path) -> None:
        """Its plan depends on what the project already holds.

        Args:
            served: The served folder.
        """
        planned = _plan(served, "plan_init", {"path": PROJECT})
        assert planned.reads == [PROJECT]

    def test_the_project_itself_is_named_with_a_dot(self, served: Path) -> None:
        """A run over the whole served folder reads `.`.

        Args:
            served: The served folder.
        """
        planned = _plan(served / PROJECT, "plan_init", {"path": "."})
        assert planned.reads == ["."]

    def test_build_reads_the_project_and_its_earlier_releases(
        self, served: Path
    ) -> None:
        """A prior wheel the build compares against is an input too.

        Args:
            served: The served folder.
        """
        release = build_sample_wheel(served / RELEASES)
        planned = _plan(
            served,
            "plan_build",
            {"path": PROJECT, "previous_releases": [f"{RELEASES}/{release.name}"]},
        )
        assert planned.reads == [PROJECT, f"{RELEASES}/{release.name}"]

    def test_score_execute_reads_the_wheel_and_the_report_it_compares_to(
        self, served: Path
    ) -> None:
        """The wheel first, then the earlier report, as the run reads them.

        Args:
            served: The served folder.
        """
        report = served / EARLIER_REPORT
        report.parent.mkdir()
        report.write_text("{}")
        wheel = _wheel(served)
        planned = _plan(
            served,
            "plan_score_execute",
            {"wheel": wheel, "compare_to": EARLIER_REPORT},
        )
        assert planned.reads == [wheel, EARLIER_REPORT]

    def test_analyze_code_reads_the_package_folder(self, served: Path) -> None:
        """Every tool it runs reads the folder it was pointed at.

        Args:
            served: The served folder.
        """
        planned = _plan(served, "plan_analyze_code", {"path": PROJECT})
        assert planned.reads == [PROJECT]


class TestTheTokenIsBoundToWhatItSaysItReads:
    """Change one declared file, and the run is refused before it starts."""

    @pytest.mark.parametrize(
        ("plan_tool", "gated_tool", "arguments"),
        [
            ("plan_init", "init", {"path": PROJECT}),
            ("plan_generate", "generate", {"path": PROJECT}),
            ("plan_build", "build", {"path": PROJECT}),
            ("plan_analyze_code", "analyze_code", {"path": PROJECT}),
        ],
    )
    def test_a_project_tool_is_refused(
        self,
        served: Path,
        plan_tool: str,
        gated_tool: str,
        arguments: JsonObject,
    ) -> None:
        """The plan lists the same files; their contents are not the ones confirmed.

        Args:
            served: The served folder.
            plan_tool: The plan tool.
            gated_tool: The tool its token is for.
            arguments: What both are called with.
        """
        planned = _plan(served, plan_tool, arguments)
        _touch_one(served, planned.reads[0])

        refusal = _refusal(
            served, gated_tool, {**arguments, "confirm": planned.confirm}
        )

        assert refusal.error.code == REFUSED, refusal
        assert CONTENTS_CHANGED in refusal.error.message

    def test_score_execute_is_refused(self, served: Path) -> None:
        """A wheel edited after the plan is never executed.

        Args:
            served: The served folder.
        """
        arguments: JsonObject = {"wheel": _wheel(served)}
        planned = _plan(served, "plan_score_execute", arguments)
        _touch_one(served, planned.reads[0])

        refusal = _refusal(
            served, "score_execute", {**arguments, "confirm": planned.confirm}
        )

        assert refusal.error.code == REFUSED, refusal
        assert CONTENTS_CHANGED in refusal.error.message
