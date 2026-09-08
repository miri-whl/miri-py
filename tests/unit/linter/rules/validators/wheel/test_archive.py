"""The archive value object, and the duplication it replaced.

Twenty-two of twenty-six structural checks opened the wheel themselves:
try / ZipFile / namelist / re-derive `.dist-info/` / except BadZipFile.
That preamble is three levels of nesting before a check begins, which is
why the methods reached depth 11 — the nesting was never the checks.

Nine of them re-found `.dist-info/` by scanning for a suffix and five
re-parsed RECORD by hand, with different notions of a malformed row. Each
was a place to disagree.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from miri_py.linter.rules.validators.wheel.archive import (
    RECORD_NAME,
    WheelArchive,
)


def _wheel(path: Path, members: dict[str, str]) -> Path:
    """Write a wheel with the given members.

    Args:
        path: Where to write it.
        members: Archive name to contents.

    Returns:
        The path.
    """
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return path


class TestUnreadableIsAValueNotAnException:
    """The 22 duplicated try/except blocks, replaced by one flag."""

    @pytest.mark.unit
    def test_a_corrupt_wheel_yields_an_unreadable_archive(self, tmp_path: Path) -> None:
        broken = tmp_path / "broken.whl"
        broken.write_bytes(b"not a zip")

        archive = WheelArchive.read(broken)

        assert archive.readable is False
        assert archive.names == ()

    @pytest.mark.unit
    def test_a_missing_wheel_does_not_raise(self, tmp_path: Path) -> None:
        """Callers branch on a value rather than repeating a try."""
        archive = WheelArchive.read(tmp_path / "absent.whl")

        assert archive.readable is False


class TestLocatingDistInfo:
    """Nine checks re-derived this; one place to be wrong beats nine."""

    @pytest.mark.unit
    def test_the_directory_is_found_by_its_declared_entry(self, tmp_path: Path) -> None:
        wheel = _wheel(
            tmp_path / "w.whl",
            {"pkg/__init__.py": "", "p-1.dist-info/": "", "p-1.dist-info/RECORD": ""},
        )

        assert WheelArchive.read(wheel).dist_info_dir() == "p-1.dist-info/"

    @pytest.mark.unit
    def test_every_dist_info_is_reported_not_just_the_first(
        self, tmp_path: Path
    ) -> None:
        """More than one is itself a defect, so the count must survive.

        Returning only the first would make the duplicate invisible to
        the check whose whole job is to notice it.
        """
        wheel = _wheel(tmp_path / "w.whl", {"a-1.dist-info/": "", "b-2.dist-info/": ""})

        assert len(WheelArchive.read(wheel).dist_info_dirs()) == 2

    @pytest.mark.unit
    def test_no_dist_info_yields_empty_not_an_error(self, tmp_path: Path) -> None:
        wheel = _wheel(tmp_path / "w.whl", {"pkg/__init__.py": ""})
        archive = WheelArchive.read(wheel)

        assert archive.dist_info_dir() == ""
        assert archive.dist_info_file(RECORD_NAME) == ""


class TestRecordParsing:
    """Five checks parsed RECORD by hand and disagreed about malformed."""

    @pytest.mark.unit
    def test_rows_carry_their_line_number(self, tmp_path: Path) -> None:
        """Reports cite the line, so blank lines must not shift it."""
        wheel = _wheel(
            tmp_path / "w.whl",
            {
                "p-1.dist-info/": "",
                "p-1.dist-info/RECORD": "a.py,sha256=X,1\n\nb.py,sha256=Y,2\n",
            },
        )

        rows = WheelArchive.read(wheel).record_rows()

        assert [r.line_number for r in rows] == [1, 3]

    @pytest.mark.unit
    def test_a_short_row_is_malformed_not_silently_padded(self, tmp_path: Path) -> None:
        """A row is path,hash,size. Fewer fields is the finding."""
        wheel = _wheel(
            tmp_path / "w.whl",
            {"p-1.dist-info/": "", "p-1.dist-info/RECORD": "just-a-path\n"},
        )

        row = WheelArchive.read(wheel).record_rows()[0]

        assert row.malformed is True
        assert row.path == "just-a-path"
        assert row.checksum == ""

    @pytest.mark.unit
    def test_the_record_row_for_record_itself_is_recognised(
        self, tmp_path: Path
    ) -> None:
        """RECORD cannot contain its own hash, so both fields stay empty."""
        wheel = _wheel(
            tmp_path / "w.whl",
            {
                "p-1.dist-info/": "",
                "p-1.dist-info/RECORD": "p-1.dist-info/RECORD,,\na.py,sha256=X,1\n",
            },
        )

        rows = WheelArchive.read(wheel).record_rows()

        assert rows[0].is_the_record_itself is True
        assert rows[1].is_the_record_itself is False

    @pytest.mark.unit
    def test_a_non_sha256_checksum_is_visible(self, tmp_path: Path) -> None:
        wheel = _wheel(
            tmp_path / "w.whl",
            {"p-1.dist-info/": "", "p-1.dist-info/RECORD": "a.py,md5=X,1\n"},
        )

        assert WheelArchive.read(wheel).record_rows()[0].has_sha256 is False

    @pytest.mark.unit
    def test_an_absent_record_yields_no_rows(self, tmp_path: Path) -> None:
        """Distinct from an empty one — ask `has` for that."""
        wheel = _wheel(tmp_path / "w.whl", {"p-1.dist-info/": ""})
        archive = WheelArchive.read(wheel)

        assert archive.record_rows() == ()
        assert archive.has(archive.dist_info_file(RECORD_NAME)) is False
