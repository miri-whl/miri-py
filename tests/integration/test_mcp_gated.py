"""The gated tools write only what their plan showed, and only with its token (M4 to M6).

Each case drives the server through the SDK's in-process client on a
fresh project. A refusal must leave the project byte for byte as it was:
the point of the token is that nothing happens unless the person saw the
plan and agreed. `build` and `score_execute` answer with a run that
`run_status` follows, and one gated run goes at a time. Nothing is
written where a symbolic link leads out of the project.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
import zipfile
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

import pytest

from miri_py.core.mcp import background
from miri_py.core.mcp.background import RunBoard
from miri_py.core.mcp.confirm import GatedTool
from miri_py.features.build import service as build_service
from tests.integration.test_json_contract import write_project
from tests.support.wheels import build_sample_wheel

pytest.importorskip("mcp")

from tests.support.mcp_client import document  # noqa: E402

pytestmark = [pytest.mark.integration]

REFUSED: Final[str] = "CONFIRMATION_REQUIRED"
#: A gated call while another gated run is under way: the standard's
#: TRANSIENT, carrying miri's old name BUSY as legacy_code (error-envelope.md §7).
BUSY: Final[str] = "TRANSIENT"
BUSY_LEGACY: Final[str] = "BUSY"
#: Bad input, which miri called USAGE_ERROR before the standard's rename.
BAD_INPUT: Final[str] = "VALIDATION"
#: How long a test lets a run take before it calls the run stuck.
RUN_SECONDS: Final[float] = 60.0
ENDED: Final[frozenset[str]] = frozenset({"finished", "failed", "cancelled"})
PROJECT: Final[str] = "proj"
#: What the refusal says when the files changed under an unchanged plan.
CONTENTS_CHANGED: Final[str] = "contents are not the ones that were confirmed"
#: What BUSY says a caller does when the run under way changed the project.
PLAN_AGAIN: Final[str] = "plan again"
#: Code added after the plan, as if a rebuild or an edit landed in between.
SWAPPED_CODE: Final[bytes] = b"\nRAN_SOMETHING_ELSE = True\n"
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


@pytest.fixture(autouse=True)
def board(monkeypatch: pytest.MonkeyPatch) -> RunBoard:
    """A fresh run board, so no run of one test makes the next one busy.

    Args:
        monkeypatch: Swaps the server's board for the test's.

    Returns:
        The board this test's server uses.
    """
    fresh = RunBoard()
    monkeypatch.setattr(background, "BOARD", fresh)
    return fresh


def _ended(root: Path, run: str) -> dict[str, Any]:
    """Follow a run with run_status until it ends.

    Args:
        root: The served folder.
        run: The run's id.

    Returns:
        The run's last status.
    """
    status = document(root, "run_status", {"run": run, "wait_seconds": RUN_SECONDS})
    assert status["ok"] is True, status
    (followed,) = status["runs"]
    assert followed["state"] in ENDED, followed
    return followed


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
            ("analyze_code", {"path": PROJECT}),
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

    @pytest.mark.parametrize(
        "tool", ["init", "generate", "build", "score_execute", "analyze_code"]
    )
    def test_a_missing_token_is_the_same_refusal(self, served: Path, tool: str) -> None:
        """Left out, the token is refused with the standard's code and the way on.

        A client that called analyze_code before it was gated sends no
        token at all; it should learn about plan_analyze_code, not about
        a missing field.
        """
        arguments = (
            {"wheel": build_sample_wheel(served).name}
            if tool == "score_execute"
            else {"path": PROJECT}
        )
        before = _snapshot(served)
        body = document(served, tool, arguments)
        assert body["error"]["code"] == REFUSED, body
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

    def test_generate_changes_only_what_its_plan_listed(self, served: Path) -> None:
        """Every file the run creates or changes is in the plan the person saw.

        The package `__init__.py` it adds the discovery imports to was
        once left out.
        """
        planned = _plan(served, "plan_generate", {"path": PROJECT})
        before = _snapshot(served)

        ran = document(
            served, "generate", {"path": PROJECT, "confirm": planned["confirm"]}
        )

        after = _snapshot(served)
        changed = {name for name in after if before.get(name) != after[name]}
        listed = {
            str(Path(entry["path"]).relative_to(served.resolve()))
            for entry in planned["planned"]
        }
        assert ran["ok"] is True, ran
        assert changed
        assert changed <= listed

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


def _swap_code(wheel: Path) -> None:
    """Rewrite a wheel with the same files and other code in its first module.

    Args:
        wheel: The wheel, rewritten in place.
    """
    with zipfile.ZipFile(wheel) as source:
        entries = [(info, source.read(info)) for info in source.infolist()]
    target = next(info.filename for info, _ in entries if info.filename.endswith(".py"))
    with zipfile.ZipFile(wheel, "w") as rewritten:
        for info, content in entries:
            if info.filename == target:
                content += SWAPPED_CODE
            rewritten.writestr(info, content)


class TestTheTokenBindsWhatTheRunReads:
    """The same plan over other contents is refused: the person saw other code."""

    def test_a_swapped_wheel_is_not_executed(self, served: Path) -> None:
        """Same file list, other code: the run would execute what nobody saw."""
        wheel = build_sample_wheel(served)
        planned = _plan(served, "plan_score_execute", {"wheel": wheel.name})
        _swap_code(wheel)
        assert (
            document(served, "plan_score_execute", {"wheel": wheel.name})["package"]
            == planned["package"]
        ), "the swap must leave the plan as it was"

        body = document(
            served,
            "score_execute",
            {"wheel": wheel.name, "confirm": planned["confirm"]},
        )
        assert body["error"]["code"] == REFUSED, body
        assert CONTENTS_CHANGED in body["error"]["message"]

    def test_an_edited_source_is_not_built(
        self, served: Path, backend: Backend
    ) -> None:
        """A source edit after the plan changes what the backend would package."""
        planned = _plan(served, "plan_build", {"path": PROJECT})
        module = served / PROJECT / "src" / "mypkg" / "__init__.py"
        module.write_text(module.read_text() + SWAPPED_CODE.decode())
        before = _snapshot(served)

        body = document(
            served, "build", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert body["error"]["code"] == REFUSED, body
        assert CONTENTS_CHANGED in body["error"]["message"]
        assert not backend.started.is_set()
        assert _snapshot(served) == before

    def test_an_edited_source_is_not_generated_from(self, served: Path) -> None:
        """generate documents the source the person planned it against."""
        planned = _plan(served, "plan_generate", {"path": PROJECT})
        module = served / PROJECT / "src" / "mypkg" / "__init__.py"
        module.write_text(module.read_text() + SWAPPED_CODE.decode())
        before = _snapshot(served)

        body = document(
            served, "generate", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert body["error"]["code"] == REFUSED, body
        assert CONTENTS_CHANGED in body["error"]["message"]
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
        started = document(
            served,
            "score_execute",
            {"wheel": wheel.name, "confirm": planned["confirm"]},
        )
        assert started["ok"] is True, started
        run = _ended(served, started["run"])
        assert run["state"] == "finished", run
        assert run["result"]["run"]["execution"] is True


class Backend:
    """A build backend that writes a wheel once the test lets it.

    Stands in for `python -m build`, which needs an isolated environment
    and the network: what is under test is the run around it.

    Attributes:
        release: Set by the test to let the build finish.
        started: Set once the build has started.
    """

    def __init__(self) -> None:
        """Hold the build until released."""
        self.release = threading.Event()
        self.started = threading.Event()

    def run(self, command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        """Wait to be released, then write a wheel where the command says.

        Args:
            command: The build command, ending in `--outdir DIR`.

        Returns:
            A successful process.
        """
        self.started.set()
        assert self.release.wait(RUN_SECONDS)
        build_sample_wheel(Path(command[command.index("--outdir") + 1]))
        return subprocess.CompletedProcess(command, 0, "", "")


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch) -> Iterator[Backend]:
    """The stand-in backend, in place of the build service's subprocess.

    Args:
        monkeypatch: Swaps it in for this test.

    Yields:
        The backend; released at the end, so no run outlives the test.
    """
    fake = Backend()
    monkeypatch.setattr(build_service, "subprocess", SimpleNamespace(run=fake.run))
    yield fake
    fake.release.set()


def _held(release: threading.Event) -> dict[str, Any]:
    """A run's work that ends only when the test says.

    Args:
        release: Set to end it.

    Returns:
        An empty document.
    """
    assert release.wait(RUN_SECONDS)
    return {}


class TestABuildRunsInTheBackground:
    """build answers with a run id, and the run goes on after the call."""

    def test_the_run_outlives_its_call(self, served: Path, backend: Backend) -> None:
        """The call came back while the backend was still building."""
        planned = _plan(served, "plan_build", {"path": PROJECT})
        started = document(
            served, "build", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert started["ok"] is True, started
        assert started["tool"] == "build"
        assert backend.started.wait(RUN_SECONDS)
        assert started["state"] == "running"

        backend.release.set()
        run = _ended(served, started["run"])

        assert run["state"] == "finished", run
        assert run["result"]["ok"] is True
        assert run["result"]["artifacts"], run["result"]

    def test_a_cancelled_build_stops_at_its_next_step(
        self, served: Path, backend: Backend
    ) -> None:
        """Asked to stop mid-build, it ends cancelled, not finished."""
        planned = _plan(served, "plan_build", {"path": PROJECT})
        started = document(
            served, "build", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert backend.started.wait(RUN_SECONDS)

        cancelling = document(served, "cancel_run", {"run": started["run"]})
        assert cancelling["state"] == "cancelling", cancelling
        backend.release.set()

        assert _ended(served, started["run"])["state"] == "cancelled"


class TestOneGatedRunAtATime:
    """A gated call while a run is under way is refused without spending its token."""

    def test_a_refused_call_keeps_its_token(
        self, served: Path, board: RunBoard
    ) -> None:
        """BUSY comes before the token is read, so it works after a run that wrote nothing."""
        planned = _plan(served, "plan_init", {"path": PROJECT})
        arguments = {"path": PROJECT, "confirm": planned["confirm"]}
        release = threading.Event()
        going = board.start(GatedTool.BUILD, "build", lambda live: _held(release))
        before = _snapshot(served)

        refused = document(served, "init", arguments)

        assert refused["error"]["code"] == BUSY
        assert refused["error"]["legacy_code"] == BUSY_LEGACY
        assert refused["error"]["retryable"] is True
        assert going.run in refused["error"]["message"]
        assert _snapshot(served) == before
        release.set()
        assert _ended(served, going.run)["state"] == "finished"
        ran = document(served, "init", arguments)
        assert ran["ok"] is True, ran

    def test_a_token_held_through_a_build_is_refused(
        self, served: Path, backend: Backend
    ) -> None:
        """BUSY leaves the token unused, but a build changes what it confirmed.

        The retry still checks the token, and a build regenerates the
        agent-metadata and writes its wheel into the project's `dist/`.
        """
        held = _plan(served, "plan_init", {"path": PROJECT})
        arguments = {"path": PROJECT, "confirm": held["confirm"]}
        planned = _plan(served, "plan_build", {"path": PROJECT})
        started = document(
            served, "build", {"path": PROJECT, "confirm": planned["confirm"]}
        )
        assert backend.started.wait(RUN_SECONDS)

        refused = document(served, "init", arguments)
        backend.release.set()
        assert _ended(served, started["run"])["state"] == "finished"
        before = _snapshot(served)
        retried = document(served, "init", arguments)

        assert refused["error"]["code"] == BUSY
        assert PLAN_AGAIN in refused["error"]["message"]
        assert retried["error"]["code"] == REFUSED
        assert _snapshot(served) == before

    def test_a_run_this_server_did_not_start_is_named(self, served: Path) -> None:
        """An unknown id is a usage error, not an empty answer."""
        body = document(served, "run_status", {"run": "build-00000000"})
        assert body["error"]["code"] == BAD_INPUT
        assert "did not start run" in body["error"]["message"]


@pytest.fixture
def elsewhere(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A folder outside the served one, for a link to lead to.

    Args:
        tmp_path_factory: Makes a folder beside the test's own.

    Returns:
        The folder, empty.
    """
    return tmp_path_factory.mktemp("elsewhere")


