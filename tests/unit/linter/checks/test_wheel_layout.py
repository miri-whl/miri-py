"""The HAVE side of the layout card: what shipped, and where it lands."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_framework.reporting.lint_report import LayoutNode
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.substance_layout import (
    LAYOUT_ATTACHED,
    LAYOUT_DETACHED,
    LAYOUT_ORPHANED,
    LAYOUT_PARTIAL,
    fix_texts,
    layout_lens,
    wheel_layout,
)

PACKAGE: Final[str] = "demo"
DIST_INFO: Final[str] = "demo-1.0.0.dist-info"
DATA: Final[str] = "demo-1.0.0.data/data"


def _have(folder: Path, *members: str) -> list[LayoutNode]:
    """The HAVE side for a wheel holding one package and the given members.

    Args:
        folder: Where to write the wheel.
        *members: Extra member paths.

    Returns:
        The nodes, in the order the card draws them.
    """
    wheel = folder / "demo-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{PACKAGE}/__init__.py", "")
        archive.writestr(
            f"{DIST_INFO}/METADATA",
            "Metadata-Version: 2.1\nName: demo\nVersion: 1.0.0\n",
        )
        for member in members:
            archive.writestr(member, "x")
    context = WheelContext(wheel)
    fixes = fix_texts()
    lens = layout_lens(context, PACKAGE, 0, fixes)
    return wheel_layout(context, PACKAGE, lens, 0, 0, (), (), fixes).have


@pytest.mark.unit
class TestTheHaveSide:
    """Each kind of node, and the order they come in."""

    def test_a_package_counts_its_code_apart_from_its_special_folders(
        self, tmp_path: Path
    ) -> None:
        """Docs get a line of their own, which explains its larger count."""
        have = _have(tmp_path, "demo/docs/a.md", "demo/docs/logo.svg")

        assert [(node.label, node.count) for node in have[:2]] == [
            ("demo/", 1),
            ("  docs/", 2),
        ]
        assert have[1].note == "1 .md + 1 other"

    @pytest.mark.parametrize(
        ("members", "status"),
        [
            ((), LAYOUT_PARTIAL),
            ((f"{DIST_INFO}/AGENT_EXAMPLES.json",), LAYOUT_ATTACHED),
        ],
    )
    def test_dist_info_is_partial_without_the_examples_index(
        self, tmp_path: Path, members: tuple[str, ...], status: str
    ) -> None:
        """The index is what the folder is judged by."""
        node = _have(tmp_path, *members)[-1]

        assert (node.label, node.status) == (f"{DIST_INFO}/", status)

    def test_detached_package_data_comes_before_misplaced_teaching(
        self, tmp_path: Path
    ) -> None:
        """A file the code opens costs more than a document nobody reads."""
        have = _have(
            tmp_path,
            "docs/api/a.md",
            f"{DATA}/guides/b.md",
            f"{DATA}/guides/c.md",
            f"{DATA}/tables/t.json",
        )

        assert [(node.label, node.count, node.status) for node in have[2:]] == [
            (".data/data/tables/", 1, LAYOUT_ORPHANED),
            (".data/data/guides/", 2, LAYOUT_ORPHANED),
            ("docs/api/", 1, LAYOUT_DETACHED),
        ]
        assert "FileNotFoundError" in have[2].note
        assert "<venv>/guides/" in have[3].note
        assert "site-packages/docs/api/" in have[4].note
