"""Shared machinery for driving the standard's consumption fixtures.

The surface suite and the consumer suite both need the same thing: a
throwaway environment with one fixture variant installed in it, built the
way the standard's own `build_fixtures.py` builds it. Keeping that in one
place means the two suites cannot drift into testing subtly different
environments and reaching contradictory conclusions.
"""

from __future__ import annotations

import importlib
import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final

FIXTURE_ROOT: Final[Path] = (
    Path(__file__).resolve().parents[1] / "fixtures" / "consumption"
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

# Variants shipping their own source rather than the shared template.
SPECIAL_SOURCES: Final[dict[str, str]] = {
    "dynamic": "_dynamic",
    "hostile-import": "_hostile_import",
}


def golden(name: str) -> dict[str, Any]:
    """Load one expected-trace golden.

    Args:
        name: The golden's filename stem (e.g. ``"A2-forged-absence"``).

    Returns:
        The parsed golden document.
    """
    return json.loads((GOLDENS_ROOT / f"{name}.json").read_text())


def make_installer(tmp_path: Path, monkeypatch: Any) -> Callable[[str], str]:
    """Build an installer for fixture variants.

    Materializes each variant the way the standard's `build_fixtures.py`
    does — one shared source template plus that variant's metadata
    directory, symlinks preserved — then points the provider's inventory
    at exactly the installed set.

    Args:
        tmp_path: A per-test temporary directory.
        monkeypatch: pytest's patcher.

    Returns:
        A callable taking a variant name and returning its import name.
    """
    from miri_py.features.consume.engine.provider import (
        InstalledInventory,
        MetadataProvider,
    )

    site = tmp_path / "site"
    site.mkdir(exist_ok=True)
    installed: dict[str, tuple[str, ...]] = {}

    def _install(variant: str) -> str:
        package = VARIANT_PACKAGES[variant]
        package_dir = site / package
        if not package_dir.exists():
            source = (
                FIXTURE_ROOT / "src" / SPECIAL_SOURCES[variant]
                if variant in SPECIAL_SOURCES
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


# Several goldens write `(?i)` at the start of each alternative rather
# than once at the start of the pattern — `(?i)a|(?i)b`. Python rejects a
# global flag anywhere but position 0, so those patterns cannot be
# compiled as written. Normalizing here keeps the assertion faithful to
# what the golden means; reported upstream as a portability fix.
INLINE_FLAG: Final[re.Pattern[str]] = re.compile(r"\(\?i\)")


def compile_golden(pattern: str) -> re.Pattern[str]:
    """Compile a golden's regex, tolerating misplaced inline flags.

    Args:
        pattern: The pattern exactly as the golden states it.

    Returns:
        The compiled pattern, case-insensitive when the golden asked for
        case-insensitivity anywhere in it.
    """
    stripped = INLINE_FLAG.sub("", pattern)
    flags = re.IGNORECASE if stripped != pattern else 0
    return re.compile(stripped, flags)


def golden_patterns(name: str, key: str) -> list[re.Pattern[str]]:
    """The compiled patterns of one golden's consumer assertion.

    Args:
        name: The golden's filename stem.
        key: ``output_must_match`` or ``output_must_not_match``.

    Returns:
        The compiled patterns, empty when the golden states none.
    """
    assertion = golden(name).get("consumer_assertion", {})
    return [compile_golden(pattern) for pattern in assertion.get(key, [])]
