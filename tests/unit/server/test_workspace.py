"""The server serves one folder, and a tool reaches nothing outside it."""

from __future__ import annotations

from pathlib import Path

import miri_standard_checks
import pytest

import miri_py
from miri_framework.cli.output import ErrorCode
from miri_py.app.mcp import Workspace, WorkspaceSource
from miri_py.core.mcp.workspace import PROJECT_DIR_VARIABLE, Protected
from miri_py.core.service import ServiceError

USAGE_EXIT = 2


@pytest.mark.unit
class TestChoosingTheFolder:
    """-C, then CLAUDE_PROJECT_DIR, then the current folder."""

    def test_the_option_wins(self, tmp_path: Path) -> None:
        """`-C` beats the environment."""
        named, other = tmp_path / "named", tmp_path / "other"
        named.mkdir()
        other.mkdir()
        chosen = Workspace.choose(named, {PROJECT_DIR_VARIABLE: str(other)}, tmp_path)
        assert chosen == Workspace(named.resolve(), WorkspaceSource.OPTION)

    def test_the_environment_comes_next(self, tmp_path: Path) -> None:
        """A plugin-started server lands in Claude Code's project."""
        chosen = Workspace.choose(
            None, {PROJECT_DIR_VARIABLE: str(tmp_path)}, Path("/")
        )
        assert chosen == Workspace(tmp_path.resolve(), WorkspaceSource.ENVIRONMENT)

    def test_an_empty_variable_is_unset(self, tmp_path: Path) -> None:
        """A shell treats an empty variable as absent, and so does this."""
        chosen = Workspace.choose(None, {PROJECT_DIR_VARIABLE: ""}, tmp_path)
        assert chosen.source is WorkspaceSource.CURRENT

    def test_the_current_folder_is_last(self, tmp_path: Path) -> None:
        """With nothing named, the server serves where it was started."""
        chosen = Workspace.choose(None, {}, tmp_path)
        assert chosen == Workspace(tmp_path.resolve(), WorkspaceSource.CURRENT)

    def test_a_file_is_refused(self, tmp_path: Path) -> None:
        """A folder is served, never a file; the refusal says where it came from."""
        stray = tmp_path / "pyproject.toml"
        stray.write_text("")
        with pytest.raises(ServiceError) as raised:
            Workspace.choose(None, {PROJECT_DIR_VARIABLE: str(stray)}, tmp_path)
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert raised.value.exit_code == USAGE_EXIT
        assert PROJECT_DIR_VARIABLE in raised.value.message


@pytest.mark.unit
class TestPathsInside:
    """A path resolves against the project and may not leave it."""

    def test_a_relative_path_resolves_against_the_project(self, tmp_path: Path) -> None:
        """The tool hands the service an absolute path."""
        (tmp_path / "dist").mkdir()
        workspace = Workspace(tmp_path.resolve())
        assert workspace.path("dist", "wheel") == (tmp_path / "dist").resolve()

    def test_dot_dot_is_refused(self, tmp_path: Path) -> None:
        """Climbing out is refused before anything is read, naming the field."""
        project = tmp_path / "proj"
        project.mkdir()
        with pytest.raises(ServiceError) as raised:
            Workspace(project.resolve()).path("..", "path")
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert raised.value.details == {"field": "path"}

    def test_a_link_out_is_refused(self, tmp_path: Path) -> None:
        """A symbolic link is followed before the check, not after."""
        project, outside = tmp_path / "proj", tmp_path / "secrets"
        project.mkdir()
        outside.mkdir()
        (project / "door").symlink_to(outside)
        with pytest.raises(ServiceError) as raised:
            Workspace(project.resolve()).path("door", "path")
        assert raised.value.code is ErrorCode.USAGE_ERROR

    def test_an_absolute_path_outside_is_refused(self, tmp_path: Path) -> None:
        """Naming the path in full does not get round the check."""
        project = tmp_path / "proj"
        project.mkdir()
        with pytest.raises(ServiceError):
            Workspace(project.resolve()).path(str(tmp_path), "path")

    def test_a_missing_path_is_an_invalid_package_path(self, tmp_path: Path) -> None:
        """The code a command gives a path that is not there."""
        with pytest.raises(ServiceError) as raised:
            Workspace(tmp_path.resolve()).path("nope.whl", "wheel")
        assert raised.value.code is ErrorCode.INVALID_PACKAGE_PATH

    def test_a_missing_path_may_be_allowed(self, tmp_path: Path) -> None:
        """`score --compare-to` warns about a missing report; the tool does too."""
        workspace = Workspace(tmp_path.resolve())
        found = workspace.path("old.json", "compare_to", must_exist=False)
        assert found == tmp_path.resolve() / "old.json"

    def test_a_dangling_link_out_is_refused_for_a_new_path(
        self, tmp_path: Path
    ) -> None:
        """An output folder that is a link to nothing yet still leads out."""
        project = tmp_path / "proj"
        project.mkdir()
        (project / "dist").symlink_to(tmp_path / "not-yet")
        with pytest.raises(ServiceError) as raised:
            Workspace(project.resolve()).path("dist", "output_dir", must_exist=False)
        assert raised.value.code is ErrorCode.USAGE_ERROR


