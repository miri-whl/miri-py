"""Each implementation's docstring names the check bindings.yaml binds it to.

The relationship "this function implements MIRI-PY-0NN" is stated twice:
authoritatively in `bindings.yaml`, whose loader verifies every id
resolves, and descriptively in the function's first docstring line,
which nothing verified. The two agree today; nothing made that true
tomorrow — a function renamed and rebound keeps its old docstring id,
and the docstring is what a reader believes.

This is the same spelled-twice arrangement `test_probes.py` pins for the
probe constants and `test_preset_vocabulary.py` pins for the scoring
presets, applied to the forty statements a maintainer reads first.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
import yaml

from miri_py.linter import checks as checks_package

pytestmark = pytest.mark.unit

CHECKS_DIR = Path(checks_package.__file__).parent
CHECK_ID = re.compile(r"MIRI-(?:PY|CLI|SURFACE|CONSUMER)-\d{3}")


def _bound() -> dict[str, str]:
    """Function name -> check id, straight from bindings.yaml."""
    document = yaml.safe_load((CHECKS_DIR / "bindings.yaml").read_text())
    return {
        target.split(":")[1]: check_id
        for check_id, target in document["bindings"].items()
    }


def _first_docstring_id(function: ast.FunctionDef) -> str | None:
    """The check id the docstring's first line claims, if any."""
    docstring = ast.get_docstring(function) or ""
    first_line = docstring.split("\n", 1)[0]
    match = CHECK_ID.search(first_line)
    return match.group() if match else None


def _implementations() -> dict[str, ast.FunctionDef]:
    """Every module-level function under implementations/, by name."""
    functions: dict[str, ast.FunctionDef] = {}
    for path in sorted((CHECKS_DIR / "implementations").glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                functions[node.name] = node
    return functions


class TestDocstringsAgreeWithBindings:
    """The descriptive statement matches the authoritative one."""

    @pytest.mark.parametrize(
        ("function_name", "bound_id"),
        sorted(_bound().items()),
        ids=lambda value: value if isinstance(value, str) else "",
    )
    def test_each_docstring_names_its_bound_check(
        self, function_name: str, bound_id: str
    ) -> None:
        """First docstring line carries exactly the bound id.

        A missing id is failure too: the docstring is where a reader
        learns which check they are editing, and forty of forty carry
        one today.
        """
        functions = _implementations()
        assert function_name in functions, (
            f"bindings.yaml binds {bound_id} to {function_name}, which "
            "implementations/ does not define at module level"
        )
        claimed = _first_docstring_id(functions[function_name])
        assert claimed == bound_id, (
            f"{function_name} is bound to {bound_id} but its docstring "
            f"says {claimed!r} — a reader trusts the docstring, the "
            "runner trusts the binding, and they must be the same fact"
        )

    def test_the_parametrisation_is_not_vacuous(self) -> None:
        """Forty bindings means forty cases; zero would pass silently."""
        assert len(_bound()) == 40
