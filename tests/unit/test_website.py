"""The website builder: what it publishes, and what it refuses to publish."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.website.build import build, main
from scripts.website.commands import CommandWords, HelpBlock, command_reference
from scripts.website.config import (
    COMMANDS_YAML,
    WEBSITE,
    DrawnPage,
    NavEntry,
    NavGroup,
    NavSection,
    SiteConfig,
    SiteError,
    load_config,
    read_yaml,
)
from scripts.website.markdown import slug
from scripts.website.records import frame

from miri_framework.mcp.tools import TOOLS as CONTEXT_TOOLS
from miri_py import __version__
from miri_py.app.cli import miri
from miri_py.app.mcp.tools import TOOLS as PRODUCER_TOOLS
from miri_py.features.meta.service.releases import RELEASES

PAGE = "page.md"


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The real site, built once.

    Args:
        tmp_path_factory: Pytest's folder maker.

    Returns:
        Its folder. The build itself checks every link and anchor.
    """
    out = tmp_path_factory.mktemp("website")
    build(out)
    return out


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    """A small docs folder.

    Args:
        tmp_path: Pytest's folder.

    Returns:
        The folder, empty.
    """
    folder = tmp_path / "docs"
    folder.mkdir()
    return folder


def small_site(*docs: str) -> SiteConfig:
    """The site's configuration with a menu of the drawn pages and a few others.

    The words that link into the real guides are pointed at the walk-through.

    Args:
        docs: The Markdown pages to list.

    Returns:
        The configuration.
    """
    config = load_config()
    start = DrawnPage.GET_STARTED.value
    entries = (
        *(NavEntry(label=page.value, page=page) for page in DrawnPage),
        *(NavEntry(label=doc, doc=doc) for doc in docs),
    )
    group = NavGroup(label="All", entries=entries)
    cards = tuple(c.model_copy(update={"doc": start}) for c in config.front.cards)
    steps = tuple(
        step.model_copy(update={"doc": start}) for step in config.get_started.steps
    )
    return config.model_copy(
        update={
            "nav": (NavSection(label="Everything", groups=(group,)),),
            "front": config.front.model_copy(update={"cards": cards}),
            "get_started": config.get_started.model_copy(update={"steps": steps}),
        }
    )


@pytest.mark.unit
class TestTheRealSite:
    """What `make website` writes."""

    def test_every_page_of_the_menu_is_written(self, site: Path) -> None:
        """Each page site.yaml lists is there, and so is the front page.

        Args:
            site: The built site.
        """
        listed = {entry.out for entry in load_config().entries}
        assert not [
            name for name in {*listed, "index.html"} if not (site / name).is_file()
        ]

    def test_every_page_links_to_the_standard(self, site: Path) -> None:
        """The top bar leads to the MIRI Standard's own site from any page.

        Args:
            site: The built site.
        """
        link = f'<a class="btn-secondary standard" href="{load_config().standard}">'
        pages = site.rglob("*.html")
        assert not [page.name for page in pages if link not in page.read_text("utf-8")]

    def test_the_commands_are_all_there(self, site: Path) -> None:
        """The reference has an entry for every command miri has.

        Args:
            site: The built site.
        """
        text = "".join(p.read_text("utf-8") for p in site.glob("commands-*.html"))
        assert not [name for name in miri.commands if f'<h2 id="{name}">' not in text]
        assert "Args:" not in text

    def test_the_mcp_tools_are_all_there(self, site: Path) -> None:
        """The tools page has an entry for every tool either server serves.

        Args:
            site: The built site.
        """
        text = (site / DrawnPage.MCP_TOOLS.out).read_text("utf-8")
        names = [tool.name for tool in CONTEXT_TOOLS]
        names += [tool.name for tool in PRODUCER_TOOLS]
        assert not [name for name in names if f'<h3 id="{name}">' not in text]

    def test_the_changelog_opens_with_this_release(self, site: Path) -> None:
        """Every release is listed, the newest first.

        Args:
            site: The built site.
        """
        text = (site / DrawnPage.CHANGELOG.out).read_text("utf-8")
        places = [text.index(f">{release.version}</h2>") for release in RELEASES]
        assert places == sorted(places, reverse=True)

    def test_the_install_lines_name_this_version(self, site: Path) -> None:
        """The walk-through installs the version the site describes.

        Args:
            site: The built site.
        """
        text = (site / DrawnPage.GET_STARTED.out).read_text("utf-8")
        assert f"miri_py-{__version__}-py3-none-any.whl" in text
        assert "{version}" not in text

    def test_a_second_build_replaces_the_first(self, tmp_path: Path) -> None:
        """A page the last build wrote and this one does not is gone.

        Args:
            tmp_path: Pytest's folder.
        """
        out = tmp_path / "out"
        build(out)
        (out / "old.html").write_text("old", "utf-8")
        build(out)
        assert not (out / "old.html").exists()


