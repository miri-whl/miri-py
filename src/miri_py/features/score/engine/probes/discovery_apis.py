"""MIRI-PY-036 probe: discovery functions and the manifest-to-surface clause.

Verifies that the required discovery functions are importable and return
coherent data, and that every sdk-manifest `api_index` entry resolves
against the installed package with parameters agreeing with the object's
real `inspect.signature` -- the manifest may not describe an API the
wheel does not ship.

The calling check reads the manifest and passes the names to look for
(`miri_framework.documents.ExpectedEntry`), so nothing here interprets a
document someone else wrote.

Standard library only, and no work at import time -- see the package
docstring for why both rules hold.
"""

from __future__ import annotations

import importlib
import inspect
import json
import pathlib
import types
from collections.abc import Collection, Sequence
from typing import Final, NamedTuple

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


class Returned(NamedTuple):
    """What a discovery function has to return.

    Attributes:
        function: The function's name.
        shape: The type of its result.
    """

    function: str
    shape: type[Collection[str]]

    def problem(self, package: types.ModuleType) -> str | None:
        """Call the function, and say so when it returns something else.

        Args:
            package: The imported top-level package.

        Returns:
            The violation message, or None for a result of the right type.
        """
        if isinstance(getattr(package, self.function)(), self.shape):
            return None
        return f"{self.function}() did not return a {self.shape.__name__}"


RETURNED: Final[tuple[Returned, ...]] = (
    Returned(FUNCTION_GET_AGENT_METADATA, dict),
    Returned(FUNCTION_LIST_EXAMPLES, list),
)


class SentEntry(NamedTuple):
    """An `api_index` entry the package should have, as the caller sends it.

    `test_probes.py` pins the fields to those of `ExpectedEntry`, the model
    it is sent from.

    Attributes:
        name: The entry's key in the index.
        parameters: The parameters it should take.
        file: The source file said to define it; empty when none is.
        below: The methods or members that should hang off it, each with
            the parameters it should take.
    """

    name: str
    parameters: list[str]
    file: str
    below: dict[str, list[str]]

    def problems_in(self, target: LiveObject) -> list[str]:
        """Where the object this entry names differs from what it says.

        One walk covers a class's methods and a module's members, because
        they are the same question asked of a different owner: the index
        says this name hangs off that object, and either it does or the
        index is wrong.

        Args:
            target: What the entry's name resolved to.

        Returns:
            Zero or more violation messages.
        """
        problems = target.lacks(self.name, self.parameters)
        for name, parameters in self.below.items():
            label = f"{self.name}.{name}"
            found = target.reach([name])
            if found is None:
                problems.append(
                    f"api_index {label} not present on the installed package"
                )
                continue
            problems.extend(found.lacks(label, parameters))
        return problems


class LiveObject(NamedTuple):
    """Something the installed package has.

    Attributes:
        value: The live object. An index may name a module, a class, a
            function or a constant, so `object` is all its type can say.
    """

    value: object

    def reach(self, names: Sequence[str]) -> LiveObject | None:
        """What a chain of attribute names leads to from here.

        Args:
            names: The attribute names to follow, in order. Empty stays
                here, which is how a module key resolves to its module.

        Returns:
            What is at the end, or None where a link is missing.
        """
        current = self.value
        for name in names:
            current = getattr(current, name, None)
            if current is None:
                return None
        return LiveObject(current)

    def lacks(self, label: str, declared: Sequence[str]) -> list[str]:
        """Declared parameters that the real signature does not have.

        Args:
            label: How to name this API in a violation message.
            declared: The parameters the index declares.

        Returns:
            One message per declared parameter with no counterpart; empty
            for something that can't be called, or whose signature cannot
            be read at all.
        """
        if not callable(self.value):
            return []
        try:
            actual = set(inspect.signature(self.value).parameters)
        except (TypeError, ValueError):
            return []
        return [
            f"{label}: declared parameter {name!r} not in actual signature"
            for name in declared
            if name not in actual and name != RECEIVER_PARAMETER
        ]


