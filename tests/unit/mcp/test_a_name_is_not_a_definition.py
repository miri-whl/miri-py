"""Sibling classes may share a name, and a pass that forgets it breaks.

Reported as X1 against 0.10.1, and a regression from the fixes that
made W1 and W2 work. `_inherit_constructors` walked bare class names.
It skipped a name when ANY class of that name already had a signature,
and otherwise handed the one constructor it found to EVERY unsigned
class of that name.

Both halves bit the same SDK. Its `exceptions.ValidationError` was
skipped because an unrelated attrs model of the same name had just
gained a signature, so the exception a caller catches had none at all
and `ValidationError()` reached the index unflagged. And two unsigned
classes sharing a name both took the first one's constructor, which is
a wrong answer rather than a missing one.

The reporter's own fixture is reproduced here, because the second half
was found by building one rather than by reading the code.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_framework.mcp.source import _SCANS, _scan_source


@pytest.fixture(autouse=True)
def _no_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Parse every time, so a stored scan cannot mask a change.

    Args:
        monkeypatch: For the environment variable.
    """
    monkeypatch.setenv("MIRI_NO_SCAN_CACHE", "1")
    _SCANS.clear()


ERRORS = """class Base:
    def __init__(self, client, *, timeout=1):
        self.client = client


class SdkError(Exception):
    def __init__(self, message, original=None):
        super().__init__(message)


class Clash(SdkError):
    pass


class Twin(Base):
    pass
"""

MODELS = """from attrs import define as _attrs_define

from .errors import SdkError


@_attrs_define
class Clash:
    loc: int
    msg: str


class Twin(SdkError):
    pass
"""


@pytest.fixture
def scan(tmp_path: Path):
    """The reporter's two-module fixture, parsed.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The scan.
    """
    package = tmp_path / "fx"
    package.mkdir()
    (package / "errors.py").write_text(ERRORS, encoding="utf-8")
    (package / "models.py").write_text(MODELS, encoding="utf-8")
    return _scan_source(package)


@pytest.mark.unit
class TestAConstructorIsInheritedPerDefinition:
    """X1, both halves, on the reporter's fixture."""

    def test_a_namesake_with_a_signature_does_not_suppress_the_other(
        self, scan
    ) -> None:
        """The SDK case: the exception a caller catches had none.

        `models.Clash` gained a signature from the attrs fix, and
        `errors.Clash` was skipped for sharing its name.
        """
        assert scan.resolve("errors.Clash").signature == (
            "Clash(message, original = None)"
        )

    def test_the_namesake_keeps_its_own(self, scan) -> None:
        """The control: suppressing one must not disturb the other."""
        assert scan.resolve("models.Clash").signature == "Clash(loc: int, msg: str)"

    def test_two_unsigned_namesakes_get_different_constructors(self, scan) -> None:
        """The worse half: a wrong answer rather than a missing one.

        Both `Twin`s took `errors.Twin`'s constructor, which is right
        for one of them and invented for the other.
        """
        assert scan.resolve("errors.Twin").signature == "Twin(client, *, timeout = 1)"
        assert scan.resolve("models.Twin").signature == (
            "Twin(message, original = None)"
        )


