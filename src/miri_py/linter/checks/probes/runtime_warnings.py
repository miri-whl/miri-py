"""MIRI-PY-035 probe: do deprecated interfaces actually warn at runtime.

Standard library only, and no work at import time -- see the package
docstring for why both rules hold.
"""

from __future__ import annotations

import contextlib
import importlib
import json
import types
import warnings
from typing import Final

#: Reported when no prefix of the dotted name is an importable module.
DETAIL_NO_MODULE_PREFIX: Final[str] = "unresolvable: no importable module prefix"

#: Reported when the interface resolved but stayed silent.
DETAIL_NO_WARNING: Final[str] = "no DeprecationWarning emitted"

#: Prefix for the reason an attribute walk failed part-way.
DETAIL_UNRESOLVABLE_PREFIX: Final[str] = "unresolvable: "


def _import_longest_prefix(
    qualified: str,
) -> tuple[types.ModuleType | None, list[str]]:
    """Split a dotted name into the module that imports and the rest.

    `pkg.mod.Class.method` imports `pkg.mod` and leaves `Class.method` to
    be walked as attributes; `rpartition` would try to import
    `pkg.mod.Class` instead.

    Args:
        qualified: A fully dotted interface name.

    Returns:
        The longest importable module prefix and the trailing attribute
        names, or `(None, [])` when no prefix imports.
    """
    parts = qualified.split(".")
    for cut in range(len(parts), 0, -1):
        try:
            module = importlib.import_module(".".join(parts[:cut]))
        except Exception:
            continue
        return module, parts[cut:]
    return None, []


def _silence_reason(qualified: str) -> str | None:
    """Why one deprecated interface failed to warn, if it failed.

    Attribute access happens inside the recording context on purpose: PEP
    702 deprecations on module attributes and properties warn at access
    time, not at call time.

    Args:
        qualified: A fully dotted interface name marked deprecated.

    Returns:
        The reason it did not warn, or None when it warned as required.
    """
    module, attributes = _import_longest_prefix(qualified)
    if module is None:
        return DETAIL_NO_MODULE_PREFIX
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        target: object = module
        try:
            for attribute in attributes:
                target = getattr(target, attribute)
        except Exception as exc:
            return f"{DETAIL_UNRESOLVABLE_PREFIX}{exc}"
        if callable(target):
            # The warning fires before the body, so a call that raises has
            # already told us what we came to find out.
            with contextlib.suppress(Exception):
                target()
    if any(issubclass(w.category, DeprecationWarning) for w in caught):
        return None
    return DETAIL_NO_WARNING


def main(targets: list[str]) -> None:
    """Print the deprecated interfaces that did not warn.

    Args:
        targets: Fully dotted names the wheel marks deprecated.
    """
    silent = [
        [qualified, reason]
        for qualified in targets
        if (reason := _silence_reason(qualified)) is not None
    ]
    print(json.dumps(silent))
