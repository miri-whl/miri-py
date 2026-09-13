"""MIRI-PY-036 probe: discovery functions and the manifest-to-surface clause.

Verifies that the required discovery functions are importable and return
coherent data, and that every sdk-manifest `api_index` entry resolves
against the installed package with parameters agreeing with the object's
real `inspect.signature` -- the manifest may not describe an API the
wheel does not ship.

Standard library only, and no work at import time -- see the package
docstring for why both rules hold.
"""

from __future__ import annotations

import importlib
import inspect
import json
import pathlib
import types
from collections.abc import Callable
from typing import Final, TypeAlias

#: One JSON value from the sdk-manifest. `core.json_types` declares the
#: same thing for the rest of the package; a probe cannot import it (see
#: the package docstring), so the alias is spelled again here rather than
#: leaving a bare `dict` in the signatures below.
JsonValue: TypeAlias = (
    "str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]"
)

#: One node of the manifest document: string keys, JSON values.
ManifestNode: TypeAlias = dict[str, JsonValue]

#: Spelled again from `checks.context.AGENT_METADATA_DIR`; a probe cannot
#: import `miri_py` (see the package docstring), so `test_probes.py`
#: pins this equal to it.
AGENT_METADATA_DIR: Final[str] = "agent-metadata"

#: Spelled again from `checks.constants.FILE_SDK_MANIFEST`, pinned equal
#: by the same test.
FILE_SDK_MANIFEST: Final[str] = "sdk-manifest.json"

#: The manifest key holding the index. Spelled again from
#: `checks.constants.FIELD_API_INDEX`, pinned equal by `test_probes.py`.
FIELD_API_INDEX: Final[str] = "api_index"

#: `api_index` entry types that carry their own parameter list, and the
#: type whose parameters live one level down under `methods`.
ENTRY_TYPE_FUNCTION: Final[str] = "function"
ENTRY_TYPE_CLASS: Final[str] = "class"

#: Keys of one `api_index` entry.
#:
#: `sdk-manifest-v1.json` names the last two `key_methods` and
#: `init_params`, and permits additional properties -- so a manifest
#: written to the schema's own vocabulary validates and is then skipped
#: here in silence. These are the names *our* generator writes, and
#: reading them is what the clause has always done; renaming them would
#: change what MIRI-PY-036 verifies, which is a question for the
#: standard rather than for this module. Recorded in
#: `standards-contribution/` instead.
ENTRY_FILE: Final[str] = "file"
ENTRY_TYPE: Final[str] = "type"
ENTRY_PARAMETERS: Final[str] = "parameters"
ENTRY_METHODS: Final[str] = "methods"

#: The key naming one declared parameter.
PARAMETER_NAME: Final[str] = "name"

#: A package's own list of roots -- Python's vocabulary, not ours, but
#: named because it is read in index position and the index-literal
#: ceiling counts it. `__file__` is None for a PEP 420 namespace
#: package; `__path__` is the attribute that is always right.
DUNDER_PATH: Final[str] = "__path__"

#: The two discovery functions whose return shape this probe checks.
#: The full required set arrives as an argument; these two are named
#: because their *results* are inspected, not just their presence.
FUNCTION_GET_AGENT_METADATA: Final[str] = "get_agent_metadata"
FUNCTION_LIST_EXAMPLES: Final[str] = "list_examples"

#: A parameter named `self` is the bound receiver, never part of the
#: signature `inspect` reports for a bound method.
RECEIVER_PARAMETER: Final[str] = "self"

_PY_SUFFIX: Final[str] = ".py"
_INIT_SUFFIX: Final[str] = ".__init__"


def _manifest_path(package: types.ModuleType) -> pathlib.Path | None:
    """Where the installed package keeps its sdk-manifest, if anywhere.

    Reads `__path__` rather than `__file__`. A PEP 420 namespace package
    has `__file__` set to None, and `pathlib.Path(None)` raises a
    `TypeError` that killed this probe outright -- MIRI-PY-036 then
    reported "discovery probe failed" for every wheel whose top-level
    name is a namespace package, saying nothing about discovery at all.

    Args:
        package: The imported top-level package.

    Returns:
        The first existing manifest across the package's roots, else None.
    """
    for root in getattr(package, DUNDER_PATH, []):
        candidate = pathlib.Path(root) / AGENT_METADATA_DIR / FILE_SDK_MANIFEST
        if candidate.exists():
            return candidate
    return None


def _entry_module(package: types.ModuleType, entry: ManifestNode) -> types.ModuleType:
    """The module an `api_index` entry says it lives in.

    Args:
        package: The imported top-level package.
        entry: One `api_index` value.

    Returns:
        The named submodule, falling back to the package itself when the
        entry names no file or that file does not import.
    """
    file_path = entry.get(ENTRY_FILE, "")
    if not isinstance(file_path, str) or not file_path.endswith(_PY_SUFFIX):
        return package
    dotted = file_path[: -len(_PY_SUFFIX)].replace("/", ".")
    if dotted.endswith(_INIT_SUFFIX):
        dotted = dotted[: -len(_INIT_SUFFIX)]
    candidate = package.__name__ + ("." + dotted if dotted else "")
    try:
        return importlib.import_module(candidate)
    except Exception:
        return package