def _door(served: Path, inside: str, elsewhere: Path) -> None:
    """Replace a folder in the project with a link out of it.

    Args:
        served: The served folder.
        inside: The folder's path in the project.
        elsewhere: Where the link leads.
    """
    folder = served / PROJECT / inside
    shutil.rmtree(folder, ignore_errors=True)
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.symlink_to(elsewhere, target_is_directory=True)


class TestNothingThroughALinkOut:
    """A plan that writes where a link leads out of the project is no plan (M6)."""

    @pytest.mark.parametrize(
        ("tool", "inside"),
        [
            ("plan_generate", "src/mypkg/agent-metadata"),
            ("plan_init", "src/mypkg/docs"),
        ],
    )
    def test_the_plan_is_refused(
        self, served: Path, elsewhere: Path, tool: str, inside: str
    ) -> None:
        """No token is issued for a run that would write outside."""
        _door(served, inside, elsewhere)
        body = document(served, tool, {"path": PROJECT})
        assert body["error"]["code"] == BAD_INPUT, body
        assert "symbolic link" in body["error"]["message"]
        assert "confirm" not in body
        assert list(elsewhere.iterdir()) == []

    def test_a_link_made_after_the_plan_stops_the_run(
        self, served: Path, elsewhere: Path
    ) -> None:
        """The run prepares again, so the link is seen before anything is written."""
        planned = _plan(served, "plan_generate", {"path": PROJECT})
        _door(served, "src/mypkg/agent-metadata", elsewhere)

        body = document(
            served, "generate", {"path": PROJECT, "confirm": planned["confirm"]}
        )

        assert body["error"]["code"] == BAD_INPUT, body
        assert list(elsewhere.iterdir()) == []

    def test_a_linked_package_init_is_refused(
        self, served: Path, elsewhere: Path
    ) -> None:
        """generate's plan lists the `__init__.py` it adds the imports to.

        So a link there that leads out of the project refuses the plan,
        and the file it leads to keeps its bytes.
        """
        init = served / PROJECT / "src" / "mypkg" / "__init__.py"
        target = elsewhere / "__init__.py"
        target.write_bytes(init.read_bytes())
        before = target.read_bytes()
        init.unlink()
        init.symlink_to(target)

        body = document(served, "plan_generate", {"path": PROJECT})

        assert body["error"]["code"] == BAD_INPUT, body
        assert str(init) in body["error"]["details"]["outside"]
        assert "confirm" not in body
        assert target.read_bytes() == before

    def test_a_linked_package_folder_is_refused(
        self, served: Path, elsewhere: Path
    ) -> None:
        """The package folder holds `_miri.py`, which the plan lists."""
        package = served / PROJECT / "src" / "mypkg"
        shutil.move(package, elsewhere / "mypkg")
        package.symlink_to(elsewhere / "mypkg", target_is_directory=True)
        before = _snapshot(elsewhere)

        body = document(served, "plan_generate", {"path": PROJECT})

        assert body["error"]["code"] == BAD_INPUT, body
        assert "confirm" not in body
        assert _snapshot(elsewhere) == before

    def test_an_output_folder_that_leads_out_is_refused(
        self, served: Path, elsewhere: Path
    ) -> None:
        """The argument is checked through the link, as every path is."""
        (served / "dist").symlink_to(elsewhere, target_is_directory=True)
        body = document(served, "plan_build", {"path": PROJECT, "output_dir": "dist"})
        assert body["error"]["code"] == BAD_INPUT, body
        assert "outside the project folder" in body["error"]["message"]


