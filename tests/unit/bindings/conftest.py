"""Loading the Claude Code binding for test.

The binding lives in `bindings/claude-code/hooks/` rather than in the
package, because it is shipped as a Claude Code plugin and runs under
whatever interpreter the host provides — not necessarily one with
`miri_py` importable. That is deliberate, and it is also why it cannot
simply be imported by name here.

Loading it by path keeps the tests honest about what is being tested: the
files as the plugin actually ships them, not a copy that happens to live
somewhere importable.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest

BINDING_ROOT: Final[Path] = (
    Path(__file__).resolve().parents[3] / "bindings" / "claude-code" / "hooks"
)


def _load(name: str) -> ModuleType:
    """Import one binding module from its shipped location.

    Args:
        name: The module's file stem.

    Returns:
        The loaded module.
    """
    # The adapter imports `manifests` as a sibling, which is how it
    # resolves at runtime with the hooks directory on sys.path.
    if str(BINDING_ROOT) not in sys.path:
        sys.path.insert(0, str(BINDING_ROOT))
    spec = importlib.util.spec_from_file_location(name, BINDING_ROOT / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def manifests() -> ModuleType:
    """The manifest-recognition module.

    Returns:
        The loaded module.
    """
    return _load("manifests")


@pytest.fixture(scope="session")
def adapter() -> ModuleType:
    """The Claude Code adapter.

    Returns:
        The loaded module.
    """
    _load("manifests")
    return _load("miri_trigger")
