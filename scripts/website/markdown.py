"""Render the pages of `docs/`, with their links rewritten for the site.

A link to a published page leads to its HTML. A link to any other file of the
repository leads to GitHub, and a link to a file that does not exist fails the
build. MkDocs' `!!!` and `???` notes are read too, so the same Markdown serves
both sites.
"""

from __future__ import annotations

import posixpath
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from jinja2 import Environment
from markdown_it import MarkdownIt
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict
from markupsafe import Markup
from mdit_py_plugins.admon import admon_plugin

from .config import DOCS, ROOT, Problems, SiteConfig
from .records import HOME, Heading, Page, relative

EXTERNAL: Final[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
HTML_TAG: Final[re.Pattern[str]] = re.compile(
    r"</?(a|br|code|details|em|img|kbd|picture|source|span|strong|sub|summary|sup)\b",
    re.IGNORECASE,
)
SLUG_DROP: Final[re.Pattern[str]] = re.compile(r"[^\w\s-]")
SLUG_JOIN: Final[re.Pattern[str]] = re.compile(r"[-\s]+")
#: The Markdown files the front page stands in for, from the repository's root.
FRONT_DOCS: Final[frozenset[str]] = frozenset({"README.md", "docs/index.md"})
MERMAID: Final[str] = "mermaid"
#: Fences that hold something to read, which carry no copy button.
READING: Final[frozenset[str]] = frozenset({"", "console", "text", "json"})
#: Fences whose name tells a reader nothing, so the block carries no label.
UNLABELLED: Final[frozenset[str]] = frozenset({"", "text"})
#: Lines, corners and bars a terminal draws, which need a font that has them all.
DRAWN: Final[re.Pattern[str]] = re.compile("[\u2500-\u259f]")
TOC_LEVELS: Final[frozenset[str]] = frozenset({"h2", "h3"})

ERROR_NO_TARGET: Final[str] = "docs/{doc}: links to {href}, which does not exist"
ERROR_OUTSIDE: Final[str] = "docs/{doc}: links to {href}, outside the repository"

_INLINE: Final[MarkdownIt] = MarkdownIt("commonmark", {"html": False})


def inline(text: str) -> Markup:
    """Render a line of Markdown from a YAML file or a record.

    Args:
        text: The line. An HTML tag in it shows as text.

    Returns:
        Its HTML.
    """
    return Markup(_INLINE.renderInline(text))


def slug(text: str, taken: set[str]) -> str:
    """A heading's id, as MkDocs makes it, so an anchor works on both sites.

    Args:
        text: The heading's words.
        taken: The ids the page already uses; the new one is added.

    Returns:
        The id, numbered when the page already has it.
    """
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    base = SLUG_JOIN.sub("-", SLUG_DROP.sub("", plain).strip().lower())
    anchor, count = base, 0
    while anchor in taken:
        count += 1
        anchor = f"{base}_{count}"
    taken.add(anchor)
    return anchor


def plain_text(token: Token) -> str:
    """The words of an inline token, without its markup.

    Args:
        token: The token.

    Returns:
        Its text and code.
    """
    return "".join(
        child.content
        for child in token.children or []
        if child.type in ("text", "code_inline")
    )


@dataclass(frozen=True, slots=True)
class DocPage:
    """A page of `docs/`, rendered.

    Attributes:
        page: Its title, lede and headings.
        body: Its HTML.
        diagrams: Whether it draws a diagram, and so needs the script that does.
    """

    page: Page
    body: Markup
    diagrams: bool


@dataclass
class DocRenderer:
    """Renders the listed pages and collects the files they show.

    Attributes:
        config: What the site publishes.
        env: The templates, which draw a code block.
        problems: Where a broken link is reported.
        docs: The folder the pages are under.
        root: The repository.
        files: Each file a page shows or links, and where the site puts it.
        unlisted: The Markdown pages linked on GitHub because no menu lists them.
    """

    config: SiteConfig
    env: Environment
    problems: Problems
    docs: Path = DOCS
    root: Path = ROOT
    files: dict[Path, str] = field(default_factory=dict)
    unlisted: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        """Set the Markdown reader up: tables, notes, and the site's code blocks."""
        self._markdown = (
            MarkdownIt("commonmark", {"html": True, "typographer": True})
            .enable(["table", "strikethrough", "smartquotes"])
            .use(admon_plugin)
        )
        # markdown-it binds a rule to its own renderer, and before Python 3.13 that
        # replaces the `self` of a bound method. A function is bound the same everywhere.
        self._markdown.add_render_rule(
            "fence", lambda _renderer, *given: self._fence(*given)
        )
        self._markdown.add_render_rule("table_open", self._table_open)
        self._markdown.add_render_rule("table_close", self._table_close)
        self._published = {entry.doc: entry.out for entry in self.config.entries}

    def render(self, doc: str) -> DocPage:
        """Render one page.

        Args:
            doc: Its path under `docs/`.

        Returns:
            The page.
        """
        text = (self.docs / doc).read_text(encoding="utf-8")
        tokens = self._markdown.parse(text)
        for token in tokens:
            if token.type == "inline":
                self._rewrite(token, doc)
        start = self._after_title(tokens)
        title = plain_text(tokens[start - 2]) if start else Path(doc).stem
        lede = Markup("")
        if self._opens_with_prose(tokens, start):
            lede = self._html([tokens[start + 1]])
            start += 3
        body = tokens[start:]
        toc = self._outline(body)
        return DocPage(
            page=Page(
                out=self._published[doc],
                title=title,
                lede=lede,
                toc=toc,
                source=f"docs/{doc}",
            ),
            body=self._html(body),
            diagrams=any(token.info.strip() == MERMAID for token in body),
        )

    @staticmethod
    def _after_title(tokens: Sequence[Token]) -> int:
        """Where the page goes on after its title.

        Args:
            tokens: The page.

        Returns:
            The index after the first h1, or 0 when it has none.
        """
        for index, token in enumerate(tokens):
            if token.type == "heading_open" and token.tag == "h1":
                return index + 3
        return 0

    @staticmethod
    def _opens_with_prose(tokens: Sequence[Token], start: int) -> bool:
        """Whether the page's first block is a paragraph of words, its lede.

        Args:
            tokens: The page.
            start: Where it goes on after its title.

        Returns:
            False for a page that opens with a picture, a table or a heading.
        """
        if not start or start >= len(tokens):
            return False
        return tokens[start].type == "paragraph_open" and bool(
            plain_text(tokens[start + 1]).strip()
        )

    def _outline(self, tokens: Sequence[Token]) -> tuple[Heading, ...]:
        """Give every heading its id, and list the ones "On this page" shows.

        Args:
            tokens: The page's body.

        Returns:
            Its h2 and h3 headings.
        """
        taken: set[str] = set()
        found = []
        for index, token in enumerate(tokens):
            if token.type != "heading_open":
                continue
            text = plain_text(tokens[index + 1])
            anchor = slug(text, taken)
            token.attrSet("id", anchor)
            if token.tag in TOC_LEVELS:
                found.append(Heading(int(token.tag[1]), anchor, text))
        return tuple(found)

    def _html(self, tokens: Sequence[Token]) -> Markup:
        """Render tokens.

        Args:
            tokens: The tokens.

        Returns:
            Their HTML.
        """
        reader = self._markdown
        return Markup(reader.renderer.render(tokens, reader.options, {}))

    def _fence(
        self,
        tokens: Sequence[Token],
        index: int,
        _options: OptionsDict,
        _env: EnvType,
    ) -> str:
        """Draw a code block with the site's own template.

        Args:
            tokens: The tokens being rendered.
            index: The code block's place in them.

        Returns:
            Its HTML.
        """
        token = tokens[index]
        language = (token.info.split() or [""])[0]
        return self.env.get_template("fence.html.j2").render(
            code=token.content.rstrip("\n"),
            label="" if language in UNLABELLED else language,
            drawn=DRAWN.search(token.content) is not None,
            diagram=language == MERMAID,
            copy=language not in READING,
        )

    @staticmethod
    def _table_open(*_: object) -> str:
        """Open a table in the wrapper it scrolls in on a narrow screen.

        Returns:
            Its opening HTML.
        """
        return '<div class="tablewrap"><table>\n'

    @staticmethod
    def _table_close(*_: object) -> str:
        """Close a table and its wrapper.

        Returns:
            Its closing HTML.
        """
        return "</table></div>\n"

    def _rewrite(self, token: Token, doc: str) -> None:
        """Rewrite an inline token's links and pictures for the site.

        Args:
            token: The token, changed in place. A tag HTML does not have, such as
                the placeholder `<version>`, becomes text.
            doc: The page it is on.
        """
        for child in token.children or []:
            if child.type == "link_open":
                child.attrSet("href", self._href(str(child.attrGet("href")), doc))
            if child.type == "image":
                child.attrSet("src", self._href(str(child.attrGet("src")), doc))
            if child.type == "html_inline" and not HTML_TAG.match(child.content):
                child.type = "text"

    def _href(self, href: str, doc: str) -> str:
        """Where a link leads on the site.

        Args:
            href: The link as the Markdown has it.
            doc: The page it is on.

        Returns:
            The link to use: a page or a file of the site, or a file on GitHub.
        """
        if not href or href.startswith("#") or EXTERNAL.match(href):
            return href
        path, _, fragment = href.partition("#")
        anchor = f"#{fragment}" if fragment else ""
        target = posixpath.normpath(
            posixpath.join("docs", posixpath.dirname(doc), path)
        )
        if target.startswith(".."):
            self.problems.errors.append(ERROR_OUTSIDE.format(doc=doc, href=href))
            return href
        here = self._published[doc]
        if target in FRONT_DOCS:
            return relative(here, HOME)
        under_docs = target.removeprefix("docs/")
        if target != under_docs and under_docs in self._published:
            return relative(here, self._published[under_docs]) + anchor
        source = self._source(target)
        if not source.exists():
            self.problems.errors.append(ERROR_NO_TARGET.format(doc=doc, href=href))
            return href
        if target != under_docs and source.is_file() and source.suffix != ".md":
            self.files[source] = under_docs
            return relative(here, under_docs)
        if target != under_docs and source.suffix == ".md":
            self.unlisted.add(target)
        return self._on_github(target, source) + anchor

    def _source(self, target: str) -> Path:
        """The file behind a path from the repository's root.

        Args:
            target: The path.

        Returns:
            The file, under the docs folder being rendered when it is a page's.
        """
        if target.startswith("docs/"):
            return self.docs / target.removeprefix("docs/")
        return self.root / target

    def _on_github(self, target: str, source: Path) -> str:
        """A repository file's address on GitHub.

        Args:
            target: Its path from the repository's root.
            source: The file or folder.

        Returns:
            The address, on the branch site.yaml names.
        """
        kind = "tree" if source.is_dir() else "blob"
        return f"{self.config.repo}/{kind}/{self.config.branch}/{target}"
