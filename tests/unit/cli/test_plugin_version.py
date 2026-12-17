"""The plugin's version has to move when the project's does.

Reported as miri-py #53: the v0.8.1 tag shipped
`plugins/miri/.claude-plugin/plugin.json` saying `0.7.2`. The plugin
README tells users that `claude plugin update` compares versions, so a
plugin change released without a version bump never reaches anyone who
already installed it.

It had drifted two releases, and nothing guarded it. Bumping the number
resets the clock and fixes nothing, so this is the guard: the plugin
version and the packaged version are one fact, and a release that moves
one without the other fails here rather than shipping.

The plugin is distributed from this repository as a Claude Code
marketplace, so its version is not independent. The marketplace entry
declares it a third time, and that copy sat at 0.7.2 through four
releases because only `plugin.json` was checked. If the two ever need to
diverge, this test is the place to say why.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py._version import package_version

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
PLUGIN_MANIFEST: Final[Path] = (
    REPO_ROOT / "plugins" / "miri" / ".claude-plugin" / "plugin.json"
)
MARKETPLACE: Final[Path] = REPO_ROOT / ".claude-plugin" / "marketplace.json"


@pytest.mark.unit
class TestThePluginVersionTracksTheRelease:
    """#53: a plugin update nobody can receive is not an update."""

    def test_the_manifest_exists_where_the_marketplace_points(self) -> None:
        """A guard on the path, so the one below cannot pass vacuously.

        If the plugin moves and this file does not follow, a test
        reading a missing manifest would be the next silent failure.
        """
        assert PLUGIN_MANIFEST.is_file(), f"{PLUGIN_MANIFEST} is missing"

        marketplace = json.loads(MARKETPLACE.read_text())
        sources = [entry["source"] for entry in marketplace["plugins"]]

        assert "./plugins/miri" in sources, sources

    def test_the_plugin_version_matches_the_packaged_version(self) -> None:
        """One fact, declared twice, so the two must agree.

        Read from the installed distribution rather than parsed out of
        `pyproject.toml`, which is what `miri --version` reports and
        what a user compares against.
        """
        declared = json.loads(PLUGIN_MANIFEST.read_text())["version"]

        assert declared == package_version(), (
            f"plugin.json says {declared} and the package is "
            f"{package_version()}; a plugin change released without a "
            f"version bump never reaches an installed copy (miri-py #53)"
        )

    def test_the_marketplace_entry_matches_the_packaged_version(self) -> None:
        """The third declaration of the same fact.

        `.claude-plugin/marketplace.json` names a version for the plugin
        too, and a host reading the marketplace sees that one. It stayed
        at 0.7.2 while `plugin.json` moved to 0.11.2, because the test
        above read only `plugin.json`.
        """
        marketplace = json.loads(MARKETPLACE.read_text())
        entry = next(
            plugin
            for plugin in marketplace["plugins"]
            if plugin["source"] == "./plugins/miri"
        )

        assert entry["version"] == package_version(), (
            f"marketplace.json says {entry['version']} and the package is "
            f"{package_version()}; the marketplace and the plugin manifest "
            f"must announce the same release"
        )
