"""The docs site's House rules section shows every guide page the wheel ships.

The guide pages live in the house-rules wheel, so the wheel's copy is the only
copy. Each page in ``docs/house-rules/`` is a symlink to one of them, which
MkDocs follows and GitHub shows as a link to the real page, and ``mkdocs.yml``
lists it in the nav. A page added to the wheel without both would ship in the
wheel and be missing from the site.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
GUIDE: Final[Path] = ROOT / "house-rules" / "src" / "house_rules" / "docs"
SITE_SECTION: Final[Path] = ROOT / "docs" / "house-rules"
MKDOCS: Final[Path] = ROOT / "mkdocs.yml"
#: The folder's README is for GitHub, and exclude_docs keeps it off the site.
README: Final[str] = "README.md"
#: A nav entry that points into the section, such as ``: house-rules/rules.md``.
NAV_PAGE: Final[re.Pattern[str]] = re.compile(
    r":\s*(house-rules/[\w-]+\.md)\s*$", re.MULTILINE
)


def _guide_pages() -> list[str]:
    """The wheel's guide pages, by file name.

    The guide's README is for GitHub's folder view, so it has no site page.

    Returns:
        Each Markdown file name in the wheel's docs folder but its README, sorted.
    """
    return sorted(page.name for page in GUIDE.glob("*.md") if page.name != README)


def test_each_guide_page_has_a_site_page_that_links_to_it() -> None:
    """Every site page is a symlink to the wheel page of the same name."""
    expected = {name: GUIDE / name for name in _guide_pages()}

    found = {
        page.name: page.resolve()
        for page in sorted(SITE_SECTION.glob("*.md"))
        if page.name != README
    }

    assert expected
    assert found == expected
    assert all(
        (SITE_SECTION / name).is_symlink() for name in found
    ), "a site page is a copy, not a link, so it can drift from the wheel's page"


def test_the_rule_pages_folder_links_to_the_wheel() -> None:
    """``docs/house-rules/rules`` is a symlink to the wheel's rule pages."""
    folder = SITE_SECTION / "rules"

    assert folder.is_symlink()
    assert folder.resolve() == GUIDE / "rules"


def test_each_site_page_is_in_the_nav() -> None:
    """mkdocs.yml lists every page of the section once."""
    listed = NAV_PAGE.findall(MKDOCS.read_text("utf-8"))

    assert sorted(listed) == [f"house-rules/{name}" for name in _guide_pages()]
