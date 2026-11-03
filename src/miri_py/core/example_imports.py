"""What an example needs that neither the standard library nor the package gives.

`AGENT_EXAMPLES.json` gained a `dependencies` field at 0.8.0, holding
the IMPORT names an example needs beyond the package and its
`Requires-Dist`. The field exists because of a mapping nothing in an
artifact can perform: `PyYAML` installs the module `yaml`, and no
amount of reading a wheel tells you so. Resolving it through
`importlib.metadata.packages_distributions()` would make the verdict a
function of what happens to be installed, which `check-v3`'s purity
clause forbids — "two conformant linters given the same artifact MUST
reach the same verdict on every check, bit for bit".

So the producer states it, and both halves of this project read the
same extraction: the generator to WRITE `dependencies`, and
MIRI-PY-015's third clause to CHECK what the examples actually import
against it. One function, because the two had to agree on what counts
as an import and would otherwise have agreed by coincidence.
"""

from __future__ import annotations

import ast
import sys
from typing import Final

#: Every module the running interpreter ships. A `dependencies` entry
#: for one would be noise, and a check firing on one would be wrong.
#: Read from `sys`, never listed: a hand-kept list goes stale with the
#: Python version, and this linter supports 3.11 through whatever is
#: current.
STDLIB_MODULES: Final[frozenset[str]] = frozenset(sys.stdlib_module_names)


def _root(name: str) -> str:
    """The top-level package a dotted import names.

    Args:
        name: A module path, dotted or not.

    Returns:
        Its first segment.
    """
    return name.split(".", 1)[0]


def imported_roots(source: str) -> frozenset[str]:
    """Every top-level module name a source file imports.

    Relative imports are skipped: `from . import helpers` names
    something inside the package, which by definition is not a
    dependency.

    Args:
        source: The file's text.

    Returns:
        The top-level names, empty for a file that will not parse. An
        unparseable example is MIRI-PY-015's T0 clause to report; this
        one does not guess at what it might have imported.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return frozenset()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(_root(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(_root(node.module))
    return frozenset(names)


def external_imports(source: str, package: str) -> tuple[str, ...]:
    """What an example needs from outside the stdlib and the package.

    Args:
        source: The example's text.
        package: The import name of the package shipping it.

    Returns:
        The names, sorted, so a regenerated index diffs cleanly.
    """
    return tuple(
        sorted(
            name
            for name in imported_roots(source)
            if name not in STDLIB_MODULES and name != package
        )
    )
