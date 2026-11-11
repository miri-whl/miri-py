"""Our runtime pins decide which environments can hold miri at all.

Reported as AE1. `pathspec >=0.11.1,<0.12` and `rich >=13,<14` kept
miri out of both environments that wanted it:

- The SDK producer could not add miri to its Poetry environment,
  because mypy and yamllint there need `pathspec >=1.0`. So its MIRI
  build stayed opt-in and the wheel it publishes ships no metadata at
  all.
- The consuming engine could not add it either, because it runs `rich`
  14. That is why the plugin's launcher found no miri in their
  virtualenv, which they had already reported as C10.

`pathspec` was the worse of the two: a declared runtime dependency
that **nothing in this package imports**. An upper bound on a library
we never call cost us a publisher's whole metadata story.

A linter that cannot be installed beside the tools it is meant to run
with is not a linter anyone runs, so these are tested rather than
left to review.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Final

import pytest

PYPROJECT: Final[Path] = Path(__file__).resolve().parents[2] / "pyproject.toml"

#: Runtime dependencies we must not cap below the current major,
#: because the environments that want miri already run these.
#: `rich` is the CLI's renderer and the engine runs 14; capping at
#: `<14` excluded it.
MUST_ADMIT: Final[dict[str, str]] = {"rich": "14"}

#: Runtime dependencies that must not be declared at all, because no
#: module imports them. Re-adding one re-adds its upper bound to every
#: environment that installs miri.
MUST_NOT_DECLARE: Final[frozenset[str]] = frozenset({"pathspec"})

#: Where a runtime import would have to appear for a dependency to be
#: genuinely needed.
SOURCE_ROOTS: Final[tuple[Path, ...]] = (
    PYPROJECT.parent / "src",
    PYPROJECT.parent / "miri-framework" / "src",
)


def _runtime_dependencies() -> dict[str, str]:
    """The project's declared runtime dependencies.

    Returns:
        Distribution name to the raw specifier, lowercased names.

    Raises:
        AssertionError: When the dependency table is missing.
    """
    with PYPROJECT.open("rb") as handle:
        declared = tomllib.load(handle)
    requirements = declared.get("project", {}).get("dependencies")
    assert requirements, "pyproject declares no [project].dependencies"
    found: dict[str, str] = {}
    for requirement in requirements:
        name = re.split(r"[<>=!~\[ @]", requirement, maxsplit=1)[0]
        found[name.strip().lower()] = requirement
    return found


@pytest.mark.unit
class TestAPinIsAPlaceMiriCannotGo:
    """Each pin is a claim about where this tool may be installed."""

    def test_nothing_unimported_is_declared(self) -> None:
        """A dependency we never call still caps the installing project.

        `pathspec` was declared `<0.12` and imported zero times. The
        SDK producer needed `>=1.0` for mypy and yamllint, so miri
        could not join that environment and the wheel it ships carries
        no agent metadata.
        """
        declared = _runtime_dependencies()

        offenders = sorted(MUST_NOT_DECLARE & set(declared))
        assert not offenders, (
            f"declared but imported nowhere: {offenders}. An upper bound on a "
            "library this package never calls is an environment it cannot be "
            "installed into (AE1)."
        )

    @pytest.mark.parametrize(("name", "major"), sorted(MUST_ADMIT.items()))
    def test_the_current_major_is_admitted(self, name: str, major: str) -> None:
        """A cap below what the callers already run excludes them.

        Args:
            name: The distribution.
            major: The major version that must satisfy our specifier.
        """
        specifier = _runtime_dependencies().get(name)
        assert specifier, f"{name} is no longer declared; update this test"

        upper = re.search(r"<\s*(\d+)", specifier)
        assert upper is None or int(upper.group(1)) > int(major), (
            f"{specifier!r} excludes {name} {major}, which the consuming "
            f"engine runs. Capping below a caller's current major is why "
            f"AE1 was filed."
        )

    @pytest.mark.parametrize("name", sorted(MUST_NOT_DECLARE))
    def test_the_unimported_dependency_really_is_unimported(self, name: str) -> None:
        """The premise of the rule above, asserted rather than assumed.

        If a module ever does import it, this fails and the rule has to
        be revisited deliberately instead of the import breaking at run
        time.

        Args:
            name: The distribution that should appear in no import.
        """
        pattern = re.compile(rf"^\s*(?:import {name}|from {name}[. ])", re.M)
        importers = [
            source
            for root in SOURCE_ROOTS
            for source in root.rglob("*.py")
            if pattern.search(source.read_text(encoding="utf-8"))
        ]

        assert not importers, (
            f"{name} is imported by {[str(p) for p in importers]}, so it is a "
            "real dependency after all and MUST_NOT_DECLARE is wrong."
        )
