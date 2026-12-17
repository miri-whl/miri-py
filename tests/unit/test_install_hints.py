"""Nothing may tell a reader to install us from an index we are not on.

`docs/install.md` says it plainly: "miri-py is not yet publicly
available: it is not on PyPI, and the repository is private during
incubation." Five other places in the same distribution said
`pip install miri-py` or `uvx --from miri-py`.

Every one of them failed as written, which is the small half. The large
half is that `miri-py` is an UNREGISTERED name on PyPI, so whoever
registers it gets installed by all five. The riskiest was the MCP
server's runtime error, because an agent may act on it with no human
reading (reported by a producer against 0.8.3).

Two of the five were added by the change that was fixing a DIFFERENT
withheld-remedy defect, which is why this is a test and not a cleanup:
the remedy has to be checkable, not remembered.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

import pytest

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]

#: An install command naming our distribution as an index requirement.
#: A path, URL or `git+` source is fine and is what the real
#: instructions use, so the pattern requires the bare name.
FROM_AN_INDEX: Final[re.Pattern[str]] = re.compile(
    r"(?:pip install|uv pip install|uv tool install|--from)\s+"
    r"(?:--?[\w-]+(?:[= ]\S+)?\s+)*"
    # Trailing: anything but a name or path continuation, so a backtick,
    # quote, paren or line end all count while `miri_py-0.8.3-...whl`
    # and a longer distribution name do not.
    r"[\"']?miri[-_]py(?![\w./-])"
)

#: Where a reader or an agent meets an install instruction. The wheel
#: carries `src/`, and the plugin and bindings ship on their own.
SHIPPED: Final[tuple[str, ...]] = (
    "src",
    "plugins",
    "bindings",
    "docs",
    "README.md",
    "CONTRIBUTING.md",
)

SUFFIXES: Final[frozenset[str]] = frozenset({".py", ".md", ".json", ".yaml", ".yml"})


def _shipped_files() -> list[Path]:
    """Every shipped file that could carry an install instruction.

    Returns:
        Paths under the shipped roots, newest-first order irrelevant.
    """
    found: list[Path] = []
    for entry in SHIPPED:
        target = PROJECT_ROOT / entry
        if target.is_file():
            found.append(target)
            continue
        found.extend(
            path
            for path in target.rglob("*")
            if path.is_file() and path.suffix in SUFFIXES
        )
    return found


@pytest.mark.unit
class TestNoIndexInstallHints:
    """The instruction has to work, and has to name a source we control."""

    def test_nothing_tells_a_reader_to_install_from_an_index(self):
        """An unregistered name is a supply-chain hazard, not a typo."""
        offenders: list[str] = []
        for path in _shipped_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), start=1):
                if FROM_AN_INDEX.search(line):
                    offenders.append(
                        f"{path.relative_to(PROJECT_ROOT)}:{number}: {line.strip()}"
                    )
        assert not offenders, (
            "miri-py is not on PyPI and the name is unregistered, so these "
            f"install a package we do not control: {offenders}"
        )

    def test_the_pattern_catches_the_forms_that_shipped(self):
        """A guard that matches nothing guards nothing."""
        for shipped in (
            "`pip install miri-py` to serve package metadata.",
            "Requires `miri` on `PATH` (`pip install miri-py`). Then:",
            "uvx --from miri-py --with ./dist/x.whl miri score x.whl",
            "uv tool install miri-py",
        ):
            assert FROM_AN_INDEX.search(shipped), shipped

    def test_the_pattern_allows_a_real_source(self):
        """Paths, URLs and git refs are the documented instructions."""
        for fine in (
            'uv tool install --python 3.13 "git+https://github.com/miri-whl/miri-py.git@main"',
            "pip install ./miri_py-0.8.3-py3-none-any.whl",
            "uvx --python 3.13 --from ./miri_py-0.8.3-py3-none-any.whl miri score x.whl",
            "uvx --from <miri wheel> --with <wheel> miri score <wheel>",
        ):
            assert not FROM_AN_INDEX.search(fine), fine


@pytest.mark.unit
class TestComposedHints:
    """A static scan cannot see a string built from a constant.

    The scan above missed `cli/commands/update_cmd.py`, whose hint was
    an f-string over the distribution-name constant. It was the worst of
    the six: `check-update --json` is read by agents, and `install_hint`
    is a field designed to be acted on without a human looking.

    So the values that are composed are asserted here, by value, after
    import. A guard that only reads source text guards only the strings
    someone wrote out in full.
    """

    def test_the_upgrade_hint_names_a_source_we_control(self):
        """What `check-update --json` hands an agent must work."""
        from miri_py.features.meta.service.update import install_hint

        for hint in (install_hint("0.9.0"), install_hint("")):
            assert not FROM_AN_INDEX.search(hint), hint
            assert "github.com/miri-whl" in hint

    def test_the_upgrade_hint_names_a_tag_not_a_branch(self):
        """A moving branch installs whatever last landed on it.

        The hint said `@main` after 0.8.4 moved it off the unregistered
        PyPI name. An agent acting on that gets an unreleased commit,
        which is neither the version `latest` reports nor one anybody
        shipped (reported against 0.8.5).
        """
        from miri_py.features.meta.service.update import install_hint

        known = install_hint("0.9.0")
        assert "@v0.9.0" in known
        assert "@main" not in known

    def test_an_unreachable_manifest_names_no_version(self):
        """With no `latest`, a guessed tag would be an invention."""
        from miri_py.features.meta.service.update import install_hint

        unknown = install_hint("")
        assert "/releases" in unknown
        assert "@v" not in unknown

    def test_the_unprovisioned_blocker_names_no_distribution(self):
        """The remedy added in 0.8.3 pointed at the unregistered name."""
        from miri_py.features.score.engine.implementations._shared import _unprovisioned

        source = Path(_unprovisioned.__code__.co_filename).read_text(encoding="utf-8")
        body = source[source.index("def _unprovisioned") :]
        assert not FROM_AN_INDEX.search(body)
