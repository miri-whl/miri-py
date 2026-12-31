"""Read the written site back and find every link that leads nowhere."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from typing import Final
from urllib.parse import unquote

from .markdown import EXTERNAL

LINK_ATTRIBUTES: Final[frozenset[str]] = frozenset({"href", "src"})
ERROR_NOT_WRITTEN: Final[str] = "{page}: links to {link}, which the site does not have"
ERROR_NO_ANCHOR: Final[str] = "{page}: links to {link}, and that page has no #{anchor}"


class PageLinks(HTMLParser):
    """One page's ids, and its links into the site.

    Attributes:
        ids: Every id on the page.
        links: Every relative `href` and `src`.
    """

    def __init__(self, text: str) -> None:
        """Read a page.

        Args:
            text: Its HTML.
        """
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Note a tag's id and links.

        Args:
            tag: The tag.
            attrs: Its attributes.
        """
        for name, value in attrs:
            if not value:
                continue
            if name == "id":
                self.ids.add(value)
            if name in LINK_ATTRIBUTES and not EXTERNAL.match(value):
                self.links.append(value)


def broken_links(out: Path) -> list[str]:
    """Every link of the written site that leads nowhere.

    Args:
        out: The site's folder.

    Returns:
        One message per link to a missing file or a missing anchor.
    """
    root = out.resolve()
    pages = {
        path: PageLinks(path.read_text(encoding="utf-8"))
        for path in sorted(root.rglob("*.html"))
    }
    errors = []
    for path, page in pages.items():
        name = path.relative_to(root)
        for link in page.links:
            part, _, anchor = unquote(link).partition("#")
            target = (path.parent / part).resolve() if part else path
            if not target.is_file():
                errors.append(ERROR_NOT_WRITTEN.format(page=name, link=link))
                continue
            if anchor and target in pages and anchor not in pages[target].ids:
                errors.append(
                    ERROR_NO_ANCHOR.format(page=name, link=link, anchor=anchor)
                )
    return errors
