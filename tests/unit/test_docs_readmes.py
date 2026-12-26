"""Each folder of docs/ has a README.md that links every page in it.

GitHub shows a folder's README.md under its file list and never shows an
index.md, so the README is how a reader browsing the repository finds a page.
A page added without a line in its folder's README would be reachable on the
docs site and lost on GitHub.

A page that is a symlink, as the pages in docs/house-rules/ are to the
house-rules wheel's guide, counts as linked when the README links the file it
points at, since that is the page a reader wants.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Final

import pytest

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
DOCS: Final[Path] = ROOT / "docs"
README: Final[str] = "README.md"
#: A Markdown link target, up to an anchor or the closing bracket.
LINK: Final[re.Pattern[str]] = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def _folders() -> list[Path]:
    """The folders directly under docs/ that hold at least one page.

    Returns:
        Each such folder, sorted.
    """
    return sorted(
        folder for folder in DOCS.iterdir() if folder.is_dir() and _pages(folder)
    )


def _pages(folder: Path) -> list[Path]:
    """Every Markdown page under a folder, its README aside.

    A linked folder is not followed: docs/house-rules/rules points into the
    house-rules package, whose pages the README links where they live.

    Args:
        folder: The folder to walk.

    Returns:
        Each page's resolved path, sorted.
    """
    pages = [
        Path(directory, name).resolve()
        for directory, _subfolders, names in os.walk(folder)
        for name in names
        if name.endswith(".md") and not (directory == str(folder) and name == README)
    ]
    return sorted(pages)


def _linked(readme: Path) -> set[Path]:
    """The files a README links, resolved against its folder.

    Args:
        readme: The README to read.

    Returns:
        The resolved path of each link that is not a URL.
    """
    targets = LINK.findall(readme.read_text(encoding="utf-8"))
    return {
        (readme.parent / target).resolve() for target in targets if "://" not in target
    }


@pytest.mark.unit
@pytest.mark.parametrize("folder", _folders(), ids=lambda folder: folder.name)
def test_each_docs_folder_has_a_readme_that_links_every_page(folder: Path) -> None:
    """The README exists, and no page in the folder is missing from it.

    Args:
        folder: A folder directly under docs/ that holds pages.
    """
    readme = folder / README
    assert readme.is_file(), f"docs/{folder.name}/ has pages but no {README}"
    linked = _linked(readme)
    missing = [
        page.relative_to(ROOT).as_posix()
        for page in _pages(folder)
        if page not in linked
    ]
    assert not missing, f"docs/{folder.name}/{README} does not link: {missing}"


@pytest.mark.unit
@pytest.mark.parametrize("folder", _folders(), ids=lambda folder: folder.name)
def test_each_readme_link_leads_to_a_file(folder: Path) -> None:
    """A link in a folder README points at something that exists.

    Args:
        folder: A folder directly under docs/ that holds pages.
    """
    readme = folder / README
    broken = sorted(
        target.as_posix() for target in _linked(readme) if not target.exists()
    )
    assert not broken, f"docs/{folder.name}/{README} links missing files: {broken}"