def _resolve(
    package: types.ModuleType, entry_name: str, entry: ManifestNode
) -> object | None:
    """The live object an `api_index` entry names, if it exists.

    Args:
        package: The imported top-level package.
        entry_name: The `api_index` key.
        entry: The `api_index` value.

    Returns:
        The resolved object, or None when the entry names nothing.
    """
    module = _entry_module(package, entry)
    return getattr(module, entry_name, getattr(package, entry_name, None))


def _parameter_problems(
    owner_label: str, declared: JsonValue, target: Callable[..., object]
) -> list[str]:
    """Declared parameters that the real signature does not have.

    Args:
        owner_label: How to name this API in a violation message.
        declared: The entry's `parameters` list, whatever it holds.
        target: The live object to introspect.

    Returns:
        One message per declared parameter with no counterpart; empty
        when the signature cannot be read at all.
    """
    try:
        actual = set(inspect.signature(target).parameters)
    except (TypeError, ValueError):
        return []
    if not isinstance(declared, list):
        return []
    problems = []
    for parameter in declared:
        if not isinstance(parameter, dict):
            continue
        name = parameter.get(PARAMETER_NAME)
        if name and name not in actual and name != RECEIVER_PARAMETER:
            problems.append(
                f"{owner_label}: declared parameter {name!r} not in actual signature"
            )
    return problems


def _entry_problems(
    package: types.ModuleType, entry_name: str, entry: ManifestNode
) -> list[str]:
    """Everything wrong with one `api_index` entry.

    Args:
        package: The imported top-level package.
        entry_name: The `api_index` key.
        entry: The `api_index` value.

    Returns:
        Zero or more violation messages.
    """
    target = _resolve(package, entry_name, entry)
    if target is None:
        return [
            f"api_index entry {entry_name!r} does not resolve "
            "against the installed package"
        ]
    entry_type = entry.get(ENTRY_TYPE)
    if entry_type == ENTRY_TYPE_FUNCTION:
        if not callable(target):
            return []
        return _parameter_problems(entry_name, entry.get(ENTRY_PARAMETERS), target)
    if entry_type != ENTRY_TYPE_CLASS:
        return []
    methods = entry.get(ENTRY_METHODS)
    if not isinstance(methods, dict):
        return []
    problems = []
    for method_name, method in methods.items():
        method_target = getattr(target, method_name, None)
        if method_target is None:
            problems.append(
                f"api_index {entry_name}.{method_name} not "
                "present on the installed class"
            )
            continue
        if not callable(method_target):
            continue
        declared = method.get(ENTRY_PARAMETERS) if isinstance(method, dict) else None
        problems.extend(
            _parameter_problems(f"{entry_name}.{method_name}", declared, method_target)
        )
    return problems


def _manifest_problems(package: types.ModuleType) -> list[str]:
    """Everything wrong with the installed package's `api_index`.

    Args:
        package: The imported top-level package.

    Returns:
        Zero or more violation messages; empty when no manifest ships.
    """
    manifest_path = _manifest_path(package)
    if manifest_path is None:
        return []
    try:
        manifest = json.loads(manifest_path.read_text())
    except ValueError:
        return [f"{FILE_SDK_MANIFEST} unreadable in installed package"]
    if not isinstance(manifest, dict):
        return [f"{FILE_SDK_MANIFEST} unreadable in installed package"]
    api_index = manifest.get(FIELD_API_INDEX)
    if not isinstance(api_index, dict):
        return []
    problems = []
    for entry_name, entry in api_index.items():
        if isinstance(entry, dict):
            problems.extend(_entry_problems(package, entry_name, entry))
    return problems


def _discovery_problems(
    package: types.ModuleType, discovery_functions: list[str]
) -> list[str]:
    """Missing discovery functions, or ones returning the wrong shape.

    Args:
        package: The imported top-level package.
        discovery_functions: The names the spec requires.

    Returns:
        Zero or more violation messages.
    """
    missing = [
        name
        for name in discovery_functions
        if not callable(getattr(package, name, None))
    ]
    if missing:
        return [f"{name} missing or not callable" for name in missing]
    problems = []
    try:
        metadata = getattr(package, FUNCTION_GET_AGENT_METADATA)()
        if not isinstance(metadata, dict):
            problems.append(f"{FUNCTION_GET_AGENT_METADATA}() did not return a dict")
        examples = getattr(package, FUNCTION_LIST_EXAMPLES)()
        if not isinstance(examples, list):
            problems.append(f"{FUNCTION_LIST_EXAMPLES}() did not return a list")
    except Exception as exc:
        problems.append(f"discovery call failed: {exc}")
    return problems


def main(package_name: str, discovery_functions: list[str]) -> None:
    """Print everything wrong with the package's discovery surface.

    Args:
        package_name: The wheel's top-level importable package.
        discovery_functions: The discovery function names the spec requires.
    """
    try:
        package = importlib.import_module(package_name)
    except Exception as exc:
        print(json.dumps([f"package import failed: {exc}"]))
        return
    problems = _discovery_problems(package, discovery_functions)
    problems.extend(_manifest_problems(package))
    print(json.dumps(problems))
