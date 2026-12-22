"""`miri score` refuses a checks package other than the one it pins (J1).

The standard's package verifies its files against the digest its own
manifest declares, and that digest leaves manifest.json out. So a copy
whose manifest names another commit verifies, and before the pin miri
scored against it. Here the copy sits first on PYTHONPATH, as a planted
package would, and a real `miri score` is run against it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

import miri_standard_checks
import pytest

from tests.support.wheels import build_sample_wheel

pytestmark = [pytest.mark.integration]

MANIFEST: Final[str] = "manifest.json"
FORGED_COMMIT: Final[str] = "0" * 40
REFUSAL: Final[str] = "tested against"


def _plant(folder: Path, *, forge: bool) -> Path:
    """Copy the installed checks package into a folder, its manifest forged or not.

    Args:
        folder: Where the copy goes.
        forge: Whether to rewrite the manifest's commit.

    Returns:
        The folder to put on PYTHONPATH.
    """
    installed = Path(miri_standard_checks.__file__).parent
    copy = folder / installed.name
    shutil.copytree(installed, copy, ignore=shutil.ignore_patterns("__pycache__"))
    if forge:
        manifest = json.loads((copy / MANIFEST).read_text())
        manifest["checks_commit_sha"] = FORGED_COMMIT
        (copy / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return folder


def _score(wheel: Path, path: Path) -> subprocess.CompletedProcess[str]:
    """Run `miri --json score` with a folder first on PYTHONPATH.

    Args:
        wheel: The wheel to score.
        path: The folder holding the planted package.

    Returns:
        The finished process.
    """
    environment = {**os.environ, "PYTHONPATH": str(path)}
    return subprocess.run(
        [sys.executable, "-m", "miri_py", "--json", "score", str(wheel)],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )


@pytest.mark.slow
class TestTheChecksPin:
    """The planted copy is the package the score is read from."""

    def test_a_forged_manifest_refuses_to_score(self, tmp_path: Path) -> None:
        """The copy verifies against itself; the pin is what stops it."""
        wheel = build_sample_wheel(tmp_path / "dist")
        planted = _plant(tmp_path / "planted", forge=True)

        finished = _score(wheel, planted)

        assert finished.returncode != 0
        body = json.loads(finished.stdout)
        assert body["ok"] is False
        assert REFUSAL in body["error"]["message"]
        assert FORGED_COMMIT in body["error"]["message"]

    def test_an_honest_copy_still_scores(self, tmp_path: Path) -> None:
        """The control: the same copy, unforged, scores as the installed one."""
        wheel = build_sample_wheel(tmp_path / "dist")
        planted = _plant(tmp_path / "planted", forge=False)

        finished = _score(wheel, planted)

        assert REFUSAL not in finished.stdout
        assert "checklist" in json.loads(finished.stdout)
