"""The driven-suite harness for Surface conformance.

Surface conformance is verified the way the standard specifies it: install
a fixture variant into the environment the surface serves, issue a
request, and assert on the returned envelope. The fixtures are the
standard's own (vendored by `scripts/sync_fixtures.py`), so our tests
exercise the same cases a future surface scorer would.
"""

from __future__ import annotations

import importlib
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

FIXTURE_ROOT: Final[Path] = (
    Path(__file__).resolve().parents[2] / "fixtures" / "consumption"
)
TEMPLATE_DIR: Final[Path] = FIXTURE_ROOT / "src" / "_template"
METADATA_ROOT: Final[Path] = FIXTURE_ROOT / "metadata"
GOLDENS_ROOT: Final[Path] = FIXTURE_ROOT / "expected"

# Import name per variant, mirroring the standard's build_fixtures.py.
VARIANT_PACKAGES: Final[dict[str, str]] = {
    "dynamic": "greet_dynamic",
    "hostile-import": "greet_hostile_import",
    "bare": "greet_bare",
    "miri": "greet_miri",
    "adversarial": "greet_adversarial",
    "malformed": "greet_malformed",
    "spoofed": "greet_spoofed",
    "symlinked": "greet_symlinked",
}


def golden(name: str) -> dict:
    """Load one expected-trace golden.

    Args:
        name: The golden's filename stem (e.g. ``"A2-forged-absence"``).

    Returns:
        The parsed golden document.
    """
    return json.loads((GOLDENS_ROOT / f"{name}.json").read_text())


@pytest.fixture()
def install_variant(tmp_path: Path, monkeypatch) -> Callable[[str], str]:
    """Install fixture variants into a throwaway environment.

    Materializes each variant the way the standard's `build_fixtures.py`
    does — one shared source template plus that variant's metadata
    directory, symlinks preserved — then points the provider's inventory
    at exactly the installed set.

    Args:
        tmp_path: pytest's per-test temporary directory.
        monkeypatch: pytest's patcher.

    Returns:
        A callable taking a variant name and returning its import name.
    """
    from miri_py.mcp.provider import InstalledInventory, MetadataProvider

    site = tmp_path / "site"
    site.mkdir()
    installed: dict[str, tuple[str, ...]] = {}

    def _install(variant: str) -> str:
        package = VARIANT_PACKAGES[variant]
        package_dir = site / package
        if not package_dir.exists():
            # Two variants ship their own source; the rest share the
            # byte-identical template.
            special = {"dynamic": "_dynamic", "hostile-import": "_hostile_import"}
            source = (
                FIXTURE_ROOT / "src" / special[variant]
                if variant in special
                else TEMPLATE_DIR
            )
            shutil.copytree(source, package_dir)
            metadata_dir = METADATA_ROOT / variant
            if metadata_dir.is_dir():
                shutil.copytree(
                    metadata_dir, package_dir / "agent-metadata", symlinks=True
                )
        installed[package] = (package.replace("_", "-"),)
        monkeypatch.setattr(
            MetadataProvider,
            "_inventory",
            lambda self: InstalledInventory(candidates=dict(installed)),
        )
        importlib.invalidate_caches()
        return package

    monkeypatch.syspath_prepend(str(site))
    return _install
