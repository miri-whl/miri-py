"""A build changes the wheels it made, and no other wheel in the folder.

The guides tell a maintainer to keep the previous release in `dist/`, so
`--verify` can compare with it. A wheel counted as this run's when it was
modified up to two seconds before the build, so a copy made just before
was opened, given a receipt and written back: a published artifact whose
digest no longer matched.
"""

from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.build import BuildJob

DIST_INFO: Final[str] = "demo-{version}.dist-info"
OLDER: Final[str] = "0.1.0"
NEWER: Final[str] = "0.2.0"


def _write_wheel(folder: Path, version: str) -> Path:
    """A small wheel that a receipt can be written into.

    Args:
        folder: Where to put it.
        version: The release it is.

    Returns:
        The wheel.
    """
    folder.mkdir(parents=True, exist_ok=True)
    wheel = folder / f"demo-{version}-py3-none-any.whl"
    dist_info = DIST_INFO.format(version=version)
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("demo/__init__.py", '"""Greets people."""\n')
        archive.writestr(
            f"{dist_info}/METADATA",
            f"Metadata-Version: 2.1\nName: demo\nVersion: {version}\n",
        )
        archive.writestr(
            f"{dist_info}/WHEEL",
            "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        archive.writestr(f"{dist_info}/RECORD", "")
    return wheel


@pytest.mark.unit
class TestABuildLeavesOlderWheelsAlone:
    """Both steps that write into a wheel get only the new one."""

    def test_a_wheel_copied_in_just_before_keeps_its_bytes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The older release is byte for byte what it was.

        Args:
            tmp_path: Holds the project.
            monkeypatch: Stands in for the build backend.
        """
        output = tmp_path / "dist"
        older = _write_wheel(output, OLDER)
        published = older.read_bytes()

        def backend(
            command: list[str], **_options: object
        ) -> subprocess.CompletedProcess[str]:
            """Write the new wheel, as `python -m build` would.

            Args:
                command: The backend command.
                **_options: How it would have been started.

            Returns:
                A finished process that succeeded.
            """
            _write_wheel(output, NEWER)
            return subprocess.CompletedProcess(command, 0, "", "")

        monkeypatch.setattr("miri_py.features.build.service.subprocess.run", backend)
        job = BuildJob.prepare(
            project_path=tmp_path,
            output_dir=output,
            generate_metadata=False,
            attest=True,
        )
        run = job.run()

        assert [wheel.name for wheel in run.wheels] == [
            f"demo-{NEWER}-py3-none-any.whl"
        ]
        assert older.read_bytes() == published
