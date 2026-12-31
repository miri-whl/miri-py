"""A build says so when its wheel carries no agent metadata.

The documents are generated in the source tree, and the build backend
decides whether they reach the wheel. With setuptools and no package-data
setting they do not: the build printed "Success!", exited 0, and the wheel
scored as if nothing had been generated.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from miri_py.features.build import NoteLevel
from miri_py.features.build.service.steps import StepNotes, warn_without_metadata
from tests.unit.cli.test_build_leaves_older_wheels import _write_wheel


def _add(wheel: Path, member: str) -> Path:
    """Put one more file into a wheel.

    Args:
        wheel: The wheel.
        member: The file's name in the archive.

    Returns:
        The wheel.
    """
    with zipfile.ZipFile(wheel, "a") as archive:
        archive.writestr(member, "{}")
    return wheel


@pytest.mark.unit
class TestAWheelWithoutMetadataIsNamed:
    """The warning asks what the score asks: can a consumer open them?"""

    def test_a_wheel_without_the_folder_is_named(self, tmp_path: Path) -> None:
        """The warning names the wheel, and the package to declare.

        Args:
            tmp_path: Holds the wheel.
        """
        wheel = _write_wheel(tmp_path, "0.1.0")
        notes = StepNotes()
        warn_without_metadata([wheel], notes)
        (note,) = notes.notes
        assert note.level is NoteLevel.WARNING
        assert wheel.name in note.text
        assert "agent-metadata/" in note.text

    def test_metadata_outside_the_package_does_not_count(self, tmp_path: Path) -> None:
        """Documents the `.data` scheme installs elsewhere cannot be found.

        Args:
            tmp_path: Holds the wheel.
        """
        wheel = _add(
            _write_wheel(tmp_path, "0.1.0"),
            "demo-0.1.0.data/data/agent-metadata/sdk-manifest.json",
        )
        notes = StepNotes()
        warn_without_metadata([wheel], notes)
        assert len(notes.notes) == 1

    def test_a_wheel_that_ships_it_is_not_named(self, tmp_path: Path) -> None:
        """A complete wheel builds without the warning.

        Args:
            tmp_path: Holds the wheel.
        """
        wheel = _add(
            _write_wheel(tmp_path, "0.1.0"), "demo/agent-metadata/sdk-manifest.json"
        )
        notes = StepNotes()
        warn_without_metadata([wheel], notes)
        assert notes.notes == []