@pytest.mark.unit
class TestWhatFailsTheBuild:
    """A site with something wrong in it is not written."""

    def test_a_folder_the_builder_did_not_write_is_left_alone(
        self, tmp_path: Path
    ) -> None:
        """`--out` on a folder with other files refuses instead of emptying it.

        Args:
            tmp_path: Pytest's folder.
        """
        kept = tmp_path / "mine.txt"
        kept.write_text("mine", "utf-8")
        assert main(["--out", str(tmp_path)]) == 1
        assert kept.read_text("utf-8") == "mine"

    def test_a_link_to_a_missing_file(self, docs: Path, tmp_path: Path) -> None:
        """The error names the page and the link.

        Args:
            docs: The docs folder.
            tmp_path: Pytest's folder.
        """
        (docs / PAGE).write_text("# Page\n\nSee [it](gone.md).\n", "utf-8")
        with pytest.raises(SiteError, match=r"page\.md: links to gone\.md"):
            build(tmp_path / "out", small_site(PAGE), docs)

    def test_a_link_to_a_missing_section(self, docs: Path, tmp_path: Path) -> None:
        """An anchor no heading has is an error too.

        Args:
            docs: The docs folder.
            tmp_path: Pytest's folder.
        """
        (docs / PAGE).write_text("# Page\n\nSee [it](page.md#gone).\n", "utf-8")
        with pytest.raises(SiteError, match="#gone"):
            build(tmp_path / "out", small_site(PAGE), docs)

    def test_a_listed_page_that_does_not_exist(self, docs: Path) -> None:
        """The menu is checked before anything is rendered.

        Args:
            docs: The docs folder.
        """
        assert small_site("gone.md").problems(docs) == [
            "site.yaml: docs/gone.md does not exist"
        ]

    def test_a_page_listed_twice(self, docs: Path) -> None:
        """Two entries for one page would write it twice.

        Args:
            docs: The docs folder.
        """
        (docs / PAGE).write_text("# Page\n", "utf-8")
        assert small_site(PAGE, PAGE).problems(docs) == [
            "site.yaml: page.html is listed twice"
        ]

    def test_a_command_in_no_group(self) -> None:
        """A new command has to be given a place on the site."""
        words = read_yaml(WEBSITE / COMMANDS_YAML, CommandWords)
        first, *rest = words.groups
        short = first.model_copy(update={"commands": first.commands[1:]})
        with pytest.raises(SiteError, match="init is in no group"):
            command_reference(words.model_copy(update={"groups": (short, *rest)}))


@pytest.mark.unit
class TestRendering:
    """How a docs page becomes a page of the site."""

    def test_links_notes_and_code(self, docs: Path, tmp_path: Path) -> None:
        """Links lead to the site or to GitHub, and MkDocs' notes and fences are drawn.

        Args:
            docs: The docs folder.
            tmp_path: Pytest's folder.
        """
        linked = ("install.md", "guides/getting-started-mcp.md")
        (docs / "guides").mkdir()
        for name in linked:
            (docs / name).write_text("# Linked from the front page\n", "utf-8")
        (docs / "sub").mkdir()
        (docs / "sub" / "other.md").write_text("# Other\n\n## Part\n", "utf-8")
        (docs / PAGE).write_text(
            "# Page\n\nThe lede.\n\n"
            "[other](sub/other.md#part), [source](../pyproject.toml), a <name>.\n\n"
            '!!! warning "Careful"\n\n    Read this.\n\n'
            "```bash\nmiri doctor\n```\n\n```mermaid\nflowchart LR\n```\n\n"
            "| A | B |\n|---|---|\n| 1 | 2 |\n",
            "utf-8",
        )
        build(tmp_path / "out", small_site(PAGE, "sub/other.md", *linked), docs)
        text = (tmp_path / "out" / "page.html").read_text("utf-8")
        assert '<p class="lede">The lede.</p>' in text
        assert 'href="sub/other.html#part"' in text
        assert "/blob/main/pyproject.toml" in text
        assert "a &lt;name&gt;." in text
        assert 'class="admonition warning"' in text
        assert '<pre class="miri-diagram">' in text
        assert "static/diagrams.js" in text
        assert '<div class="tablewrap"><table>' in text

    def test_a_drawn_table_gets_the_font_that_lines_it_up(
        self, docs: Path, tmp_path: Path
    ) -> None:
        """A block with box-drawing characters is marked, and other output is not.

        Args:
            docs: The docs folder.
            tmp_path: Pytest's folder.
        """
        (docs / PAGE).write_text(
            '# Page\n\nThe lede.\n\nThe "Since" block.\n\n'
            "```text\n┌──┐\n└──┘\n```\n\n```text\nplain\n```\n",
            "utf-8",
        )
        linked = ("install.md", "guides/getting-started-mcp.md")
        (docs / "guides").mkdir()
        for name in linked:
            (docs / name).write_text("# Linked from the front page\n", "utf-8")
        build(tmp_path / "out", small_site(PAGE, *linked), docs)
        text = (tmp_path / "out" / "page.html").read_text("utf-8")
        assert text.count('<div class="codeblock drawn">') == 1
        assert text.count('<div class="codeblock">') == 1
        assert "\u201cSince\u201d" in text

    @pytest.mark.parametrize(
        ("block", "expected"),
        [
            ("Two\nlines.", HelpBlock("Two lines.")),
            ("\b\nTwo\nlines.", HelpBlock("Two lines.")),
            (
                "\b\nExamples:\n    miri a\n    miri b",
                HelpBlock("miri a\nmiri b", "Examples"),
            ),
        ],
    )
    def test_a_block_of_help(self, block: str, expected: HelpBlock) -> None:
        """Only a block with a heading of its own keeps its lines, under that heading.

        Args:
            block: The block in the docstring.
            expected: What the site shows.
        """
        assert HelpBlock.parse(block) == expected

    def test_a_repeated_heading_gets_its_own_id(self) -> None:
        """Two headings of one name do not share an anchor."""
        taken: set[str] = set()
        ids = [slug("Set it up: `now`", taken) for _ in range(2)]
        assert ids == ["set-it-up-now", "set-it-up-now_1"]

    def test_the_menu_opens_the_section_being_read(self) -> None:
        """A page's side menu holds its own section, with links back to the root."""
        config = load_config()
        here = frame(config, "guides/gate-your-release.html")
        current = [
            link.label for group in here.groups for link in group.links if link.current
        ]
        assert current == ["Gate your release"]
        assert here.root == "../"
        assert here.previous is not None
        assert here.previous.href == "check-before-you-push.html"
