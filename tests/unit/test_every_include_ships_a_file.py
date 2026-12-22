"""An `include` line in `pyproject.toml` that matches nothing is dead, and nothing says so.

`poetry build` stays silent about an include pattern that matches no file, so
a line written for a folder that later moved keeps passing every build. Six
lines did: three named a `data/` folder and a `bindings.yaml` that the score
engine no longer has, and three globbed `templates/**/*.md`, `*.toml` and
`*.json` when every template ends in `.tmpl`. A dead line costs nothing on its
own. It does hide the next mistake, because a reader takes the list as what the
wheel ships.

Two lines are exempt. The agent-metadata documents are written by
`miri build` and are gitignored (MIRI-PY-011 wants them stamped at build
time), so a fresh checkout has none.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Final

import pytest

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
PYPROJECT: Final[Path] = ROOT / "pyproject.toml"
#: Include patterns whose files exist only after `miri build` writes them.
WRITTEN_AT_BUILD: Final[frozenset[str]] = frozenset(
    {
        "src/miri_py/agent-metadata/*.json",
        "src/miri_py/agent-metadata/*.md",
    }
)


def _include_patterns() -> list[str]:
    """Every pattern in `[tool.poetry].include`, as written.

    Returns:
        Each include's path, whether it is a bare string or a table with
        a `path` key.
    """
    with PYPROJECT.open("rb") as handle:
        poetry = tomllib.load(handle)["tool"]["poetry"]
    return [
        entry["path"] if isinstance(entry, dict) else entry
        for entry in poetry.get("include", [])
    ]


@pytest.mark.unit
class TestEveryIncludeShipsAFile:
    """The include list says what the wheel carries, so each line must match."""

    def test_every_include_matches_a_file(self) -> None:
        """Each pattern not written at build time finds at least one file."""
        dead = [
            pattern
            for pattern in _include_patterns()
            if pattern not in WRITTEN_AT_BUILD and not list(ROOT.glob(pattern))
        ]
        assert not dead, (
            f"these include lines in pyproject.toml match no file: {dead}. "
            f"Remove them, or point them at where the files moved."
        )

    def test_every_exemption_is_still_an_include(self) -> None:
        """An exemption for a line that is gone would hide nothing, and mislead."""
        stale = sorted(WRITTEN_AT_BUILD - set(_include_patterns()))
        assert not stale, (
            f"WRITTEN_AT_BUILD names patterns pyproject.toml no longer has: "
            f"{stale}. Remove them from the exemption."
        )
