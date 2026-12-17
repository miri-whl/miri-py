"""Every way a module binds a name at import time.

`MIRI-PY-014`'s T1 clause asks whether a name a document imports is
actually defined by the module it names. Answering that means knowing
what a module binds, and the collector read `ast.Name` targets only.

Reported as miri-py #45 against the v0.8.0 release, naming three forms.
Enumerating them found nine: tuple, list, starred and nested unpacking,
`for` targets, `except as` and `except* as`, `with ... as`, and the
walrus. Each one made a working re-export read as undefined, which is a
MUST violation reported against code that runs.

Three forms were already right and are kept here as controls, because
the fix widens what counts as a binding and the risk runs the other
way: a function-local name treated as module-level would ACCEPT an
import that fails at runtime, which is the failure this clause exists
to catch.
"""

from __future__ import annotations

import ast

import pytest

from miri_py.features.score.engine.implementations._imports import _collect_bindings


def _bound(source: str) -> set[str]:
    """The module-level names a snippet binds.

    Args:
        source: Python source.

    Returns:
        The bound names.
    """
    names: set[str] = set()
    _collect_bindings(ast.parse(source).body, names)
    return names


@pytest.mark.unit
class TestUnpackingBinds:
    """The forms #45 reported, and the two it did not."""

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("a, b = (1, 2)", {"a", "b"}),
            ("[f, g] = [6, 7]", {"f", "g"}),
            ("a, *rest = [1, 2, 3]", {"a", "rest"}),
            ("(c, d), e = (3, 4), 5", {"c", "d", "e"}),
            ("p = q = 1", {"p", "q"}),
        ],
    )
    def test_a_destructured_target_binds_every_name(
        self, source: str, expected: set[str]
    ) -> None:
        """Reading `ast.Name` alone saw none of these."""
        assert expected <= _bound(source)


@pytest.mark.unit
class TestStatementsThatBind:
    """Blocks whose own clause binds, not just whose body does."""

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("for item in range(3):\n    pass", {"item"}),
            ("with open('x') as handle:\n    pass", {"handle"}),
            ("with open('x') as (h1, h2):\n    pass", {"h1", "h2"}),
            ("try:\n    pass\nexcept ValueError as e:\n    pass", {"e"}),
            ("try:\n    pass\nexcept* ValueError as eg:\n    pass", {"eg"}),
            ("if (w := 1):\n    pass", {"w"}),
            ("while True:\n    z = 1\n    break", {"z"}),
        ],
    )
    def test_the_clause_binds_as_well_as_the_body(
        self, source: str, expected: set[str]
    ) -> None:
        """`with ... as` and `except ... as` were both missed.

        The bodies were already walked, so only the name in the
        statement's own header went uncollected. `except*` was not
        handled at all, because the walk matched `ast.Try` and 3.11
        parses `except*` as `ast.TryStar`.
        """
        assert expected <= _bound(source)


@pytest.mark.unit
class TestWhatMustNotBind:
    """The controls. Widening this set has a cost in the other direction.

    A name that is not reachable at module level must stay out: if it
    gets in, MIRI-PY-014 T1 accepts a document importing something the
    module does not expose, and the import fails for the consumer
    instead of in the check.
    """

    def test_a_function_local_stays_local(self) -> None:
        """Its own scope, not the module's."""
        assert "local" not in _bound("def f():\n    local = 1\n")

    def test_a_class_body_name_stays_in_the_class(self) -> None:
        """`C.attr` is reachable; a bare `attr` is not."""
        bound = _bound("class C:\n    attr = 1\n")

        assert "C" in bound
        assert "attr" not in bound

    def test_an_attribute_target_binds_nothing_new(self) -> None:
        """`obj.attr = 1` adds no module-level name."""
        assert _bound("import obj\nobj.attr = 1\n") == {"obj"}

    def test_a_subscript_target_binds_nothing_new(self) -> None:
        """Nor does `d['k'] = 2`."""
        assert _bound("d = {}\nd['k'] = 2\n") == {"d"}
