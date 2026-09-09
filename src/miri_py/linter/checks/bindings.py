"""Loader for the check-implementation bindings (bindings.yaml).

The standard's check definitions are vendored verbatim and cannot carry
implementation details (their schema forbids extra keys, and the mirror is
content-hashed). The binding between a check ID and the callable implementing
it is therefore miri-py's own data, declared in ``bindings.yaml`` next to this
module and resolved here.

Every binding is verified at load time — unknown check IDs, withdrawn checks,
unimportable modules, and non-callable targets all raise — so a stale binding
can never rot silently the way the legacy rule engine's ``validator_class``
references did.
"""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module, resources
from typing import Final

import yaml

from .constants import KEY_BINDINGS
from .registry import CheckRegistry

BINDINGS_FILENAME: Final[str] = "bindings.yaml"


class BindingError(Exception):
    """A binding references an unknown check or an unresolvable callable."""


def _resolve(dotted_path: str) -> Callable[..., object]:
    """Resolve a ``module:function`` path to a callable.

    Args:
        dotted_path: Importable module path and attribute, colon-separated.

    Returns:
        The resolved callable.

    Raises:
        BindingError: On malformed paths, unimportable modules, missing
            attributes, or non-callable targets.
    """
    module_name, separator, attribute = dotted_path.partition(":")
    if not separator or not attribute:
        raise BindingError(f"binding {dotted_path!r} is not in 'module:function' form")
    try:
        module = import_module(module_name)
    except ImportError as exc:
        raise BindingError(f"binding module {module_name!r} not importable: {exc}")
    try:
        target = getattr(module, attribute)
    except AttributeError:
        raise BindingError(
            f"binding {dotted_path!r}: {module_name!r} has no {attribute!r}"
        )
    if not callable(target):
        raise BindingError(f"binding {dotted_path!r} is not callable")
    bound: Callable[..., object] = target
    return bound


def load_bindings(registry: CheckRegistry) -> dict[str, Callable]:
    """Load and fully verify the implementation bindings.

    Args:
        registry: The vendored registry the bindings must be consistent with.

    Returns:
        A mapping of check ID to implementation callable. Checks absent from
        the mapping have no implementation yet and are the runner's job to
        skip honestly.

    Raises:
        BindingError: When the file is malformed, an ID is unknown or
            withdrawn, or a dotted path does not resolve.
    """
    text = (resources.files(__package__) / BINDINGS_FILENAME).read_text()
    document = yaml.safe_load(text)
    declared = document.get(KEY_BINDINGS) if isinstance(document, dict) else None
    if not isinstance(declared, dict):
        raise BindingError(
            f"{BINDINGS_FILENAME} must contain a {KEY_BINDINGS!r} mapping"
        )

    bindings: dict[str, Callable] = {}
    for check_id, dotted_path in declared.items():
        if check_id not in registry:
            raise BindingError(f"binding for unknown check id: {check_id}")
        if not registry.get(check_id).is_active:
            raise BindingError(f"binding for withdrawn check: {check_id}")
        bindings[check_id] = _resolve(str(dotted_path))
    return bindings


_bindings: dict[str, Callable] | None = None


def get_bindings(registry: CheckRegistry) -> dict[str, Callable]:
    """Process-wide binding table, loaded and verified on first use.

    Args:
        registry: The vendored registry to verify against.

    Returns:
        The singleton binding table for this process.
    """
    global _bindings
    if _bindings is None:
        _bindings = load_bindings(registry)
    return _bindings
