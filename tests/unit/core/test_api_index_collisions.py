"""A name defined in two modules must still be reachable.

`api_index` was keyed by bare symbol name, so a name defined in two
modules kept one entry and the other was lost. One reporter ships 439
endpoint modules each defining `sync`, and measured about 1,760
definitions absent from their manifest. Nothing said so: the manifest
validated and the checks passed. Measured the same way on our own wheel,
13 names collided and 27 definitions went missing.

0.8.0 gave the key space somewhere to put the loser. A `module`-typed
entry carries its public members under `members`, so "a name defined in
many modules keeps one entry per module rather than one entry in total".
These tests hold the generator to that, and the control holds it to not
emitting a module entry where nothing collided — the index is a routing
map, and one entry per module for a package with no collisions is a
census nobody asked for.

Until 0.8.0 this file asserted that the loss was COUNTED, which was all
the key space allowed. The count survives as a note, because a producer
whose package has this shape should know it does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.generate.engine.generator import MetadataGenerator

PACKAGE: Final[str] = "cp"

MODULE_SOURCE: Final[str] = (
    '"""A module."""\n\n\ndef sync(x: int) -> int:\n'
    '    """Endpoint.\n\n    Args:\n        x: In.\n\n'
    '    Returns:\n        Out.\n    """\n    return x\n'
)


def _project(root: Path, modules: tuple[str, ...]) -> Path:
    """A package whose modules all define the same name.

    Args:
        root: Where to build it.
        modules: Submodule names, each defining `sync`.

    Returns:
        The project root.
    """
    package = root / PACKAGE
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text('"""Pkg."""\n')
    for name in modules:
        (package / name).mkdir(parents=True, exist_ok=True)
        (package / name / "__init__.py").write_text(MODULE_SOURCE)
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "{PACKAGE}"\nversion = "1.0.0"\n'
        f'requires-python = ">=3.11"\n'
    )
    return root


def _index(project: Path) -> dict:
    """Generate the manifest and read its index back.

    Args:
        project: The project root to generate for.

    Returns:
        The `api_index` object as written.
    """
    generator = MetadataGenerator(project)
    generator.generate_sdk_manifest()
    document = json.loads(
        (generator.output_dir / "sdk-manifest.json").read_text(encoding="utf-8")
    )
    return document["api_index"]


@pytest.mark.unit
class TestACollisionIsCarried:
    """Every colliding definition keeps a way to be named."""

    def test_each_module_keeps_its_own_entry(self, tmp_path: Path) -> None:
        """Three modules define `sync`; all three are addressable."""
        index = _index(_project(tmp_path / "many", ("aaa", "bbb", "ccc")))

        for module in ("aaa", "bbb", "ccc"):
            key = f"{PACKAGE}.{module}"
            assert key in index, f"{key} has no module entry: {sorted(index)}"
            assert index[key]["type"] == "module"
            assert "sync" in index[key]["members"], key

    def test_the_bare_key_is_kept(self, tmp_path: Path) -> None:
        """Adding module entries must not move what consumers read.

        Dotted keys were added backward-compatibly on purpose — "bare-
        name lookup is unaffected and no existing consumer migrates" —
        so a producer regenerating against 0.8.0 must not drop the key
        every reader before it was written against.
        """
        index = _index(_project(tmp_path / "bare", ("aaa", "bbb")))

        assert "sync" in index
        assert index["sync"]["type"] == "function"

    def test_the_collision_is_still_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A producer learns their package has this shape.

        Nothing is lost any more, so the note is information rather
        than a warning; it still has to name the name, because a count
        with no name sends a producer looking blind.
        """
        _index(_project(tmp_path / "named", ("aaa", "bbb")))

        reported = capsys.readouterr().err
        assert "sync" in reported, reported
        assert "defined in more than one module" in reported, reported


@pytest.mark.unit
class TestNoCollisionIsSilent:
    """The control. A note on every run would be ignored by week two."""

    def test_a_package_without_collisions_reports_nothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """One module, one definition, nothing to say."""
        _index(_project(tmp_path / "clean", ("only",)))

        assert "defined in more than one module" not in capsys.readouterr().err

    def test_a_package_without_collisions_gets_no_module_entry(
        self, tmp_path: Path
    ) -> None:
        """A module entry where nothing collided is a census.

        `api_index` is "a routing map, not an inventory" (Agent
        Metadata §5.4), and `sync` already routes. Emitting
        `cp.only` beside it would double every package's index for no
        name a consumer could not already reach.
        """
        index = _index(_project(tmp_path / "quiet", ("only",)))

        assert [key for key, entry in index.items() if entry["type"] == "module"] == []
