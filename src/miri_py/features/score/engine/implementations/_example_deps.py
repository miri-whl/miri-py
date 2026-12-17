"""MIRI-PY-015's third clause: an example may not import out of nowhere.

    an example imports a module provided neither by the package's
    Requires-Dist nor by its AGENT_EXAMPLES.json dependencies entry

This is the clause reported as miri-py #25, where a user's examples
imported `yaml` with `PyYAML` in `Requires-Dist` and nothing connected
the two. Our first proposal was to resolve the mapping through
`importlib.metadata.packages_distributions()`, which the committee
rejected against a rule our own team contributed at 0.6.0: "two
conformant linters given the same artifact MUST reach the same verdict
on every check, bit for bit". Reading the environment makes the verdict
a function of what happens to be installed.

So the mapping is stated by the producer, in the `dependencies` field
0.8.0 added, and this reads it. Where an import name matches a declared
distribution name directly — `requests` from `Requires-Dist: requests`
— no declaration is needed; where it does not, the producer says so.
That is the whole trade: a non-matching name costs one line in the
index and buys a check that cannot disagree with itself across
machines.
"""

from __future__ import annotations

import json
import posixpath
import re
from typing import Final

from .....constants.metadata import (
    FIELD_DEPENDENCIES,
    FIELD_EXAMPLES,
    FIELD_FILE,
    FIELD_PATH,
)
from .....core.example_imports import external_imports
from ..constants import FILE_AGENT_EXAMPLES
from ..context import WheelContext

#: The METADATA header naming a runtime dependency.
HEADER_REQUIRES_DIST: Final[str] = "Requires-Dist"

#: A requirement string's name, up to the first thing that ends it —
#: an extra marker, a version specifier, a URL, or a marker clause.
#: `packaging` would parse it properly; this probe needs the NAME only,
#: and a requirement it cannot parse must not take the check down with
#: it.
_REQUIREMENT_NAME: Final[re.Pattern[str]] = re.compile(r"^\s*([A-Za-z0-9._-]+)")


def _normalized(name: str) -> str:
    """A distribution name in the form PEP 503 compares.

    Args:
        name: A declared or imported name.

    Returns:
        Lower case with runs of `-`, `_` and `.` collapsed to `-`.
    """
    return re.sub(r"[-_.]+", "-", name).lower()


def declared_distributions(context: WheelContext) -> frozenset[str]:
    """The distribution names the wheel declares as dependencies.

    Args:
        context: The wheel under analysis.

    Returns:
        One normalized name per `Requires-Dist`, empty where the wheel
        declares none.
    """
    headers = context.metadata_headers
    if headers is None:
        return frozenset()
    names = set()
    for raw in headers.get_all(HEADER_REQUIRES_DIST) or []:
        match = _REQUIREMENT_NAME.match(str(raw))
        if match:
            names.add(_normalized(match.group(1)))
    return frozenset(names)


def declared_dependencies(context: WheelContext) -> dict[str, frozenset[str]]:
    """What each example's index entry says it needs, by basename.

    Keyed by basename rather than path, which is how MIRI-PY-016's
    coherence clause matches and how `list_examples()` reports them. A
    malformed or absent index yields nothing declared, which makes
    every non-matching import a finding — correct, and the same answer
    a pre-0.8.0 index gives.

    Args:
        context: The wheel under analysis.

    Returns:
        Basename to the import names its entry declares.
    """
    raw = context.dist_info_text(FILE_AGENT_EXAMPLES)
    if not raw:
        return {}
    try:
        document = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    entries = document.get(FIELD_EXAMPLES) if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return {}
    declared: dict[str, frozenset[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get(FIELD_FILE) or posixpath.basename(
            str(entry.get(FIELD_PATH, ""))
        )
        needs = entry.get(FIELD_DEPENDENCIES)
        declared[str(name)] = (
            frozenset(str(item) for item in needs if isinstance(item, str))
            if isinstance(needs, list)
            else frozenset()
        )
    return declared


#: `ModuleNotFoundError: No module named 'httpx'`, as a child process
#: reports it. The quoted name is the only part worth reading.
_MISSING_MODULE: Final[re.Pattern[str]] = re.compile(
    r"No module named ['\"]([A-Za-z_][A-Za-z0-9_]*)"
)


def absent_declared_dependency(context: WheelContext, failure: str) -> str:
    """The declared dependency an execution failure actually blames us for.

    `--execute` runs the wheel in a child of THIS interpreter with the
    extracted wheel first on `sys.path`. The wheel's own code is
    importable; its `Requires-Dist` dependencies are present only if
    miri's environment happens to carry them. So MIRI-PY-015, 036 and
    040 failed with `No module named 'httpx'` on a wheel that is
    perfectly fine, and a producer was told three MUSTs failed because
    of our environment (miri-py #42).

    MIRI-PY-015's T1 clause asks for "a clean virtual environment
    holding only the built wheel and its declared dependencies". We
    provide neither, so the clause is not assessed rather than failed:
    a check we cannot run must not report a verdict about the artifact.

    Decided from the artifact alone. The module name comes out of the
    child's own error and the declaration out of `METADATA`, so no
    environment is consulted and two linters reading the same wheel
    agree. Only the trivial name mapping is covered, which is the same
    limit the standard accepts for MIRI-PY-015's third clause: a
    dependency whose import name differs from its distribution name is
    matched through an AGENT_EXAMPLES `dependencies` entry instead.

    Args:
        context: The wheel under analysis.
        failure: The child process's failure text.

    Returns:
        The missing module's name when the wheel declares it, else "".
    """
    match = _MISSING_MODULE.search(failure)
    if match is None:
        return ""
    module = match.group(1)
    if _normalized(module) in declared_distributions(context):
        return module
    for needed in declared_dependencies(context).values():
        if module in needed:
            return module
    return ""


def undeclared_imports(context: WheelContext) -> dict[str, str]:
    """Imports no example can account for from the artifact alone.

    Keyed by member and at most one message each, because MIRI-PY-015
    counts "each example that fails to compile or execute" — an example
    importing three unaccounted modules is one defective example, not
    three violations, and the caller has to be able to tell whether it
    already reported this file.

    Args:
        context: The wheel under analysis.

    Returns:
        Member path to its message, empty when every import is
        accounted for.
    """
    distributions = declared_distributions(context)
    declared = declared_dependencies(context)
    package = context.described_package_root.rstrip("/")
    problems: dict[str, str] = {}
    for member in context.discoverable_example_files:
        source = context.read_text(member)
        if not source:
            continue
        allowed = declared.get(posixpath.basename(member), frozenset())
        owner = member.split("/", 1)[0] or package
        missing = [
            name
            for name in external_imports(source, owner)
            if name not in allowed and _normalized(name) not in distributions
        ]
        if not missing:
            continue
        shown = ", ".join(repr(name) for name in missing)
        problems[member] = (
            f"imports {shown}, named by neither Requires-Dist nor the "
            f"example's AGENT_EXAMPLES.json dependencies entry"
        )
    return problems