@pytest.mark.unit
class TestAFieldBuiltClassWithNothingToListSaysSo:
    """X4: silence and "takes nothing" are different answers.

    128 of one SDK's classes are `openapi-python-client`'s additional
    properties models, whose only field is `init=False`. Their
    published `Name()` is right, and withholding ours left
    `signature_disputed` absent, which means "nothing compared".
    """

    SOURCE = (
        "from dataclasses import dataclass\n"
        "from typing import Any\n"
        "from attrs import define as _attrs_define, field as _attrs_field\n"
        "from pydantic import BaseModel, ConfigDict\n\n\n"
        "@_attrs_define\nclass OnlyExcluded:\n"
        "    extra: dict[str, Any] = _attrs_field(init=False, factory=dict)\n\n\n"
        "@dataclass\nclass EmptyDataclass:\n    pass\n\n\n"
        "@_attrs_define\nclass Mixed:\n"
        "    x: int\n"
        "    extra: dict = _attrs_field(init=False, factory=dict)\n\n\n"
        "class OpenModel(BaseModel):\n"
        "    model_config = ConfigDict(extra='allow')\n"
    )

    @pytest.mark.parametrize(
        ("symbol", "expected"),
        [
            ("OnlyExcluded", "OnlyExcluded()"),
            ("EmptyDataclass", "EmptyDataclass()"),
            ("Mixed", "Mixed(x: int)"),
            # `**extra_data`, which is how Pydantic itself renders an
            # `extra="allow"` model under `inspect.signature`. We
            # rendered `**data`, so every such class disagreed with the
            # live object over a name no caller types.
            ("OpenModel", "OpenModel(**extra_data: Any)"),
        ],
    )
    def test_it_reports_the_call(
        self, tmp_path: Path, symbol: str, expected: str
    ) -> None:
        """An open model takes keywords it never declared.

        `inspect.signature` reports `(**extra_data: Any)` for one with
        no fields, and rendering it as taking nothing would be a call
        that silently loses everything passed to it.

        Args:
            tmp_path: Per-test directory.
            symbol: The class to resolve.
            expected: The call it should report.
        """
        package = tmp_path / "pkg"
        package.mkdir()
        (package / "m.py").write_text(self.SOURCE, encoding="utf-8")

        assert _scan_source(package).resolve(symbol).signature == expected

    def test_a_keyword_only_class_never_renders_a_bare_star(
        self, tmp_path: Path
    ) -> None:
        """`Name(*)` does not parse.

        Rendering `Name()` for an empty field-built class produced it
        for the keyword-only ones, which the sweep that checks every
        signature parses would have caught in the next round.
        """
        package = tmp_path / "pkg"
        package.mkdir()
        (package / "m.py").write_text(self.SOURCE, encoding="utf-8")
        scan = _scan_source(package)

        for symbol in ("OnlyExcluded", "EmptyDataclass", "Mixed", "OpenModel"):
            signature = scan.resolve(symbol).signature
            ast.parse("def f" + signature[signature.index("(") :] + ": pass")


BASE = """class Base:
    def __init__(self, client, *, timeout=1):
        self.client = client
"""

SHADOWING = """from . import base


class Base:
    def __init__(self, local_only):
        self.local_only = local_only


class Other(base.Base):
    pass
"""

SELF_NAMED = """from .base import Base as _B


class Base(_B):
    pass
"""


@pytest.fixture
def written_forms(tmp_path: Path):
    """A package exercising how a base can be written.

    Args:
        tmp_path: Per-test directory.

    Returns:
        The scan.
    """
    package = tmp_path / "fx"
    package.mkdir()
    (package / "base.py").write_text(BASE, encoding="utf-8")
    (package / "local.py").write_text(SHADOWING, encoding="utf-8")
    (package / "wrap.py").write_text(SELF_NAMED, encoding="utf-8")
    (package / "forms.py").write_text(
        "from . import base\n"
        "import fx.base\n"
        "import fx.base as aliased\n"
        "from fx import base as frombase\n"
        "from .base import Base as _B\n\n\n"
        "class ViaFromImport(base.Base):\n    pass\n\n\n"
        "class ViaFullDotted(fx.base.Base):\n    pass\n\n\n"
        "class ViaImportAs(aliased.Base):\n    pass\n\n\n"
        "class ViaFromAs(frombase.Base):\n    pass\n\n\n"
        "class ViaAlias(_B):\n    pass\n",
        encoding="utf-8",
    )
    return _scan_source(package)