def _entry_module(package: types.ModuleType, file: str) -> types.ModuleType:
    """The module an `api_index` entry says it lives in.

    Args:
        package: The imported top-level package.
        file: The entry's `file`; empty when it names none.

    Returns:
        The named submodule, falling back to the package itself when the
        entry names no file or that file does not import.
    """
    if not file.endswith(_PY_SUFFIX):
        return package
    dotted = file[: -len(_PY_SUFFIX)].replace("/", ".")
    if dotted.endswith(_INIT_SUFFIX):
        dotted = dotted[: -len(_INIT_SUFFIX)]
    candidate = package.__name__ + ("." + dotted if dotted else "")
    try:
        return importlib.import_module(candidate)
    except Exception:
        return package


def _resolve(package: types.ModuleType, entry: SentEntry) -> LiveObject | None:
    """The live object an `api_index` entry names, if it exists.

    Three spellings resolve here. A bare key is an attribute of the
    entry's own module, or of the package. A dotted key — added at
    0.8.0, in both the package-relative spelling §5.4 writes
    (`api.tenants.list_tenants`) and the package-qualified one the
    standard's own `members` fixture writes (`greetlib.formatting`) —
    needs an import first: a submodule nothing has imported is not an
    attribute of its parent yet, so attribute lookup alone reported
    every module entry as not resolving.

    The longest importable prefix is tried first and the remainder
    walked as attributes, so `pkg.api.Client.close` resolves whether
    `api` is a module or an object.

    Args:
        package: The imported top-level package.
        entry: The entry to find.

    Returns:
        What it names, or None when it names nothing.
    """
    for owner in (_entry_module(package, entry.file), package):
        found = LiveObject(owner).reach([entry.name])
        if found is not None:
            return found
    if "." not in entry.name:
        return None
    parts = entry.name.split(".")
    if parts[0] == package.__name__:
        parts = parts[1:]
    if not parts:
        return LiveObject(package)
    for cut in range(len(parts), 0, -1):
        try:
            module = importlib.import_module(".".join([package.__name__, *parts[:cut]]))
        except Exception:
            continue
        found = LiveObject(module).reach(parts[cut:])
        if found is not None:
            return found
    return LiveObject(package).reach(parts)


def _entry_problems(package: types.ModuleType, entry: SentEntry) -> list[str]:
    """Everything wrong with one `api_index` entry.

    Args:
        package: The imported top-level package.
        entry: The entry to check.

    Returns:
        Zero or more violation messages.
    """
    target = _resolve(package, entry)
    if target is None:
        return [
            f"api_index entry {entry.name!r} does not resolve "
            "against the installed package"
        ]
    return entry.problems_in(target)


def _expected_entries(path: pathlib.Path) -> list[SentEntry]:
    """The entries the calling check wrote out.

    Args:
        path: The file it wrote them to.

    Returns:
        The entries, in the index's order.
    """
    return [SentEntry(**row) for row in json.loads(path.read_text(encoding="utf-8"))]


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
        for returned in RETURNED:
            problem = returned.problem(package)
            if problem is not None:
                problems.append(problem)
    except Exception as exc:
        problems.append(f"discovery call failed: {exc}")
    return problems


def main(
    package_name: str,
    discovery_functions: list[str],
    manifest_problems: list[str],
    expected_file: str,
) -> None:
    """Print everything wrong with the package's discovery surface.

    Args:
        package_name: The wheel's top-level importable package.
        discovery_functions: The discovery function names the spec requires.
        manifest_problems: What the calling check found wrong with the
            manifest itself, reported after the discovery functions.
        expected_file: Where it wrote the entries to look for.
    """
    try:
        package = importlib.import_module(package_name)
    except Exception as exc:
        print(json.dumps([f"package import failed: {exc}"]))
        return
    problems = _discovery_problems(package, discovery_functions)
    problems.extend(manifest_problems)
    for entry in _expected_entries(pathlib.Path(expected_file)):
        problems.extend(_entry_problems(package, entry))
    print(json.dumps(problems))
