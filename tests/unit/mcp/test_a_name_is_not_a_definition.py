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
            ("OpenModel", "OpenModel(**data: Any)"),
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
