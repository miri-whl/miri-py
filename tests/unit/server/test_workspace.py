"""The server serves one folder, and a tool reaches nothing outside it."""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.app.mcp import Workspace, WorkspaceSource
from miri_py.core.mcp.workspace import PROJECT_DIR_VARIABLE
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
