"""Which wheels a build run treats as its own."""

import os
import time
from pathlib import Path

import pytest

from miri_py.features.build.service import BuildPlan, wheels_this_run_built

ONE_HOUR_SECONDS = 3600


def _plan(output_dir: Path, existing: list[Path]) -> BuildPlan:
    """A plan that saw `existing` in the output directory beforehand."""
    return BuildPlan(
        output_dir=str(output_dir),
        existing_artifacts=sorted(str(path) for path in existing),
    )


@pytest.mark.unit
class TestWheelsThisRunBuilt:
    """The dist-info enhancement runs on exactly these wheels."""

    def test_a_new_wheel_is_this_run_s(self, tmp_path: Path):
        """A path that was not there before is obviously new."""
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"wheel")
        built = wheels_this_run_built(_plan(tmp_path, []), tmp_path, time.time())
        assert built == [wheel]

    def test_an_overwritten_wheel_is_this_run_s(self, tmp_path: Path):
        """A rebuild of the same version writes the same filename.

        This is the regression: the wheel was counted as pre-existing,
        the enhancement looped over an empty list while reporting
        success, and the shipped wheel had no AGENT_EXAMPLES.json — a
        MUST check, so it scored NON-CONFORMING.
        """
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"old")
        plan = _plan(tmp_path, [wheel])

        started_at = time.time()
        wheel.write_bytes(b"rebuilt")

        assert wheels_this_run_built(plan, tmp_path, started_at) == [wheel]

    def test_an_untouched_wheel_is_not_this_run_s(self, tmp_path: Path):
        """An earlier build's artifact is left alone."""
        wheel = tmp_path / "pkg-0.9-py3-none-any.whl"
        wheel.write_bytes(b"older")
        stale = time.time() - ONE_HOUR_SECONDS
        os.utime(wheel, (stale, stale))

        built = wheels_this_run_built(_plan(tmp_path, [wheel]), tmp_path, time.time())
        assert built == []
