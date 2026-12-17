"""`init` plans what it runs, and runs what it planned.

A dry run and a real run share one `InitJob.prepare`, so the checks that
refuse a run refuse its preview too, and the steps a run executes are the
ones the plan names. The plan used to be a separate listing, and it left
out `pyproject.toml` and `_miri.py`, ignored `--force`, and called an
appended import an overwrite.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.cli.output import EXIT_CONFLICT, ErrorCode
from miri_py.features.generate.engine.generation.templates import discovery_marker
from miri_py.features.init.service import (
    DISCOVERY_MODULE,
    PYPROJECT,
    InitAction,
    InitEntryKind,
    InitJob,
)
from miri_py.service.core import ServiceError

PACKAGE: Final[str] = "mypkg"
AUTHORED: Final[str] = "# authored by the user\n"


def _project(root: Path) -> Path:
    """A minimal package for `init` to set up.

    Args:
        root: The folder to build it in.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True)
    (package / "__init__.py").write_text('"""A package."""\n')
    return root


def _actions(job: InitJob) -> dict[str, InitAction]:
    """Each planned path's action, keyed by its path under the project.

    Args:
        job: A prepared job.

    Returns:
        Relative path to action.
    """
    return {
        str(Path(entry.path).relative_to(job.project_path)): entry.action
        for entry in job.plan().planned
    }


def _snapshot(root: Path) -> dict[str, str]:
    """Every file under a folder and its text.

    Args:
        root: The folder.

    Returns:
        Relative path to content.
    """
    return {
        str(path.relative_to(root)): path.read_text()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.mark.unit
class TestRefusals:
    """The checks that refuse a run refuse its plan too."""

    def test_no_package_is_refused(self, tmp_path: Path) -> None:
        """There is nothing to set up, and the plan says so as an error."""
        with pytest.raises(ServiceError) as raised:
            InitJob.prepare(tmp_path)
        assert raised.value.code is ErrorCode.INIT_FAILED

    def test_existing_configuration_needs_force(self, tmp_path: Path) -> None:
        """A dry run no longer promises work the run would decline."""
        project = _project(tmp_path)
        InitJob.prepare(project).run()

        with pytest.raises(ServiceError) as raised:
            InitJob.prepare(project)
        assert "--force" in raised.value.message
        assert InitJob.prepare(project, force=True).plan().planned

    def test_a_moved_metadata_version_is_a_conflict(self, tmp_path: Path) -> None:
        """The opt-in guard refuses before anything is decided."""
        project = _project(tmp_path)
        metadata = project / PACKAGE / "agent-metadata"
        metadata.mkdir()
        (metadata / "lifecycle.json").write_text(
            json.dumps({"identity": {"purl": "pkg:pypi/mypkg@2.0.0"}})
        )
        with pytest.raises(ServiceError) as raised:
            InitJob.prepare(project, expected_version="1.0.0")
        assert raised.value.code is ErrorCode.CONFLICT
        assert raised.value.exit_code == EXIT_CONFLICT


@pytest.mark.unit
class TestThePlanIsComplete:
    """Everything a run touches is in the plan."""

    def test_pyproject_and_the_discovery_module_are_planned(
        self, tmp_path: Path
    ) -> None:
        """Both were written by every run and listed by no preview."""
        actions = _actions(InitJob.prepare(_project(tmp_path)))
        assert actions[PYPROJECT] is InitAction.CREATE
        assert actions[f"{PACKAGE}/{DISCOVERY_MODULE}"] is InitAction.CREATE

    def test_an_existing_init_is_appended_to(self, tmp_path: Path) -> None:
        """The import goes on the end; the author's file is not replaced."""
        actions = _actions(InitJob.prepare(_project(tmp_path)))
        assert actions[f"{PACKAGE}/__init__.py"] is InitAction.APPEND

    def test_a_plan_writes_nothing(self, tmp_path: Path) -> None:
        """Preparing and planning leave the project as it was."""
        project = _project(tmp_path)
        before = _snapshot(project)
        InitJob.prepare(project).plan()
        assert _snapshot(project) == before

    def test_every_path_the_run_writes_was_planned(self, tmp_path: Path) -> None:
        """The run cannot reach beyond the list a token will bind."""
        project = _project(tmp_path)
        before = _snapshot(project)
        job = InitJob.prepare(project)
        planned = {
            str(Path(entry.path).relative_to(project))
            for entry in job.plan().planned
            if entry.kind is InitEntryKind.FILE and entry.action.writes()
        }
        job.run()
        after = _snapshot(project)
        changed = {path for path in after if before.get(path) != after[path]}
        assert changed == planned


@pytest.mark.unit
class TestForce:
    """`--force` decides whether an author's scaffold file survives."""

    def test_without_force_an_authored_file_is_kept(self, tmp_path: Path) -> None:
        """Planned as KEEP, and the run leaves it as it was."""
        project = _project(tmp_path)
        quickstart = project / PACKAGE / "examples" / "quickstart.py"
        quickstart.parent.mkdir()
        quickstart.write_text(AUTHORED)

        job = InitJob.prepare(project)
        assert _actions(job)[f"{PACKAGE}/examples/quickstart.py"] is InitAction.KEEP
        payload = job.run()
        assert quickstart.read_text() == AUTHORED
        assert str(quickstart) in payload.kept()

    def test_with_force_it_is_planned_and_run_as_an_overwrite(
        self, tmp_path: Path
    ) -> None:
        """The plan said overwrite before; now it is only when it will."""
        project = _project(tmp_path)
        quickstart = project / PACKAGE / "examples" / "quickstart.py"
        quickstart.parent.mkdir()
        quickstart.write_text(AUTHORED)

        job = InitJob.prepare(project, force=True)
        assert (
            _actions(job)[f"{PACKAGE}/examples/quickstart.py"] is InitAction.OVERWRITE
        )
        job.run()
        assert quickstart.read_text() != AUTHORED


@pytest.mark.unit
class TestTheRun:
    """A run does what the plan says, once."""

    def test_a_second_run_with_force_adds_no_second_import(
        self, tmp_path: Path
    ) -> None:
        """The appended block is recognised, so the next plan keeps the file."""
        project = _project(tmp_path)
        InitJob.prepare(project).run()
        job = InitJob.prepare(project, force=True)
        assert _actions(job)[f"{PACKAGE}/__init__.py"] is InitAction.KEEP
        job.run()
        text = (project / PACKAGE / "__init__.py").read_text()
        assert text.count(discovery_marker()) == 1

    def test_the_payload_says_it_was_not_a_dry_run(self, tmp_path: Path) -> None:
        """The same plan, marked as work done."""
        job = InitJob.prepare(_project(tmp_path))
        assert job.plan().dry_run is True
        payload = job.run()
        assert payload.dry_run is False
        assert payload.planned == job.plan().planned
