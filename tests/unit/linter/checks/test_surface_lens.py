"""The symbol surface every other substance lens joins against."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Final

import pytest

from miri_framework.json_types import JsonObject
from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.substance_lenses import (
    SurfaceLens,
    docstring_coverage,
    surface_lens,
)

MANIFEST: Final[str] = "demo/agent-metadata/sdk-manifest.json"
SOURCE: Final[str] = "def run():\n    ...\n\n\nclass Tool:\n    ...\n"


def _surface(folder: Path, api_index: JsonObject | None = None) -> SurfaceLens:
    """The surface of a wheel that ships `run` and `Tool`.

    Args:
        folder: Where to write the wheel.
        api_index: What its sdk-manifest declares; no manifest when None.

    Returns:
        The surface.
    """
    wheel = folder / "demo-1.0.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("demo/__init__.py", SOURCE)
        archive.writestr(
            "demo-1.0.0.dist-info/METADATA",
            "Metadata-Version: 2.1\nName: demo\nVersion: 1.0.0\n",
        )
        if api_index is not None:
            archive.writestr(MANIFEST, json.dumps({"api_index": api_index}))
    context = WheelContext(wheel)
    return surface_lens(context, docstring_coverage(context))


@pytest.mark.unit
class TestSurfaceLens:
    """Declared symbols win, and the package's own stand in without them."""

    def test_without_a_manifest_the_packages_definitions_are_the_surface(
        self, tmp_path: Path
    ) -> None:
        """A wheel that never adopted MIRI still has something to cover."""
        surface = _surface(tmp_path)

        assert surface.names == {"run", "Tool"}
        assert not surface.declared
        assert surface.purpose_fraction == 0.0

    def test_declared_symbols_are_grouped_by_the_folder_they_live_in(
        self, tmp_path: Path
    ) -> None:
        """A method counts as its class, and a private symbol not at all."""
        surface = _surface(
            tmp_path,
            {
                "Client": {"file": "demo/net/client.py"},
                "Client.get": {"file": "demo/net/client.py"},
                "main": {"file": "cli.py"},
                "_hidden": {"file": "demo/net/client.py"},
            },
        )

        assert surface.declared
        assert surface.names == {"Client", "main"}
        assert surface.by_module == {"demo/net": {"Client"}, "(root)": {"main"}}

    def test_a_blank_purpose_does_not_count(self, tmp_path: Path) -> None:
        """Whitespace tells a reader nothing."""
        surface = _surface(
            tmp_path, {"run": {"purpose": "Runs it."}, "Tool": {"purpose": "  "}}
        )

        assert (surface.with_purpose, surface.index_entries) == (1, 2)
        assert surface.purpose_fraction == 0.5
