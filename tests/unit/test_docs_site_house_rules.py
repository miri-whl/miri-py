"""The docs site's House rules section shows every guide page the wheel ships.

The guide pages live in the house-rules wheel, so the wheel's copy is the only
copy. Each page in ``docs/house-rules/`` includes one of them with a
``pymdownx.snippets`` line, and ``mkdocs.yml`` lists it in the nav. A page added
to the wheel without both would ship in the wheel and be missing from the site.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
GUIDE: Final[Path] = ROOT / "house-rules" / "src" / "house_rules" / "docs"
SITE_SECTION: Final[Path] = ROOT / "docs" / "house-rules"
MKDOCS: Final[Path] = ROOT / "mkdocs.yml"
#: The include line a site page holds: ``--8<-- "house-rules/.../rules.md"``.
INCLUDE: Final[re.Pattern[str]] = re.compile(r'^--8<-- "([^"]+)"$', re.MULTILINE)
#: A nav entry that points into the section, such as ``: house-rules/rules.md``.
NAV_PAGE: Final[re.Pattern[str]] = re.compile(
    r":\s*(house-rules/[\w-]+\.md)\s*$", re.MULTILINE
)


def _guide_pages() -> list[str]:
    """The wheel's guide pages, by file name.

    Returns:
        Each Markdown file name in the wheel's docs folder, sorted.
    """
    return sorted(page.name for page in GUIDE.glob("*.md"))


def test_each_guide_page_has_a_site_page_that_includes_it() -> None:
    """Every site page includes the wheel page of the same name, and only that."""
    expected = {
        name: [f"house-rules/src/house_rules/docs/{name}"] for name in _guide_pages()
    }

    found = {
        page.name: INCLUDE.findall(page.read_text("utf-8"))
        for page in sorted(SITE_SECTION.glob("*.md"))
    }

    assert expected
    assert found == expected


def test_each_site_page_is_in_the_nav() -> None:
    """mkdocs.yml lists every page of the section once."""
    listed = NAV_PAGE.findall(MKDOCS.read_text("utf-8"))

    assert sorted(listed) == [f"house-rules/{name}" for name in _guide_pages()]


def test_a_missing_include_fails_the_build() -> None:
    """Snippets checks its paths, so a missing page fails instead of rendering empty."""
    text = MKDOCS.read_text("utf-8")

    assert re.search(r"- pymdownx\.snippets:\n\s+check_paths: true\n", text)
