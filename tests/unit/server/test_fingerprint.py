"""A fingerprint moves with what a run reads, and with nothing else.

A confirm token binds it, so a fingerprint that missed an edit would let
a run act on contents nobody saw, and one that moved for no reason would
refuse a run the person agreed to. A linked file counts as where it
points, so the fingerprint never reads outside the folders it was given.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miri_py.core.mcp.fingerprint import SKIPPED_DIRECTORIES, fingerprint


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A small project tree.

    Args:
        tmp_path: pytest's per-test folder.

    Returns:
        The project folder.
    """
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'pkg'\n")
    (root / "src" / "pkg" / "__init__.py").write_text("VALUE = 1\n")
    return root


@pytest.mark.unit
class TestItMovesWithTheContents:
    """Every change a run would see changes the fingerprint."""

    def test_the_same_tree_gives_the_same_fingerprint(self, project: Path) -> None:
        """Taken twice with nothing changed: one plan, one run, accepted."""
        assert fingerprint([project]) == fingerprint([project])

    def test_an_edit_that_keeps_the_size(self, project: Path) -> None:
        """The swap the plan cannot see: same names, same length, other bytes."""
        before = fingerprint([project])
        (project / "src" / "pkg" / "__init__.py").write_text("VALUE = 2\n")
        assert fingerprint([project]) != before

    def test_an_added_file(self, project: Path) -> None:
        """A new module is a new input."""
        before = fingerprint([project])
        (project / "src" / "pkg" / "extra.py").write_text("")
        assert fingerprint([project]) != before

    def test_a_renamed_file(self, project: Path) -> None:
        """The same bytes under another name are another tree."""
        before = fingerprint([project])
        module = project / "src" / "pkg" / "__init__.py"
        module.rename(module.with_name("other.py"))
        assert fingerprint([project]) != before

    def test_a_single_file(self, tmp_path: Path) -> None:
        """A wheel is fingerprinted by its bytes."""
        wheel = tmp_path / "pkg-1.0-py3-none-any.whl"
        wheel.write_bytes(b"one")
        before = fingerprint([wheel])
        wheel.write_bytes(b"two")
        assert fingerprint([wheel]) != before

    def test_a_missing_path_is_stable(self, tmp_path: Path) -> None:
        """An earlier report that is not there yet fingerprints the same each time."""
        missing = tmp_path / "report.json"
        assert fingerprint([missing]) == fingerprint([missing])
        missing.write_text("{}")
        assert fingerprint([missing]) != fingerprint([tmp_path / "absent.json"])


@pytest.mark.unit
class TestItIgnoresWhatNoRunReads:
    """Version control, virtualenvs and caches are not inputs."""

    @pytest.mark.parametrize("folder", sorted(SKIPPED_DIRECTORIES))
    def test_a_change_in_a_skipped_folder(self, project: Path, folder: str) -> None:
        """A commit, a cache write or an install between plan and run is not refused."""
        before = fingerprint([project])
        (project / folder).mkdir()
        (project / folder / "state").write_text("changed")
        assert fingerprint([project]) == before


@pytest.mark.unit
class TestALinkCountsAsWhereItPoints:
    """Nothing outside the given folders is read."""

    def test_the_target_s_bytes_are_not_read(
        self, project: Path, tmp_path: Path
    ) -> None:
        """Editing a file outside the project, through a link, is not an input."""
        outside = tmp_path / "outside.txt"
        outside.write_text("one")
        (project / "link.txt").symlink_to(outside)
        before = fingerprint([project])
        outside.write_text("two")
        assert fingerprint([project]) == before

    def test_pointing_the_link_elsewhere_is(
        self, project: Path, tmp_path: Path
    ) -> None:
        """Retargeting a link changes what a run would follow."""
        first, second = tmp_path / "a.txt", tmp_path / "b.txt"
        first.write_text("")
        second.write_text("")
        link = project / "link.txt"
        link.symlink_to(first)
        before = fingerprint([project])
        link.unlink()
        link.symlink_to(second)
        assert fingerprint([project]) != before

    def test_a_linked_folder_is_not_walked(self, project: Path, tmp_path: Path) -> None:
        """A folder linked in counts as its target's path, not its files."""
        outside = tmp_path / "elsewhere"
        outside.mkdir()
        (project / "linked").symlink_to(outside, target_is_directory=True)
        before = fingerprint([project])
        (outside / "new.py").write_text("")
        assert fingerprint([project]) == before
