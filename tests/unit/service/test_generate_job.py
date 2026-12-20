"""`generate` runs the plan it showed, and says exactly what a failure left.

The command planned with one generator and ran with another, re-planning
inside, and after a failure it guessed which documents were written from
file modification times. The job holds one generator and executes the
plan it made, so its results name each document.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_framework.cli.output import ErrorCode
from miri_py.core.service import ServiceError
from miri_py.features.generate.engine.generator import MetadataGenerator, PlannedAction
from miri_py.features.generate.service import GenerateJob

PACKAGE: Final[str] = "mypkg"
SOURCE: Final[str] = '''"""A package with one documented callable."""


def hi() -> int:
    """Say hi.

    Returns:
        One.
    """
    return 1
'''

EXAMPLE: Final[str] = '''"""Say hi once."""

from mypkg import hi

print(hi())
'''


def _project(root: Path) -> Path:
    """A minimal package to generate metadata for.

    Args:
        root: The folder to build it in.

    Returns:
        The project root.
    """
    package = root / "src" / PACKAGE
    package.mkdir(parents=True)
    (package / "__init__.py").write_text(SOURCE)
    examples = package / "examples"
    examples.mkdir()
    (examples / "quickstart.py").write_text(EXAMPLE)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "mypkg"\nversion = "0.1.0"\n'
    )
    return root


@pytest.mark.unit
class TestPreparing:
    """The checks that refuse a run refuse its plan."""

    def test_a_folder_with_no_package_cannot_be_planned(self, tmp_path: Path) -> None:
        """Reported as the command's own failure code."""
        with pytest.raises(ServiceError) as raised:
            GenerateJob.prepare(tmp_path)
        assert raised.value.code is ErrorCode.GENERATION_FAILED

    def test_a_moved_version_is_a_conflict(self, tmp_path: Path) -> None:
        """The metadata on disk records another version than the caller's."""
        project = _project(tmp_path)
        GenerateJob.prepare(project).run()
        with pytest.raises(ServiceError) as raised:
            GenerateJob.prepare(project, expected_version="9.9.9")
        assert raised.value.code is ErrorCode.CONFLICT


@pytest.mark.unit
class TestPlanAndRun:
    """The run executes the plan it was given."""

    def test_a_plan_writes_nothing(self, tmp_path: Path) -> None:
        """No metadata folder appears from a dry run."""
        project = _project(tmp_path)
        payload = GenerateJob.prepare(project).plan()
        assert payload.dry_run is True
        assert payload.written == []
        assert not (project / "src" / PACKAGE / "agent-metadata").exists()

    def test_the_run_writes_every_planned_document(self, tmp_path: Path) -> None:
        """Each planned document is named as written, and is on disk.

        An update counts: the package `__init__.py` is planned as one.
        """
        job = GenerateJob.prepare(_project(tmp_path))
        payload = job.run()
        planned = {
            e.name for e in job.plan_entries if e.action is not PlannedAction.REMOVE
        }
        assert set(payload.written) == planned
        for entry in job.plan_entries:
            assert Path(entry.path).is_file()

    def test_the_run_executes_the_prepared_plan_not_a_fresh_one(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A plan made after preparing would be a plan nobody was shown."""
        job = GenerateJob.prepare(_project(tmp_path))

        def refuse(*args: object, **kwargs: object) -> None:
            """Fail if the generator plans again.

            Args:
                *args: Ignored.
                **kwargs: Ignored.

            Raises:
                AssertionError: Always.
            """
            raise AssertionError("the run re-planned")

        monkeypatch.setattr(MetadataGenerator, "plan_metadata", refuse)
        assert job.run().written


@pytest.mark.unit
class TestAFailedRun:
    """A failure names exactly the documents written and the ones that failed."""

    def test_the_details_come_from_the_run_not_from_file_times(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """One writer fails; the rest are reported as written."""
        job = GenerateJob.prepare(_project(tmp_path))

        def broken(self: MetadataGenerator) -> None:
            """Fail the way a writer would.

            Args:
                self: The generator.

            Raises:
                OSError: Always.
            """
            raise OSError("disk full")

        monkeypatch.setattr(MetadataGenerator, "generate_lifecycle", broken)
        with pytest.raises(ServiceError) as raised:
            job.run()
        details = raised.value.details
        assert details is not None
        assert details["failed"] == ["lifecycle.json"]
        assert "sdk-manifest.json" in json.dumps(details["written"])