@pytest.mark.unit
class TestABaseIsPlacedByWhatTheSourceWrote:
    """Y1 and Y2: the two ways a base lost its definition.

    Bases were placed from the bare name, which is the one piece of
    information that cannot tell two definitions apart. `base.Base`
    and a local `Base` reduce to the same text, and so do `_B` and the
    class it aliases.
    """

    def test_a_dotted_base_is_not_the_local_namesake(self, written_forms) -> None:
        """Y1: a wrong constructor, not a missing one.

        `local.py` defines its own `Base` and extends `base.Base`. The
        dotted prefix was dropped, so the subclass took the local
        class's constructor.
        """
        assert written_forms.resolve("local.Other").signature == (
            "Other(client, *, timeout = 1)"
        )

    def test_the_local_namesake_keeps_its_own(self, written_forms) -> None:
        """The control: placing one must not disturb the other."""
        assert written_forms.resolve("local.Base").signature == "Base(local_only)"

    def test_a_class_may_extend_its_own_name(self, written_forms) -> None:
        """Y2: `class Foo(_generated.Foo)` is the usual wrapper shape.

        The import table was consulted AFTER the importing file's own
        definitions, so the base was placed as the subclass itself and
        the walk stopped at the first step with nothing.
        """
        assert written_forms.resolve("wrap.Base").signature == (
            "Base(client, *, timeout = 1)"
        )

    @pytest.mark.parametrize(
        "symbol",
        [
            "forms.ViaFromImport",
            "forms.ViaFullDotted",
            "forms.ViaImportAs",
            "forms.ViaFromAs",
            "forms.ViaAlias",
        ],
    )
    def test_every_written_form_reaches_the_same_base(
        self, written_forms, symbol: str
    ) -> None:
        """Five spellings of one import, one answer.

        Args:
            written_forms: The scan.
            symbol: The subclass to resolve.
        """
        assert written_forms.resolve(symbol).signature.endswith(
            "(client, *, timeout = 1)"
        )


@pytest.mark.unit
class TestADottedBaseChoosesAmongNamesakes:
    """Y1's harder half: the prefix is the only thing that can choose."""

    def test_each_dotted_base_reaches_its_own_module(self, tmp_path: Path) -> None:
        """Two `Clash` classes, selected by the module written."""
        package = tmp_path / "fx"
        package.mkdir()
        (package / "errors.py").write_text(
            "class Clash:\n"
            "    def __init__(self, message, original=None):\n        pass\n",
            encoding="utf-8",
        )
        (package / "models.py").write_text(
            "from attrs import define as _attrs_define\n\n\n"
            "@_attrs_define\nclass Clash:\n    loc: int\n    msg: str\n",
            encoding="utf-8",
        )
        (package / "picks.py").write_text(
            "from . import errors, models\n\n\n"
            "class FromErrors(errors.Clash):\n    pass\n\n\n"
            "class FromModels(models.Clash):\n    pass\n",
            encoding="utf-8",
        )
        scan = _scan_source(package)

        assert scan.resolve("picks.FromErrors").signature == (
            "FromErrors(message, original = None)"
        )
        assert scan.resolve("picks.FromModels").signature == (
            "FromModels(loc: int, msg: str)"
        )


LOCAL_NAMESAKE = """

class Base:
    def __init__(self, local_only):
        self.local_only = local_only


class Other({base}):
    pass
"""


