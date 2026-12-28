"""A valid import must not be reported as a MUST violation.

`MIRI-PY-007` T1 resolves every import in the quickstart against the
wheel. Two valid forms were reported as unresolved:

    from pkg.api.tenants import list_tenants_api_v1_tenants_get
    from pkg.resources.base import APIError

The first names a *submodule*. `from package import submodule` binds it
whether or not `__init__.py` mentions it, and an openapi-python-client
package is built entirely this way, one module per endpoint. The second
is bound by an import inside a top-level `try:`, which is the ordinary
shape of an optional dependency or a compatibility shim.

`_defined_names` walked only `tree.body`, so neither was visible.

The control half matters as much: the fix must not turn the check into
one that accepts anything. A name that is absent, or that exists only
inside a function body, still has to fail, because an import of it
raises at runtime and that is the whole point of T1.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Final

import pytest

from miri_py.features.score.engine.context import WheelContext
from miri_py.features.score.engine.implementations.tiered import _import_problems
from tests.unit.linter.checks.test_implementations import build_wheel

WHERE: Final[str] = "quickstart"

#: A package shaped like the reporter's: endpoint modules under a
#: package whose `__init__.py` is empty, and a re-export inside `try:`.
MEMBERS: Final[dict[str, str]] = {
    "example_pkg/api/__init__.py": "",
    "example_pkg/api/tenants/__init__.py": "",
    "example_pkg/api/tenants/list_tenants.py": "def sync():\n    return 1\n",
    "example_pkg/resources/__init__.py": "",
    "example_pkg/resources/errors.py": "class APIError(Exception):\n    pass\n",
    "example_pkg/resources/base.py": (
        "try:\n"
        "    from .errors import APIError\n"
        "except ImportError:  # pragma: no cover\n"
        "    class APIError(Exception):\n"
        "        pass\n"
    ),
    "example_pkg/conditional.py": (
        "import sys\n\nif sys.version_info >= (3, 11):\n    Feature = 1\nelse:\n    Feature = 2\n"
    ),
    "example_pkg/scoped.py": "def outer():\n    Inner = 1\n    return Inner\n",
}


@pytest.fixture(name="context", scope="module")
def _context() -> WheelContext:
    """A wheel carrying every shape under test.

    Returns:
        A context over it.
    """
    directory = Path(tempfile.mkdtemp())
    return WheelContext(build_wheel(directory, MEMBERS))


def _problems(context: WheelContext, line: str) -> list[str]:
    """Problems reported for one import line.

    Args:
        context: The wheel under analysis.
        line: The import statement.

    Returns:
        The reported problems.
    """
    return _import_problems(context, line, WHERE)


@pytest.mark.unit
class TestValidImportsResolve:
    """The two the reporter hit, plus the third shape of the same bug."""

    def test_a_submodule_import_resolves(self, context: WheelContext) -> None:
        """`__init__.py` is empty; the name is a sibling module."""
        assert not _problems(
            context, "from example_pkg.api.tenants import list_tenants"
        )

    def test_a_name_bound_inside_try_resolves(self, context: WheelContext) -> None:
        """The compatibility-shim shape."""
        assert not _problems(context, "from example_pkg.resources.base import APIError")

    def test_a_name_bound_inside_if_resolves(self, context: WheelContext) -> None:
        """Not reported, but the same defect: `if` bodies run too."""
        assert not _problems(context, "from example_pkg.conditional import Feature")


@pytest.mark.unit
class TestInvalidImportsStillFail:
    """The control. T1 exists to catch imports that raise."""

    def test_an_absent_name_fails(self, context: WheelContext) -> None:
        """Nothing binds it, so importing it raises."""
        assert _problems(context, "from example_pkg.resources.base import NotThere")

    def test_a_function_scoped_name_fails(self, context: WheelContext) -> None:
        """Walking into function bodies would have accepted this.

        `Inner` is bound inside `outer()`, so it belongs to that call's
        scope and never to the module. Recursing into every block
        indiscriminately is the easy wrong fix.
        """
        assert _problems(context, "from example_pkg.scoped import Inner")

    def test_a_missing_submodule_fails(self, context: WheelContext) -> None:
        """Submodule resolution must check the wheel, not assume."""
        assert _problems(context, "from example_pkg.resources import nosuchmodule")

    @pytest.mark.parametrize(
        ("line", "problems"),
        [
            ("from example_pkg.gone import a", ["names module 'example_pkg.gone'"]),
            ("import example_pkg.gone", ["names module 'example_pkg.gone'"]),
            ("from zz_absent.sub import a", ["imports from 'zz_absent', which"]),
            ("import os, zz_absent.sub", ["imports 'zz_absent', which"]),
            ("from . import anything", []),
            ("from example_pkg.scoped import *", []),
            ("import zz_absent; run()", ["imports 'zz_absent'", "is not an import"]),
            ("from (", ["does not parse as an import"]),
        ],
    )
    def test_each_kind_of_line_gives_its_own_problem(
        self, context: WheelContext, line: str, problems: list[str]
    ) -> None:
        """One problem per name that fails, in the order the line gives them.

        Args:
            context: The wheel under analysis.
            line: The import line.
            problems: What each reported problem says, in order.
        """
        reported = _problems(context, line)

        assert len(reported) == len(problems)
        for said, expected in zip(reported, problems, strict=True):
            assert said.startswith(f"{WHERE}: {line!r}")
            assert expected in said
