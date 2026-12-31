"""What `website/*.yaml` says the site publishes, read strictly.

An unknown key is an error, a listed page must exist, and no page is listed
twice. `{version}` in a YAML file stands for the running miri-py version, so an
install line never names an old release.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Final, Self, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from miri_py import __version__

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
DOCS: Final[Path] = ROOT / "docs"
WEBSITE: Final[Path] = ROOT / "website"
SITE_YAML: Final[str] = "site.yaml"
COMMANDS_YAML: Final[str] = "commands.yaml"
VERSION_MARK: Final[str] = "{version}"

ERROR_ONE_TARGET: Final[str] = "a nav entry names one of doc: or page:"
ERROR_NO_FILE: Final[str] = "site.yaml: docs/{doc} does not exist"
ERROR_LISTED_TWICE: Final[str] = "site.yaml: {name} is listed twice"
ERROR_PAGE_UNLISTED: Final[str] = "site.yaml: the page {name} is not in the menu"


class SiteError(Exception):
    """The site could not be built; the message lists every problem found."""


@dataclass
class Problems:
    """What a build found wrong, collected so one run reports all of it.

    Attributes:
        errors: What fails the build.
        notes: What the reader of the build should know, and that fails nothing.
    """

    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def raise_if_any(self) -> None:
        """Fail the build when it found an error.

        Raises:
            SiteError: Listing every error.
        """
        if self.errors:
            raise SiteError("\n".join(f"  - {error}" for error in self.errors))


class Strict(BaseModel):
    """A record read from one of the site's YAML files."""

    model_config = ConfigDict(extra="forbid", frozen=True)


StrictT = TypeVar("StrictT", bound=Strict)


class DrawnPage(StrEnum):
    """A page drawn from records rather than from a Markdown file."""

    GET_STARTED = "get-started"
    COMMANDS = "commands"
    MCP_TOOLS = "mcp-tools"
    CHANGELOG = "changelog"

    @property
    def out(self) -> str:
        """Where the page is written, from the site's root."""
        return f"{self.value}.html"


class NavEntry(Strict):
    """One page of the menu.

    Attributes:
        label: Its name in the menu.
        doc: Its Markdown file under `docs/`, or empty.
        page: The drawn page it is, or None.
    """

    label: str
    doc: str = ""
    page: DrawnPage | None = None

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        """Refuse an entry that names both a file and a drawn page, or neither.

        Returns:
            The entry.

        Raises:
            ValueError: When it does not name exactly one.
        """
        if bool(self.doc) == (self.page is not None):
            raise ValueError(ERROR_ONE_TARGET)
        return self

    @property
    def out(self) -> str:
        """Where the page is written, from the site's root."""
        if self.page is not None:
            return self.page.out
        return str(Path(self.doc).with_suffix(".html"))


class NavGroup(Strict):
    """A labelled group of pages inside a section.

    Attributes:
        label: The group's name, set in capitals over its links.
        entries: Its pages, in order.
    """

    label: str
    entries: tuple[NavEntry, ...]


class NavSection(Strict):
    """A section of the site: one link in the top bar.

    Attributes:
        label: The section's name.
        groups: Its groups of pages, which the side menu lists.
    """

    label: str
    groups: tuple[NavGroup, ...]

    @property
    def entries(self) -> tuple[NavEntry, ...]:
        """Every page of the section, in reading order."""
        return tuple(entry for group in self.groups for entry in group.entries)


class Step(Strict):
    """One step of the walk-through.

    Attributes:
        title: What the reader does.
        text: What it is for, as inline Markdown.
        commands: The lines to type, in order.
        result: What the reader should see, as inline Markdown; empty for none.
        doc: The page to read next, with a section if wanted; empty for none.
    """

    title: str
    text: str
    commands: tuple[str, ...] = ()
    result: str = ""
    doc: str = ""


