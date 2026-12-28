"""What the layout lens counts as misplaced, and what it says to move."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.substance_scan import (
    LayoutLens,
    fix_texts,
    layout_lens,
)

PACKAGE: Final[str] = "demo"
DIST_INFO: Final[str] = "demo-1.0.0.dist-info"
DATA: Final[str] = "demo-1.0.0.data/data"
CONTENT: Final[str] = "# four"


def _lens(folder: Path, *members: str, examples: int = 0) -> LayoutLens:
    """The lens over a wheel holding one package and the given members.

    Args:
        folder: Where to write the wheel.
        *members: Extra member paths, each holding `CONTENT`.
        examples: How many examples are already discoverable.

    Returns:
        The lens.
    """
    wheel = folder / "demo-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{PACKAGE}/__init__.py", "")
        archive.writestr(
            f"{DIST_INFO}/METADATA",
            "Metadata-Version: 2.1\nName: demo\nVersion: 1.0.0\n",
        )
        for member in members:
            archive.writestr(member, CONTENT)
    return layout_lens(WheelContext(wheel), PACKAGE, examples, fix_texts())


@pytest.mark.unit
class TestLayoutLens:
    """Each thing the scan decides about a member."""

    def test_a_wheel_without_teaching_content_has_no_score(
        self, tmp_path: Path
    ) -> None:
        """No content is not the same as content in the wrong place."""
        lens = _lens(tmp_path)

        assert lens.score is None
        assert lens.misplaced_total == 0

    def test_misplaced_files_are_counted_by_their_content_root(
        self, tmp_path: Path
    ) -> None:
        """Docs and examples under one .data folder are separate moves."""
        lens = _lens(
            tmp_path,
            f"{DATA}/docs/a.md",
            f"{DATA}/docs/deep/b.md",
            f"{DATA}/examples/c.py",
        )

        assert lens.misplaced == {f"{DATA}/docs": 2, f"{DATA}/examples": 1}
        assert lens.markdown == (f"{DATA}/docs/a.md", f"{DATA}/docs/deep/b.md")
        assert lens.python == (f"{DATA}/examples/c.py",)
        assert lens.misplaced_bytes == 3 * len(CONTENT)

    @pytest.mark.parametrize(
        ("folder", "root"),
        [
            ("docs", "docs"),
            ("docs/api", "docs/api"),
            ("docs/api/deep", "docs/api"),
            ("demo-1.0.0.data/docs", "demo-1.0.0.data/docs"),
            (f"{DATA}/docs", f"{DATA}/docs"),
        ],
    )
    def test_files_in_one_folder_count_together(
        self, tmp_path: Path, folder: str, root: str
    ) -> None:
        """A file is never reported as a folder of its own."""
        lens = _lens(tmp_path, f"{folder}/a.md", f"{folder}/b.md")

        assert lens.misplaced == {root: 2}

    def test_the_score_is_the_share_an_agent_can_reach(self, tmp_path: Path) -> None:
        """One shipped doc and one example against two strays."""
        lens = _lens(
            tmp_path, f"{PACKAGE}/docs/a.md", "docs/b.md", "docs/c.md", examples=1
        )

        assert lens.canonical_docs == 1
        assert lens.canonical_count == 2
        assert lens.score == 0.5

    def test_metadata_and_unhinted_files_are_not_misplaced(
        self, tmp_path: Path
    ) -> None:
        """Neither the wheel's own metadata nor a loose file is teaching."""
        lens = _lens(tmp_path, f"{DIST_INFO}/docs/a.md", "other/b.md")

        assert lens.misplaced == {}

    def test_a_stray_changelog_and_migration_guide_each_get_a_move(
        self, tmp_path: Path
    ) -> None:
        """They convert into agent metadata, so they are named one by one."""
        lens = _lens(tmp_path, "docs/CHANGELOG.md", "docs/migration_2.md")
        fixes = fix_texts()

        moves = [line.strip() for line in lens.details]
        assert fixes["move_changelog"].format(name="CHANGELOG.md").strip() in moves
        assert fixes["move_migration"].format(name="migration_2.md").strip() in moves

    @pytest.mark.parametrize(
        ("members", "expected"),
        [
            (("docs/AGENT_EXAMPLES.json",), True),
            (
                ("docs/AGENT_EXAMPLES.json", f"{DIST_INFO}/AGENT_EXAMPLES.json"),
                False,
            ),
            ((), False),
        ],
    )
    def test_the_examples_index_belongs_in_dist_info(
        self, tmp_path: Path, members: tuple[str, ...], expected: bool
    ) -> None:
        """A second copy elsewhere does no harm; only a missing one does."""
        assert _lens(tmp_path, *members).index_misplaced is expected
