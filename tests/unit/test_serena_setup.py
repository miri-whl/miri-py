"""miri-py uses the Serena setup that house-rules ships, as it ships it."""

from pathlib import Path
from typing import Final

import pytest
from house_rules.serena.shared import CLAUDE_SETTINGS, HOOKS, SKILL_FILE, shipped

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
SHARED_CONFIG: Final[str] = ".serena/project.yml"


@pytest.mark.unit
class TestTheSharedSetup:
    """The files everyone gets are current, and name no one's machine."""

    def test_the_skill_is_the_shipped_one(self) -> None:
        """`house-rules serena init --update` refreshes it."""
        assert (ROOT / SKILL_FILE).read_text("utf-8") == shipped("SKILL.md")

    def test_both_hooks_are_the_shipped_ones(self) -> None:
        """Claude Code runs the commands this version of house-rules has."""
        settings = (ROOT / CLAUDE_SETTINGS).read_text("utf-8").replace('\\"', '"')

        for group in HOOKS:
            assert group.hooks[0].command in settings

    @pytest.mark.parametrize("path", [SHARED_CONFIG, CLAUDE_SETTINGS])
    def test_no_home_folder_is_named(self, path: str) -> None:
        """A path into someone's home folder would work for them alone.

        Args:
            path: The shared file.
        """
        text = (ROOT / path).read_text("utf-8")

        assert "/Users/" not in text
        assert "/home/" not in text
