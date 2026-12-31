"""Which wheels a build run treats as its own."""

import os
from pathlib import Path

import pytest

from miri_py.features.build.service import wheels_this_run_built
from miri_py.features.build.service.artifacts import WheelsOnDisk


@pytest.mark.unit
class TestWheelsThisRunBuilt:
    """The dist-info enhancement runs on exactly these wheels."""

    def test_a_new_wheel_is_this_run_s(self, tmp_path: Path) -> None:
        """A path that was not there before is obviously new."""
        before = WheelsOnDisk.of(tmp_path)
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"wheel")
        assert wheels_this_run_built(before) == [wheel]

    def test_a_folder_the_build_creates_held_nothing(self, tmp_path: Path) -> None:
        """A first build has no output folder yet."""
        output = tmp_path / "dist"
        before = WheelsOnDisk.of(output)
        output.mkdir()
        wheel = output / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"wheel")
        assert wheels_this_run_built(before) == [wheel]

    def test_an_overwritten_wheel_is_this_run_s(self, tmp_path: Path) -> None:
        """A rebuild of the same version writes the same filename.

        This is the regression: the wheel was counted as pre-existing,
        the enhancement looped over an empty list while reporting
        success, and the shipped wheel had no AGENT_EXAMPLES.json — a
        MUST check, so it scored NON-CONFORMING.
        """
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"old")
        before = WheelsOnDisk.of(tmp_path)
        wheel.write_bytes(b"rebuilt")
        assert wheels_this_run_built(before) == [wheel]

    def test_a_coarse_clock_does_not_hide_a_rebuild(self, tmp_path: Path) -> None:
        """Other bytes under the same timestamp are still a rebuild."""
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"old")
        stamp = wheel.stat().st_mtime_ns
        before = WheelsOnDisk.of(tmp_path)
        wheel.write_bytes(b"new")
        os.utime(wheel, ns=(stamp, stamp))
        assert wheels_this_run_built(before) == [wheel]

    def test_a_reproducible_rebuild_is_this_run_s(self, tmp_path: Path) -> None:
        """The same bytes written again carry a later time."""
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"same")
        os.utime(wheel, ns=(0, 0))
        before = WheelsOnDisk.of(tmp_path)
        wheel.write_bytes(b"same")
        assert wheels_this_run_built(before) == [wheel]

    def test_an_untouched_wheel_is_not_this_run_s(self, tmp_path: Path) -> None:
        """An earlier artifact is left alone, however recent it is."""
        (tmp_path / "pkg-0.9-py3-none-any.whl").write_bytes(b"older")
        assert wheels_this_run_built(WheelsOnDisk.of(tmp_path)) == []
