"""Write the site: every page, its stylesheets and the files the pages show."""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from jinja2 import FileSystemLoader, StrictUndefined
from jinja2.sandbox import ImmutableSandboxedEnvironment

from miri_py import __version__
from miri_py.features.score import get_registry

from .changelog import changelog_page
from .commands import CommandWords, command_reference
from .config import (
    COMMANDS_YAML,
    DOCS,
    ROOT,
    WEBSITE,
    DrawnPage,
    Problems,
    SiteConfig,
    SiteError,
    load_config,
    read_yaml,
)
from .links import broken_links
from .markdown import DocRenderer, inline, slug
from .records import HOME, Heading, Page, frame, relative
from .tools import tool_reference

OUT: Final[Path] = ROOT / "build" / "website"
#: The script that draws the diagrams, which the MkDocs site loads too.
DIAGRAMS_JS: Final[Path] = DOCS / "javascripts" / "diagrams.js"
#: What marks a folder as one this builder wrote, and so may empty.
MARKER: Final[str] = ".miri-website"

ERROR_REFERENCE: Final[str] = "site.yaml: {reference} is not a page of the menu"
ERROR_NOT_OURS: Final[str] = (
    "  - {out} holds files this builder did not write; name another folder"
)
NOTE_UNLISTED: Final[str] = "{count} pages no menu lists are linked on GitHub: {names}"


def environment(
    templates: Path = WEBSITE / "templates",
) -> ImmutableSandboxedEnvironment:
    """The templates' environment.

    Args:
        templates: Their folder.

    Returns:
        A sandboxed environment that escapes text and fails on an unknown name.
    """
    env = ImmutableSandboxedEnvironment(
        loader=FileSystemLoader(templates),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["inline"] = inline
    return env


@dataclass
class Site:
    """The site being written.

    Attributes:
        out: Its folder.
        config: What it publishes.
        docs: The folder its Markdown pages are under.
        problems: What the build finds wrong.
        env: The templates.
    """

    out: Path
    config: SiteConfig
    docs: Path = DOCS
    problems: Problems = field(default_factory=Problems)
    env: ImmutableSandboxedEnvironment = field(default_factory=environment)

    def write(self) -> None:
        """Write every page and check every link.

        Raises:
            SiteError: Listing every broken link, reference or listing.
        """
        renderer = DocRenderer(self.config, self.env, self.problems, docs=self.docs)
        docs = [
            renderer.render(entry.doc) for entry in self.config.entries if entry.doc
        ]
        self.problems.raise_if_any()
        self._empty()
        self._front()
        self._get_started()
        self._commands()
        tools = tool_reference(self.config.tools)
        self._page("mcp-tools", tools.page, servers=tools.servers)
        changelog = changelog_page()
        self._page("changelog", changelog.page, releases=changelog.releases)
        for doc in docs:
            self._page("doc", doc.page, body=doc.body, diagrams=doc.diagrams)
        self._copy_files(renderer.files)
        self.problems.errors.extend(broken_links(self.out))
        self.problems.raise_if_any()
        if renderer.unlisted:
            names = ", ".join(sorted(renderer.unlisted))
            self.problems.notes.append(
                NOTE_UNLISTED.format(count=len(renderer.unlisted), names=names)
            )

    def _empty(self) -> None:
        """Empty the folder, when it is one this builder wrote.

        Raises:
            SiteError: When it holds something else.
        """
        if self.out.exists() and any(self.out.iterdir()):
            if not (self.out / MARKER).is_file():
                raise SiteError(ERROR_NOT_OURS.format(out=self.out))
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / MARKER).touch()

    def _page(
        self, template: str, page: Page, *, listed: str = "", **values: object
    ) -> None:
        """Write one page.

        Args:
            template: Its template's name.
            page: Its title, lede and headings.
            listed: The menu page it counts as, when it is not one itself.
            values: What else the template draws.
        """
        provenance = get_registry().provenance
        text = self.env.get_template(f"{template}.html.j2").render(
            page=page,
            frame=frame(self.config, page.out, listed),
            config=self.config,
            version=__version__,
            standard=provenance.standard_version,
            **values,
        )
        path = self.out / page.out
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def link(self, reference: str) -> str:
        """A link from a page at the site's root to a page site.yaml names.

        Args:
            reference: A Markdown page or a drawn one, with a section if wanted.

        Returns:
            The link, or empty when nothing is named.
        """
        if not reference:
            return ""
        name, _, anchor = reference.partition("#")
        for entry in self.config.entries:
            if name in (entry.doc, entry.page):
                return relative(HOME, entry.out) + (f"#{anchor}" if anchor else "")
        self.problems.errors.append(ERROR_REFERENCE.format(reference=reference))
        return ""

    def _front(self) -> None:
        """Write the front page."""
        front = self.config.front
        page = Page(HOME, front.title, inline(front.lede), ())
        links = {card.doc: self.link(card.doc) for card in front.cards}
        self._page("index", page, front=front, links=links)

    def _get_started(self) -> None:
        """Write the walk-through."""
        guide = self.config.get_started
        taken: set[str] = set()
        toc = tuple(
            Heading(2, slug(step.title, taken), f"{number}. {step.title}")
            for number, step in enumerate(guide.steps, start=1)
        )
        page = Page(DrawnPage.GET_STARTED.out, guide.title, inline(guide.lede), toc)
        links = {step.doc: self.link(step.doc) for step in guide.steps}
        self._page("get-started", page, steps=guide.steps, links=links)

    def _commands(self) -> None:
        """Write the command reference: the overview, and a page per group."""
        words = read_yaml(WEBSITE / COMMANDS_YAML, CommandWords)
        reference = command_reference(words)
        self._page("commands", reference.page, reference=reference)
        for group in reference.groups:
            self._page(
                "command-group",
                group.page,
                listed=reference.page.out,
                group=group,
                reference=reference,
            )

    def _copy_files(self, shown: dict[Path, str]) -> None:
        """Copy the stylesheets, the scripts, the logo and what the pages show.

        Args:
            shown: Each file a page shows or links, and where it goes.
        """
        shutil.copytree(WEBSITE / "static", self.out / "static")
        shutil.copy(DIAGRAMS_JS, self.out / "static" / DIAGRAMS_JS.name)
        shutil.copytree(WEBSITE / "assets", self.out / "assets")
        for source, name in shown.items():
            target = self.out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)


def build(
    out: Path = OUT, config: SiteConfig | None = None, docs: Path = DOCS
) -> Problems:
    """Build the site.

    Args:
        out: The folder to write. It is emptied first, and only when this builder
            wrote what it holds.
        config: What to publish; `website/site.yaml` when None.
        docs: The folder its Markdown pages are under.

    Returns:
        The build's notes.

    Raises:
        SiteError: Listing everything wrong with the site.
    """
    site = Site(out, config or load_config(docs=docs), docs)
    site.write()
    return site.problems


def main(argv: list[str] | None = None) -> int:
    """Build the site from the command line.

    Args:
        argv: The arguments; the program's own when None.

    Returns:
        0 when the site was built, 1 when it was not.
    """
    parser = argparse.ArgumentParser(description="Build miri-py's website.")
    parser.add_argument("--out", type=Path, default=OUT, help="the folder to write")
    out: Path = parser.parse_args(argv).out
    try:
        problems = build(out)
    except SiteError as error:
        print(f"the site was not built:\n{error}", file=sys.stderr)
        return 1
    for note in problems.notes:
        print(f"  note: {note}")
    print(f"built {sum(1 for _ in out.rglob('*.html'))} pages into {out}")
    return 0
