"""The panel after a build speaks only for a build that passed.

It read "Success!" and "Publish to PyPI" above the list of MUST checks a
wheel had just failed under `--verify`. It also named the wheel whose file
name sorts last, so a build of 0.10.0 beside 0.9.0 said to publish 0.9.0.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Final

import pytest
from click.testing import CliRunner

from miri_py.app.cli import miri
from tests.unit.cli.test_build_leaves_older_wheels import _write_wheel

BUILT: Final[str] = "0.10.0"
#: Older than the build, and after it in name order.
OLDER: Final[str] = "0.9.0"


@pytest.fixture
def output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An output folder holding an older wheel, and a backend that adds one.

    Args:
        tmp_path: Holds the project.
        monkeypatch: Stands in for the build backend.

    Returns:
        The output folder.
    """
    folder = tmp_path / "dist"
    _write_wheel(folder, OLDER)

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
        _write_wheel(folder, BUILT)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("miri_py.features.build.service.subprocess.run", backend)
    return folder


def _build(output: Path, *flags: str) -> tuple[int, str]:
    """Build, and read what a person sees with its wrapping undone.

    Args:
        output: The output folder, inside the project.
        *flags: More flags for the command.

    Returns:
        The exit code, and the text without spaces or panel borders.
    """
    arguments = ["build", "--no-generate-metadata", "--project-path"]
    result = CliRunner().invoke(miri, [*arguments, str(output.parent), *flags])
    return result.exit_code, "".join(result.output.replace("│", "").split())


@pytest.mark.unit
class TestTheNextStepsPanel:
    """What to do next depends on how the build ended."""

    def test_a_failed_gate_claims_no_success(self, output: Path) -> None:
        """The files are still listed, and nothing says to publish them.

        Args:
            output: The output folder.
        """
        exit_code, text = _build(output, "--verify")
        assert exit_code == 1
        assert "Verificationfailed" in text
        assert f"demo-{BUILT}-py3-none-any.whl" in text
        assert "Success!" not in text
        assert "twineupload" not in text

    def test_a_passing_build_names_the_wheel_it_built(self, output: Path) -> None:
        """Each command in the panel is about this run's wheel.

        Args:
            output: The output folder.
        """
        exit_code, text = _build(output)
        assert exit_code == 0
        assert "Success!" in text
        folder = "".join(str(output).split())
        assert f"twineupload{folder}/demo-{BUILT}-py3-none-any.whl" in text
        assert f"twineupload{folder}/demo-{OLDER}" not in text
