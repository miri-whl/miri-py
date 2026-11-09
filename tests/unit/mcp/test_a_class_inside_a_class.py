"""A class defined inside another class is still a class.

Reported as Z3 against 0.10.3, as a missing answer: `class Sub(Outer.Inner)`
got no constructor. It is worse than that. Nested classes were not
registered by the scan at all, so placing such a base fell through to
the bare tail, and a module that also defines a top-level `Inner`
handed the subclass that one's constructor instead. The reporter's
fixture had no namesake, which is the only reason they saw silence
rather than a wrong answer.

That is the defect this project keeps shipping: one name standing for
two things. `Outer.Inner` reads as a module path and as a nested class
and nothing in the spelling tells them apart, so the module reading
answered for both.

Every case here is checked against `inspect.signature` on the real
imported object, because agreeing with Python is the whole claim.
"""

from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path
from typing import Any

import pytest

from miri_framework.mcp.source import _SCANS, _scan_source

#: A module whose nested classes are reached every way a base can
#: name them, with a top-level `Inner` that the broken fallback took.
BASE = """
class Outer:
    class Inner:
        def __init__(self, inner_arg, *, flag=False):
            self.inner_arg = inner_arg

    class Other:
        def __init__(self, other_arg):
            self.other_arg = other_arg


class Inner:
    def __init__(self, decoy):
        self.decoy = decoy
"""

USE = """
from .base import Outer
from .base import Outer as O


class FromNested(Outer.Inner):
    pass


class FromOther(Outer.Other):
    pass


class FromAlias(O.Inner):
    pass
"""

BUILT = """
from dataclasses import dataclass


class Owner:
    @dataclass
    class Record:
        kind: str
        count: int = 0


class FromRecord(Owner.Record):
    pass
"""

LOCAL = """
class Holder:
    class Thing:
        def __init__(self, held):
            self.held = held


class Deep:
    class Mid:
        class Leaf:
            def __init__(self, leaf_arg):
                self.leaf_arg = leaf_arg


class Shell:
    class Sibling:
        def __init__(self, sib):
            self.sib = sib

    class Child(Sibling):
        pass


class UsesLocal(Holder.Thing):
    pass


class UsesDeep(Deep.Mid.Leaf):
    pass


class UsesChild(Shell.Child):
    pass
"""


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse every time, so a stored scan cannot mask a change.

    Args:
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """A package whose classes nest, written once for every test.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The package directory.
    """
    root = tmp_path / "nestfx"
    root.mkdir()
    (root / "__init__.py").write_text("", encoding="utf-8")
    (root / "base.py").write_text(BASE, encoding="utf-8")
    (root / "use.py").write_text(USE, encoding="utf-8")
    (root / "local.py").write_text(LOCAL, encoding="utf-8")
    (root / "built.py").write_text(BUILT, encoding="utf-8")
    return root


def _live(package: Path, module: str, name: str) -> str:
    """What `inspect` says, which is the answer being checked against.

    Args:
        package: The package directory.
        module: The module inside it.
        name: The class.

    Returns:
        The rendered call, without the dataclass return annotation.
    """
    sys.path.insert(0, str(package.parent))
    try:
        imported: Any = __import__(f"{package.name}.{module}", fromlist=[name])
        rendered = f"{name}{inspect.signature(getattr(imported, name))}"
    finally:
        sys.path.remove(str(package.parent))
        for loaded in [key for key in sys.modules if key.startswith(package.name)]:
            del sys.modules[loaded]
    return rendered.replace(" -> None", "").replace(" ", "")


@pytest.mark.unit
class TestANestedBaseIsFound:
    """The base is placed at the class, not at a namesake."""

    @pytest.mark.parametrize(
        ("module", "name"),
        [
            ("use", "FromNested"),
            ("use", "FromOther"),
            ("use", "FromAlias"),
            ("local", "UsesLocal"),
            ("local", "UsesDeep"),
            ("local", "UsesChild"),
        ],
    )
    def test_the_constructor_matches_the_live_object(
        self, package: Path, module: str, name: str
    ) -> None:
        """Six ways to reach a nested base, one answer each.

        Args:
            package: The fixture package.
            module: The module declaring the subclass.
            name: The subclass.
        """
        scan = _scan_source(package)

        assert scan.resolve(f"{module}.{name}").signature.replace(" ", "") == _live(
            package, module, name
        )

    def test_a_top_level_namesake_is_not_taken_instead(self, package: Path) -> None:
        """The wrong-answer half, which silence hid.

        `base.py` defines a top-level `Inner` taking `decoy`. Before
        the nested class was registered, `FromNested` was given that
        one's constructor and nothing said so.
        """
        scan = _scan_source(package)

        assert "decoy" not in scan.resolve("use.FromNested").signature

    def test_an_enclosing_class_shadows_the_module(self, package: Path) -> None:
        """`class Child(Sibling)` names its own sibling.

        A class body sees the enclosing class's namespace when its
        bases are evaluated, and that shadows anything at module
        level.
        """
        scan = _scan_source(package)

        assert scan.resolve("local.UsesChild").signature == "UsesChild(sib)"


@pytest.mark.unit
class TestANestedClassIsAddressable:
    """It answers for itself, not only as somebody's base."""

    def test_it_resolves_under_its_owner(self, package: Path) -> None:
        """`Outer.Inner` is the name the source reaches it by.

        It answered `not-in-source` before, which is what a name that
        does not exist gets.
        """
        scan = _scan_source(package)
        resolved = scan.resolve("base.Outer.Inner")

        assert resolved.kind == "class"
        assert resolved.signature == "Inner(inner_arg, *, flag = False)"

    def test_its_methods_resolve_too(self, package: Path) -> None:
        """A nested class's members are members."""
        scan = _scan_source(package)

        assert scan.resolve("base.Outer.Inner.__init__").kind == "method"

    def test_the_top_level_namesake_still_answers_for_itself(
        self, package: Path
    ) -> None:
        """Registering the nested one must not displace it."""
        scan = _scan_source(package)

        assert scan.resolve("base.Inner").signature == "Inner(decoy)"


@pytest.mark.unit
class TestANestedClassIsCalledByItsOwnName:
    """The key holds the owner; the rendered call must not."""

    def test_a_field_built_nested_class_renders_its_bare_name(
        self, package: Path
    ) -> None:
        """`Owner.Record` is how it is looked up, not how it is called.

        Registering nested classes put the dotted key into the
        rendered signature for the field-built path only, so a nested
        dataclass disagreed with `inspect` and with the nested
        classes that declare their own `__init__`.
        """
        scan = _scan_source(package)

        assert scan.resolve("built.Owner.Record").signature == (
            "Record(kind: str, count: int = 0)"
        )

    @pytest.mark.parametrize(
        "symbol",
        [
            "built.Owner.Record",
            "built.FromRecord",
            "base.Outer.Inner",
            "local.Deep.Mid.Leaf",
            "local.UsesChild",
        ],
    )
    def test_every_rendered_signature_parses(self, package: Path, symbol: str) -> None:
        """A dotted call name is not syntax.

        `def Owner.Record(...)` does not parse, so this check is what
        catches a lookup name reaching a rendered call.

        Args:
            package: The fixture package.
            symbol: The symbol whose signature is parsed.
        """
        rendered = _scan_source(package).resolve(symbol).signature

        ast.parse(f"def {rendered}: pass")