class GetStarted(Strict):
    """The getting-started page.

    Attributes:
        title: The page's title.
        lede: The line under it, as inline Markdown.
        steps: The steps, in order.
    """

    title: str
    lede: str
    steps: tuple[Step, ...]


class Card(Strict):
    """One thing to do with miri, on the front page.

    Attributes:
        kind: The small label over the card.
        title: What the reader wants.
        text: How miri does it, as inline Markdown.
        command: The command that does it.
        doc: The page that walks through it.
    """

    kind: str
    title: str
    text: str
    command: str
    doc: str


class Measure(Strict):
    """One wheel's score in the front page's before and after.

    Attributes:
        label: Which wheel.
        score: Its Conformance score, in percent.
        note: The rest of the verdict.
    """

    label: str
    score: int
    note: str


class Proof(Strict):
    """The front page's worked example.

    Attributes:
        title: Its heading.
        text: What was measured, as inline Markdown.
        commands: The commands between the two scores.
        before: The first score.
        after: The second.
    """

    title: str
    text: str
    commands: tuple[str, ...]
    before: Measure
    after: Measure


class FrontPage(Strict):
    """The front page's words.

    Attributes:
        title: The page's title.
        lede: The line under it, as inline Markdown.
        about: The paragraph after it, as inline Markdown.
        cards: What to do with miri.
        proof: The worked example.
    """

    title: str
    lede: str
    about: str
    cards: tuple[Card, ...]
    proof: Proof


class ToolsPage(Strict):
    """The words of the MCP tools page that the tool tables do not hold.

    Attributes:
        lede: The line under the title, as inline Markdown.
        context: What the `miri-context` server is, as inline Markdown.
        producer: What the `miri-producer` server is, as inline Markdown.
    """

    lede: str
    context: str
    producer: str


class SiteConfig(Strict):
    """`website/site.yaml`.

    Attributes:
        repo: The repository's web address.
        branch: The branch a link to a source file names.
        standard: The Miri Standard site's address.
        front: The front page.
        get_started: The walk-through.
        tools: The MCP tools page.
        nav: The sections, in menu order.
    """

    repo: str
    branch: str
    standard: str
    front: FrontPage
    get_started: GetStarted
    tools: ToolsPage
    nav: tuple[NavSection, ...]

    @property
    def entries(self) -> tuple[NavEntry, ...]:
        """Every page of the menu, in reading order."""
        return tuple(entry for section in self.nav for entry in section.entries)

    def problems(self, docs: Path) -> list[str]:
        """What is wrong with the menu.

        Args:
            docs: The folder its Markdown files are under.

        Returns:
            One message per missing file, page listed twice or drawn page left out.
        """
        entries = self.entries
        written = {entry.out for entry in entries}
        counts = Counter(entry.out for entry in entries)
        return [
            *(
                ERROR_NO_FILE.format(doc=entry.doc)
                for entry in entries
                if entry.doc and not (docs / entry.doc).is_file()
            ),
            *(
                ERROR_LISTED_TWICE.format(name=name)
                for name, count in counts.items()
                if count > 1
            ),
            *(
                ERROR_PAGE_UNLISTED.format(name=page.value)
                for page in DrawnPage
                if page.out not in written
            ),
        ]


def read_yaml(path: Path, model: type[StrictT]) -> StrictT:
    """Read one of the site's YAML files into its record.

    Args:
        path: The file.
        model: The record it holds.

    Returns:
        The record, `{version}` replaced with the running version.
    """
    text = path.read_text(encoding="utf-8").replace(VERSION_MARK, __version__)
    return model.model_validate(yaml.safe_load(text))


def load_config(path: Path = WEBSITE / SITE_YAML, docs: Path = DOCS) -> SiteConfig:
    """Read `site.yaml` and check that its menu can be built.

    Args:
        path: The file.
        docs: The folder its Markdown files are under.

    Returns:
        The configuration.

    Raises:
        SiteError: Listing every problem with the menu.
    """
    config = read_yaml(path, SiteConfig)
    Problems(config.problems(docs)).raise_if_any()
    return config
