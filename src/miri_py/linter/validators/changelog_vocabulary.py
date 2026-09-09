"""The words this validator looks for in changelog prose.

Twenty-three lines of `changelog_validator` tested a bare string against
lowercased text — `"metadata" in text`, `"agent" in text`, `"breaking" in
change.lower()` — and the same words appeared in several of them. A word
spelled at each site is one that can be misspelled at one site, and the
question "does this text mention both of these" was written out five
times in a single constructor.

The vocabulary is named here and the questions are asked of
`ChangelogProse`, which lowercases once instead of at every comparison.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field


class Topic(StrEnum):
    """A word whose presence in changelog prose signals a concern.

    Matched as a lowercase substring, which is why `AI` is a real risk:
    it appears inside "maintain", "detail" and "chain". Callers that ask
    about it should say so deliberately — see `ChangelogProse.mentions`.
    """

    MIGRATION = "migration"
    GUIDE = "guide"
    METADATA = "metadata"
    SCHEMA = "schema"
    FORMAT = "format"
    BREAKING = "breaking"
    BREAKING_CHANGE = "breaking change"
    API = "api"
    AGENT = "agent"
    AI = "ai"
    COMPATIBLE = "compatible"
    UPGRADE = "upgrade"
    SCRIPT = "script"
    AUTOMATION = "automation"
    MIRI = "miri"


class ChangelogTool(StrEnum):
    """Changelog-management tools, detected by name in project files."""

    TOWNCRIER = "towncrier"
    BUMPVERSION = "bumpversion"
    BUMP2VERSION = "bump2version"
    SETUPTOOLS_SCM = "setuptools_scm"
    SETUPTOOLS_SCM_HYPHEN = "setuptools-scm"


PYPROJECT: Final[str] = "pyproject.toml"
SETUP_CFG: Final[str] = "setup.cfg"
BUMPVERSION_CFG: Final[str] = ".bumpversion.cfg"


class ToolSignature(BaseModel):
    """How one changelog tool announces itself in a project.

    Detection was three near-identical blocks that each opened a file,
    searched for a marker and set a flag — and `pyproject.toml` was read
    three times over. Which files a tool is looked for in is data here,
    so the reader does the opening once.

    Attributes:
        name: The key this tool is reported under.
        config_files: Where it declares itself, in the order searched.
        markers: The spellings that count as a declaration. Some tools
            are written more than one way — `setuptools_scm` and
            `setuptools-scm` are the same tool.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="")
    config_files: tuple[str, ...] = Field(default_factory=tuple)
    markers: tuple[ChangelogTool, ...] = Field(default_factory=tuple)

    def declared_in(self, content: str) -> bool:
        """Whether this file's text declares the tool.

        Args:
            content: The config file's text.

        Returns:
            True when any of its spellings appears.
        """
        return any(str(marker) in content for marker in self.markers)


# The tools detected, and where each is looked for. `towncrier` and
# `setuptools_scm` are pyproject-only; `bumpversion` also configures
# itself in a cfg file.
TOOL_SIGNATURES: Final[tuple[ToolSignature, ...]] = (
    ToolSignature(
        name="towncrier",
        config_files=(PYPROJECT,),
        markers=(ChangelogTool.TOWNCRIER,),
    ),
    ToolSignature(
        name="bumpversion",
        config_files=(BUMPVERSION_CFG, SETUP_CFG, PYPROJECT),
        markers=(ChangelogTool.BUMPVERSION, ChangelogTool.BUMP2VERSION),
    ),
    ToolSignature(
        name="setuptools_scm",
        config_files=(PYPROJECT,),
        markers=(
            ChangelogTool.SETUPTOOLS_SCM,
            ChangelogTool.SETUPTOOLS_SCM_HYPHEN,
        ),
    ),
)


class ChangelogProse(BaseModel):
    """Changelog text, lowercased once and asked about by topic.

    Every caller was writing `"word" in something.lower()`, which
    lowercases the whole document again per comparison and puts the
    vocabulary at the call site.

    Attributes:
        text: The prose, already lowercased.
    """

    model_config = ConfigDict(frozen=True)

    text: str = Field(default="")

    @classmethod
    def of(cls, raw: str) -> ChangelogProse:
        """Prepare prose for asking about.

        Args:
            raw: The text as written.

        Returns:
            The lowercased prose.
        """
        return cls(text=raw.lower())

    @classmethod
    def joining(cls, parts: Iterable[str]) -> ChangelogProse:
        """Prose assembled from many fragments.

        Args:
            parts: The strings to join with spaces.

        Returns:
            The lowercased prose.
        """
        return cls.of(" ".join(parts))

    def mentions(self, *topics: Topic) -> bool:
        """Whether every named topic appears.

        Args:
            *topics: The words that must all be present.

        Returns:
            True when the prose mentions all of them.
        """
        return all(str(topic) in self.text for topic in topics)

    def mentions_any(self, *topics: Topic) -> bool:
        """Whether at least one named topic appears.

        Args:
            *topics: The words, any of which will do.

        Returns:
            True when the prose mentions at least one.
        """
        return any(str(topic) in self.text for topic in topics)