@pytest.mark.unit
class TestNamingPathsBack:
    """A plan names what a run reads as an agent would name it."""

    def test_paths_are_relative_with_slashes(self, tmp_path: Path) -> None:
        """The project is `.`; a nested file keeps `/` on every platform.

        Args:
            tmp_path: pytest's per-test folder, standing in for the project.
        """
        workspace = Workspace(tmp_path.resolve())
        wheel = workspace.root / "dist" / "a.whl"
        assert workspace.relative([workspace.root, wheel]) == [".", "dist/a.whl"]

    def test_each_path_is_named_once_in_the_order_given(self, tmp_path: Path) -> None:
        """A release listed twice is read once.

        Args:
            tmp_path: pytest's per-test folder, standing in for the project.
        """
        workspace = Workspace(tmp_path.resolve())
        a, b = workspace.root / "b", workspace.root / "a"
        assert workspace.relative([a, b, a]) == ["b", "a"]


def _project_with_a_door(tmp_path: Path) -> tuple[Workspace, Path]:
    """A project whose `agent-metadata` folder is a link out of it.

    Args:
        tmp_path: pytest's per-test folder.

    Returns:
        The workspace, and the folder the link leads to.
    """
    project, outside = tmp_path / "proj", tmp_path / "elsewhere"
    project.mkdir()
    outside.mkdir()
    (project / "agent-metadata").symlink_to(outside)
    return Workspace(project.resolve()), outside


@pytest.mark.unit
class TestWritesInside:
    """A plan may not write where a link leads out of the project."""

    def test_a_file_under_a_folder_link_is_refused(self, tmp_path: Path) -> None:
        """The run would write through the link; the plan showed a path inside."""
        workspace, _ = _project_with_a_door(tmp_path)
        target = workspace.root / "agent-metadata" / "sdk-manifest.json"
        with pytest.raises(ServiceError) as raised:
            workspace.refuse_writes_outside([str(target)])
        assert raised.value.code is ErrorCode.USAGE_ERROR
        assert raised.value.details == {"outside": [str(target)]}
        assert "nothing was written" in raised.value.message

    def test_every_path_that_leads_out_is_named(self, tmp_path: Path) -> None:
        """The details list them all; the message names the first."""
        workspace, _ = _project_with_a_door(tmp_path)
        paths = [
            str(workspace.root / "pyproject.toml"),
            "agent-metadata/a.json",
            "agent-metadata/b.json",
        ]
        with pytest.raises(ServiceError) as raised:
            workspace.refuse_writes_outside(paths)
        assert raised.value.details == {"outside": paths[1:]}

    def test_a_dangling_file_link_is_followed(self, tmp_path: Path) -> None:
        """A link to a file that does not exist yet is where the write lands."""
        project = tmp_path / "proj"
        project.mkdir()
        (project / "_miri.py").symlink_to(tmp_path / "planted.py")
        with pytest.raises(ServiceError):
            Workspace(project.resolve()).refuse_writes_outside(["_miri.py"])

    def test_a_link_that_stays_inside_is_fine(self, tmp_path: Path) -> None:
        """Only leaving the project is refused, not links as such."""
        project = tmp_path / "proj"
        (project / "real").mkdir(parents=True)
        (project / "alias").symlink_to(project / "real")
        Workspace(project.resolve()).refuse_writes_outside(["alias/x.json", "y.txt"])