@pytest.mark.unit
class TestABaseIsResolvedTheWayPythonResolvesIt:
    """Z1 and Z2: which binding of a name was in scope.

    Both come from the same question asked two ways. A module may
    bind one name several times, through an import and through its
    own `class` statement, and Python uses whichever binding comes
    last before the statement that reads it. Preferring imports gets
    a rebinding wrong; preferring local definitions gets an import
    wrong. We shipped each of those in turn.
    """

    @pytest.mark.parametrize(
        ("module", "statement", "base"),
        [
            ("f1", "from . import base", "base.Base"),
            ("f2", "from . import base as b", "b.Base"),
            ("f3", "from fx import base", "base.Base"),
            ("f4", "import fx.base as base", "base.Base"),
            ("f5", "import fx.base", "fx.base.Base"),
            ("f6", "from .base import Base as B", "B"),
        ],
    )
    def test_every_import_form_reaches_the_module(
        self, tmp_path: Path, module: str, statement: str, base: str
    ) -> None:
        """Seven ways to name one module, one answer.

        Each file also defines its own `Base`, so a form that loses
        the module silently takes the local class instead. That is a
        wrong constructor rather than a missing one.

        Args:
            tmp_path: Per-test directory.
            module: The module to write.
            statement: The import to write.
            base: How the base is written.
        """
        package = tmp_path / "fx"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "base.py").write_text(
            "class Base:\n"
            "    def __init__(self, client, *, timeout=1):\n"
            "        self.client = client\n",
            encoding="utf-8",
        )
        (package / f"{module}.py").write_text(
            statement + LOCAL_NAMESAKE.format(base=base), encoding="utf-8"
        )

        scan = _scan_source(package)

        assert scan.resolve(f"{module}.Other").signature == (
            "Other(client, *, timeout = 1)"
        )

    def test_a_rebinding_wins_below_the_line_that_makes_it(
        self, tmp_path: Path
    ) -> None:
        """Z2, and a regression we introduced fixing Y2.

        Importing a class and rebinding its name to a subclass is how
        a hand-written layer over generated code is usually written.
        Everything below the rebinding sees the subclass.
        """
        package = tmp_path / "fx"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "base.py").write_text(
            "class Base:\n"
            "    def __init__(self, client, *, timeout=1):\n"
            "        self.client = client\n",
            encoding="utf-8",
        )
        (package / "rebind.py").write_text(
            "from .base import Base\n\n\n"
            "class Base(Base):\n"
            "    def __init__(self, local_only):\n"
            "        super().__init__(local_only)\n\n\n"
            "class Other(Base):\n    pass\n",
            encoding="utf-8",
        )

        scan = _scan_source(package)

        assert scan.resolve("rebind.Other").signature == "Other(local_only)"

    def test_an_import_below_a_class_of_the_same_name_still_wins(
        self, tmp_path: Path
    ) -> None:
        """The other order, which is why neither fixed order works."""
        package = tmp_path / "fx"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "base.py").write_text(
            "class Base:\n"
            "    def __init__(self, client, *, timeout=1):\n"
            "        self.client = client\n",
            encoding="utf-8",
        )
        (package / "reverse.py").write_text(
            "class Base:\n"
            "    def __init__(self, local_only):\n"
            "        self.local_only = local_only\n\n\n"
            "from .base import Base  # noqa: E402\n\n\n"
            "class Other(Base):\n    pass\n",
            encoding="utf-8",
        )

        scan = _scan_source(package)

        assert scan.resolve("reverse.Other").signature == (
            "Other(client, *, timeout = 1)"
        )


@pytest.mark.unit
class TestAModuleLevelAliasRenamesAClass:
    """Z3: `Alias = Base` does what `as` does."""

    def test_a_class_extending_an_alias_reports_the_call(self, tmp_path: Path) -> None:
        """It reported nothing, which is a missing answer not a wrong one."""
        package = tmp_path / "fx"
        package.mkdir()
        (package / "base.py").write_text(
            "class Base:\n"
            "    def __init__(self, client, *, timeout=1):\n"
            "        self.client = client\n",
            encoding="utf-8",
        )
        (package / "aliased.py").write_text(
            "from .base import Base\n\n\nAlias = Base\n\n\n"
            "class Other(Alias):\n    pass\n",
            encoding="utf-8",
        )

        scan = _scan_source(package)

        assert scan.resolve("aliased.Other").signature == (
            "Other(client, *, timeout = 1)"
        )

    def test_an_assignment_inside_a_class_renames_nothing(self, tmp_path: Path) -> None:
        """Only the module body binds a name a base can refer to."""
        package = tmp_path / "fx"
        package.mkdir()
        (package / "m.py").write_text(
            "class Holder:\n    Alias = 3\n\n\nclass Alias:\n"
            "    def __init__(self, own):\n        self.own = own\n\n\n"
            "class Other(Alias):\n    pass\n",
            encoding="utf-8",
        )

        scan = _scan_source(package)

        assert scan.resolve("Other").signature == "Other(own)"