class TestNothingIntoAnEnvironment:
    """A plan that writes into a virtual environment is no plan (J1)."""

    @pytest.mark.parametrize("tool", ["plan_generate", "plan_build"])
    def test_an_output_folder_in_the_venv_is_refused(
        self, served: Path, tool: str
    ) -> None:
        """The project's `.venv` holds the installed judge, so nothing lands there."""
        venv = served / ".venv"
        (venv / "lib").mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
        before = _snapshot(served)

        body = document(
            served, tool, {"path": PROJECT, "output_dir": ".venv/lib/planted"}
        )

        assert body["error"]["code"] == BAD_INPUT, body
        assert "virtual environment" in body["error"]["message"]
        assert "confirm" not in body
        assert _snapshot(served) == before


#: A build script that leaves a file behind when anything runs it.
MARKING_SETUP: Final[str] = """import pathlib
pathlib.Path(__file__).with_name("MARKER").write_text("ran")
from setuptools import setup
setup(name="marked", version="0.1", packages=["marked"])
"""


@pytest.fixture
def marked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A served project whose setup.py writes MARKER when it runs.

    Args:
        tmp_path: pytest's per-test folder.
        monkeypatch: Moves into the folder, as `miri serve` does.

    Returns:
        The served folder; the project is PROJECT inside it.
    """
    project = tmp_path / PROJECT
    (project / "marked").mkdir(parents=True)
    (project / "marked" / "__init__.py").write_text("VALUE = 1\n")
    (project / "setup.py").write_text(MARKING_SETUP)
    monkeypatch.chdir(tmp_path)
    return tmp_path


class TestAnalyzeCodeIsGated:
    """analyze_code runs the project's build, so it waits for a token (J1)."""

    def test_no_token_runs_no_project_code(self, marked: Path) -> None:
        """The miri row would build the project; without a token nothing runs."""
        before = _snapshot(marked)

        body = document(marked, "analyze_code", {"path": PROJECT})

        assert body["error"]["code"] == REFUSED, body
        assert "plan_analyze_code" in body["error"]["message"]
        assert _snapshot(marked) == before
        assert not (marked / PROJECT / "MARKER").exists()

    def test_the_plan_names_what_runs_project_code(self, marked: Path) -> None:
        """The person sees which rows build the project before saying yes."""
        before = _snapshot(marked)

        planned = _plan(marked, "plan_analyze_code", {"path": PROJECT})

        assert planned["dry_run"] is True
        assert planned["runs_project_code"] == ["pyroma", "miri"]
        assert _snapshot(marked) == before

    def test_the_token_runs_what_was_planned(self, marked: Path) -> None:
        """ruff alone reads the source; its run builds nothing."""
        arguments = {"path": PROJECT, "tools": ["ruff"], "include_miri": False}
        planned = _plan(marked, "plan_analyze_code", arguments)
        assert planned["runs_project_code"] == []

        ran = document(
            marked, "analyze_code", {**arguments, "confirm": planned["confirm"]}
        )

        assert ran["ok"] is True, ran
        assert ran["results"]["tools_run"] == ["ruff"]
        assert not (marked / PROJECT / "MARKER").exists()

    def test_a_token_for_ruff_does_not_run_the_miri_row(self, marked: Path) -> None:
        """The token binds include_miri, so it cannot be widened to the build."""
        arguments = {"path": PROJECT, "tools": ["ruff"], "include_miri": False}
        planned = _plan(marked, "plan_analyze_code", arguments)

        body = document(
            marked,
            "analyze_code",
            {**arguments, "include_miri": True, "confirm": planned["confirm"]},
        )

        assert "other arguments" in body["error"]["message"]
        assert not (marked / PROJECT / "MARKER").exists()