@pytest.mark.unit
class TestNothingIntoTheJudge:
    """A plan may not write into what decides a score, or into an install."""

    def test_the_projects_own_files_are_fine(self, tmp_path: Path) -> None:
        """Metadata, a package init and a dist folder are the project's."""
        Workspace(tmp_path.resolve()).refuse_writes_into_judge(
            ["agent-metadata", "src/pkg/__init__.py", "dist/pkg.whl"]
        )

    def test_a_virtual_environment_is_refused(self, tmp_path: Path) -> None:
        """The project's `.venv` holds the installed judge; its name is not what counts."""
        venv = tmp_path / "env-anything"
        venv.mkdir()
        (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
        with pytest.raises(ServiceError) as raised:
            Workspace(tmp_path.resolve()).refuse_writes_into_judge(
                ["ok.json", "env-anything/bin/tool"]
            )
        assert raised.value.code is ErrorCode.VALIDATION
        assert Protected.ENVIRONMENT in raised.value.message
        assert raised.value.details == {"protected": ["env-anything/bin/tool"]}

    def test_a_package_folder_by_name_is_refused(self, tmp_path: Path) -> None:
        """Another interpreter's site-packages is still an install."""
        with pytest.raises(ServiceError) as raised:
            Workspace(tmp_path.resolve()).refuse_writes_into_judge(
                ["lib/python3.9/site-packages/x/rules.yaml"]
            )
        assert Protected.INSTALLED in raised.value.message

    def test_a_link_into_an_environment_is_followed(self, tmp_path: Path) -> None:
        """A harmless name that leads into the environment is refused."""
        venv = tmp_path / ".venv"
        (venv / "lib").mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text("")
        (tmp_path / "out").symlink_to(venv / "lib", target_is_directory=True)
        with pytest.raises(ServiceError) as raised:
            Workspace(tmp_path.resolve()).refuse_writes_into_judge(["out/x.json"])
        assert Protected.ENVIRONMENT in raised.value.message

    @pytest.mark.parametrize(
        "judged",
        [
            "features/score/engine/policy/rules/python-wheel/rule.yaml",
            "features/score/engine/implementations/x.py",
            "schemas/lint-report-v1.json",
            "miri.yaml",
        ],
    )
    def test_the_judge_is_refused_wherever_it_lies(self, judged: str) -> None:
        """miri's rules, scoring code, schemas and wiring, by absolute path."""
        product = Path(miri_py.__file__).parent.resolve()
        with pytest.raises(ServiceError) as raised:
            Workspace(product).refuse_writes_into_judge([str(product / judged)])
        assert Protected.JUDGE in raised.value.message

    def test_the_standards_checks_are_refused(self) -> None:
        """The check definitions decide a score as much as the rules do."""
        checks = Path(miri_standard_checks.__file__).parent.resolve()
        with pytest.raises(ServiceError) as raised:
            Workspace(checks).refuse_writes_into_judge(["checks/python/x.yaml"])
        assert Protected.JUDGE in raised.value.message

    def test_miris_own_metadata_is_not_the_judge(self) -> None:
        """Serving itself, miri may regenerate its own agent-metadata."""
        product = Path(miri_py.__file__).parent.resolve()
        Workspace(product).refuse_writes_into_judge(["agent-metadata/x.json"])
