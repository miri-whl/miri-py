"""A score report says which bytes it judged, and how it judged them.

A version string does not identify a file: a wheel rebuilt from the same
version is a different artifact, and a report naming only `1.0.0` cannot
be matched back to what was scored. lint-report-v1 names `artifact.sha256`
and `artifact.filename` for this (0.10.0). The report also says that no
model decided anything, and how long the run took, under `linter`, where
the draft proposal puts them until the standard names them (step B1,
decision D9 in `docs/project/shared-layout/plan.md`).
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Final

import jsonschema
import pytest

from miri_py.features.score.engine import get_registry
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.report import build_lint_report
from miri_py.features.score.engine.runner import LinterCapabilities, run_checks
from miri_py.features.score.service.score import ScoreRun, score_wheel
from tests.unit.cli.test_score import REPORT_SCHEMA, silver_wheel
from tests.unit.linter.checks.test_implementations import build_wheel

#: Where a copy of the scored wheel goes, under another name.
RENAMED: Final[str] = "renamed"
#: A wheel file name that no file carries.
ABSENT_WHEEL: Final[str] = "absent-1.0.0-py3-none-any.whl"


def _digest(path: Path) -> str:
    """The SHA-256 of a file's bytes, computed here rather than by miri.

    Args:
        path: The file.

    Returns:
        Lowercase hex.
    """
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One fixed wheel file, scored more than once.

    Args:
        tmp_path_factory: pytest's session-wide temporary folders.

    Returns:
        The wheel.
    """
    return silver_wheel(tmp_path_factory.mktemp("judged"))


@pytest.fixture(scope="module")
def twice(wheel: Path) -> tuple[ScoreRun, ScoreRun]:
    """The same wheel scored by two separate runs.

    Args:
        wheel: The wheel.

    Returns:
        Both runs, in order.
    """
    return score_wheel(wheel), score_wheel(wheel)


@pytest.mark.unit
class TestTheReportNamesTheBytes:
    """`artifact.sha256` and `artifact.filename` pin the scored file."""

    def test_the_digest_is_the_files_own(
        self, wheel: Path, twice: tuple[ScoreRun, ScoreRun]
    ) -> None:
        """The digest is SHA-256 of the file's bytes, not of its contents.

        Args:
            wheel: The scored wheel.
            twice: Two runs on it.
        """
        assert twice[0].report.artifact.sha256 == _digest(wheel)

    def test_two_reports_on_the_same_bytes_carry_the_same_digest(
        self, twice: tuple[ScoreRun, ScoreRun]
    ) -> None:
        """Run twice on one file, the report names one artifact.

        Args:
            twice: Two runs on one wheel.
        """
        first, second = twice

        assert first.report.artifact.sha256
        assert first.report.artifact.sha256 == second.report.artifact.sha256

    def test_a_different_wheel_carries_a_different_digest(
        self, tmp_path: Path, twice: tuple[ScoreRun, ScoreRun]
    ) -> None:
        """Another wheel's report cannot be mistaken for this one's.

        Args:
            tmp_path: Where to build the other wheel.
            twice: Two runs on the first wheel.
        """
        other = score_wheel(build_wheel(tmp_path)).report.artifact

        assert other.sha256
        assert other.sha256 != twice[0].report.artifact.sha256

    def test_the_filename_is_the_files_own(
        self, wheel: Path, twice: tuple[ScoreRun, ScoreRun]
    ) -> None:
        """The name a person recognizes rides beside the digest.

        Args:
            wheel: The scored wheel.
            twice: Two runs on it.
        """
        assert twice[0].report.artifact.filename == wheel.name

    def test_a_renamed_copy_keeps_its_digest_and_changes_its_name(
        self, wheel: Path, tmp_path: Path
    ) -> None:
        """The digest follows the bytes; the name follows the file.

        Args:
            wheel: The scored wheel.
            tmp_path: Where to put the copy.
        """
        copy = tmp_path / RENAMED / wheel.name.replace("1.0.0", "1.0.1")
        copy.parent.mkdir()
        shutil.copyfile(wheel, copy)

        artifact = WheelContext(copy).report_artifact()

        assert artifact.sha256 == _digest(wheel)
        assert artifact.filename == copy.name

    def test_an_unreadable_wheel_has_no_digest(self, tmp_path: Path) -> None:
        """A file that cannot be read yields no digest rather than an error.

        Args:
            tmp_path: A folder without the wheel.
        """
        assert WheelContext(tmp_path / ABSENT_WHEEL).sha256 is None


@pytest.mark.unit
class TestTheReportSaysHowItJudged:
    """`linter.uses_model` and `linter.elapsed_ms` describe the run."""

    def test_the_report_declares_that_no_model_ran(
        self, twice: tuple[ScoreRun, ScoreRun]
    ) -> None:
        """False is declared, not left out: an omission says nothing.

        Args:
            twice: Two runs on one wheel.
        """
        document = twice[0].report.as_document()
        linter = twice[0].report.linter

        assert linter.uses_model is False
        assert "uses_model" in linter.as_document()
        jsonschema.validate(document, REPORT_SCHEMA)

    def test_the_run_is_timed(self, twice: tuple[ScoreRun, ScoreRun]) -> None:
        """Each scoring run records its own whole milliseconds.

        Args:
            twice: Two runs on one wheel.
        """
        for run in twice:
            elapsed = run.report.linter.elapsed_ms
            assert elapsed is not None
            assert elapsed >= 0

    def test_an_untimed_report_leaves_the_time_out(self, wheel: Path) -> None:
        """The builder alone has no run to time, so it omits the field.

        Args:
            wheel: The scored wheel.
        """
        registry = get_registry()
        outcomes = run_checks(wheel, registry, LinterCapabilities())

        linter = build_lint_report(outcomes, registry, wheel.name, "0").linter

        assert linter.elapsed_ms is None
        assert "elapsed_ms" not in linter.as_document()
        assert linter.uses_model is False
