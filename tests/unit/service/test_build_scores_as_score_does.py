"""`miri build --attest` scores a wheel the way `miri score` does.

The build used to run the checks, the report builder and the substance
lens itself. Its copy passed no run record, so a wheel compared against
its previous release carried a receipt claiming none, and it named the
artefact from the filename where `score` reads METADATA. The receipt a
wheel ships could disagree with `miri score` about the same bytes.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from miri_py.features.build.service.models import NoteLevel
from miri_py.features.build.service.steps import StepNotes, attest_wheels
from miri_py.features.score.engine.receipt import RECEIPT_FILENAME
from miri_py.features.score.service.score import score_wheel
from tests.unit.cli.test_score import silver_wheel
from tests.unit.linter.checks.test_implementations import DIST_INFO


def _receipt(wheel: Path) -> dict[str, object]:
    """The receipt a wheel carries.

    Args:
        wheel: The attested wheel.

    Returns:
        The receipt document.
    """
    with zipfile.ZipFile(wheel) as archive:
        return json.loads(archive.read(f"{DIST_INFO}/{RECEIPT_FILENAME}"))


def _wheel_and_prior(tmp_path: Path) -> tuple[Path, Path]:
    """A wheel and a previous release of it, in separate folders.

    Args:
        tmp_path: Where to build them.

    Returns:
        The wheel, then its previous release.
    """
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    prior = silver_wheel(tmp_path / "old")
    wheel = silver_wheel(tmp_path / "new")
    return wheel, prior


@pytest.mark.unit
class TestTheReceiptAgreesWithScore:
    """The receipt records the run `miri score` makes on the same wheel."""

    def test_a_compared_wheel_says_it_was_compared(self, tmp_path: Path) -> None:
        """The build's own copy wrote `previous_releases: 0` here."""
        wheel, prior = _wheel_and_prior(tmp_path)

        attest_wheels([wheel], StepNotes(), previous_releases=(prior,))

        assert _receipt(wheel)["run"]["previous_releases"] == 1  # type: ignore[index]

    def test_the_result_is_the_score_result(self, tmp_path: Path) -> None:
        """Conformance, grade and failures match a `score` run before attesting."""
        wheel, prior = _wheel_and_prior(tmp_path)
        # Its own filename, since MIRI-PY-002 reads it.
        (tmp_path / "copy").mkdir()
        unattested = Path(shutil.copy(wheel, tmp_path / "copy" / wheel.name))
        scored = score_wheel(unattested, previous_releases=(prior,)).report

        attest_wheels([wheel], StepNotes(), previous_releases=(prior,))

        result = _receipt(wheel)["result"]
        assert result["conformance"] == scored.scores.conformance  # type: ignore[index]
        assert result["grade"] == scored.scores.grade  # type: ignore[index]
        assert result["must_failures"] == list(scored.must_failures)  # type: ignore[index]

    def test_the_same_version_warning_reaches_the_build(self, tmp_path: Path) -> None:
        """A previous release at this version is said once, as a warning."""
        wheel, prior = _wheel_and_prior(tmp_path)
        notes = StepNotes()

        attest_wheels([wheel], notes, previous_releases=(prior,), attest=False)

        warnings = [note for note in notes.notes if note.level is NoteLevel.WARNING]
        assert len(warnings) == 1
