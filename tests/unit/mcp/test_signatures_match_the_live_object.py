"""A reconstructed signature has to be a call that actually works.

The 0.9.0 consumer re-test swept all 615 signatures miri reported for a
real 1,259-class SDK against `inspect.signature` and found 18 wrong
(reported as V1 to V4). Every one came from a library's own rule about
how it builds a constructor, and from miri knowing only Pydantic's
simplest spelling:

* Pydantic takes the default from the first POSITIONAL argument too,
  so `Field(None, description=...)` is optional and `Field(...)` is
  required. Reading only `default=` called ten models' optional fields
  required.
* attrs strips one leading underscore, honours `alias=`, takes
  `kw_only` per field and omits `init=False`. Missing all four made
  the SDK's two client entry points uncallable as printed, and one of
  them was not valid Python.
* A default cut at a fixed width left `= AlertResolutionStatusValue.PENDI...`.
* A Pydantic field with an alias is passed BY the alias unless the
  model opts in, and a model that ignores unknown keys accepts the
  wrong spelling and silently drops the value.

These assert against the rules rather than against a recorded string,
and every case parses the result, because "does not parse" was itself
one of the defects.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from miri_framework.mcp.source import _scan_source


def _signature(tmp_path: Path, source: str, symbol: str) -> str:
    """Scan a one-module package and return one reconstructed call.

    Args:
        tmp_path: Where to write the package.
        source: The module's source.
        symbol: The class to look up.

    Returns:
        The reconstructed signature, or "".
    """
    package = tmp_path / "pkg"
    package.mkdir(exist_ok=True)
    (package / "models.py").write_text(source, encoding="utf-8")
    return _scan_source(package).resolve(symbol).signature or ""


def _parsed(signature: str) -> dict[str, tuple[str, bool]]:
    """One rendered signature as (name -> (kind, required)).

    The same shape the reporter's sweep builds, so a failure here
    reads the way their report does.

    Args:
        signature: `Name(params)` as miri renders it.

    Returns:
        Each parameter's passing style and whether it is required.

    Raises:
        SyntaxError: When the rendered text is not valid Python, which
            is itself a defect this file guards.
    """
    arguments = (
        ast.parse("def f" + signature[signature.index("(") :] + ": pass").body[0].args
    )
    positional = arguments.posonlyargs + arguments.args
    first_default = len(positional) - len(arguments.defaults)
    out: dict[str, tuple[str, bool]] = {
        a.arg: ("positional", index < first_default)
        for index, a in enumerate(positional)
    }
    out.update(
        {
            a.arg: ("keyword", d is None)
            for a, d in zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True)
        }
    )
    return out


@pytest.mark.unit
class TestPydanticDefaults:
    """V1: the positional default is a default."""

    def test_a_positional_none_is_an_optional_field(self, tmp_path: Path) -> None:
        """`Field(None, description=...)` does not have to be passed."""
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class PolicyItem(BaseModel):\n"
            "    severity: str | None = Field(None, description='override')\n",
            "PolicyItem",
        )

        assert _parsed(signature)["severity"] == ("keyword", False)

    def test_a_positional_ellipsis_is_still_required(self, tmp_path: Path) -> None:
        """`Field(...)` is the positional spelling of "required".

        The control for the test above. Telling the two apart by the
        VALUE is the whole fix; telling them apart by position is what
        made ten models wrong.
        """
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class PolicyItem(BaseModel):\n"
            "    name: str = Field(..., description='required')\n",
            "PolicyItem",
        )

        assert _parsed(signature)["name"] == ("keyword", True)


@pytest.mark.unit
class TestAttrsClasses:
    """V2: four separate attrs rules, and the SDK's clients need all of them."""

    SOURCE = (
        "from typing import Any\n"
        "from attrs import define, field as _attrs_field\n\n\n"
        "@define\nclass Client:\n"
        "    _base_url: str = _attrs_field(alias='base_url')\n"
        "    raise_on_unexpected_status: bool = _attrs_field("
        "default=False, kw_only=True)\n\n\n"
        "@define\nclass ErrorResponse:\n"
        "    code: str = _attrs_field()\n"
        "    additional_properties: dict[str, Any] = _attrs_field("
        "init=False, factory=dict)\n"
    )

    def test_an_aliased_private_field_is_the_required_argument(
        self, tmp_path: Path
    ) -> None:
        """`Client(raise_on_unexpected_status=False)` raised TypeError.

        `_base_url` was dropped for starting with an underscore, so the
        one argument the class demands was missing from the call miri
        printed.
        """
        parsed = _parsed(_signature(tmp_path, self.SOURCE, "Client"))

        assert parsed["base_url"] == ("positional", True)
        assert "_base_url" not in parsed

    def test_a_keyword_only_field_lands_after_the_star(self, tmp_path: Path) -> None:
        """attrs sets `kw_only` per field, not per class."""
        parsed = _parsed(_signature(tmp_path, self.SOURCE, "Client"))

        assert parsed["raise_on_unexpected_status"] == ("keyword", False)

    def test_an_init_false_field_is_not_an_argument(self, tmp_path: Path) -> None:
        """The class sets it for itself; listing it invents a parameter."""
        parsed = _parsed(_signature(tmp_path, self.SOURCE, "ErrorResponse"))

        assert "additional_properties" not in parsed
        assert parsed["code"] == ("positional", True)

    def test_a_required_field_never_follows_a_defaulted_one(
        self, tmp_path: Path
    ) -> None:
        """The rendering has to be valid Python.

        `AuthenticatedClient(raise_on_unexpected_status: bool = False,
        token: str, ...)` does not parse, so the reporter's sweep could
        not even read it.
        """
        source = (
            "from attrs import define, field as _attrs_field\n\n\n"
            "@define\nclass AuthenticatedClient:\n"
            "    raise_on_unexpected_status: bool = _attrs_field("
            "default=False, kw_only=True)\n"
            "    token: str = _attrs_field()\n"
        )

        # Raises SyntaxError if the groups are emitted in source order.
        parsed = _parsed(_signature(tmp_path, source, "AuthenticatedClient"))

        assert parsed["token"] == ("positional", True)
        assert parsed["raise_on_unexpected_status"] == ("keyword", False)


@pytest.mark.unit
class TestLongDefaults:
    """V3: a default cut at a fixed width is not a signature."""

    def test_an_over_long_default_is_elided_whole(self, tmp_path: Path) -> None:
        """`...` parses and reads as "there is a default, not shown"."""
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class AlertBase(BaseModel):\n"
            "    resolution_status: str = Field(default="
            "AlertResolutionStatusValue.PENDING_REVIEW_BY_OPERATOR)\n",
            "AlertBase",
        )

        assert _parsed(signature)["resolution_status"] == ("keyword", False)
        assert "PENDI..." not in signature


@pytest.mark.unit
class TestAliasedFields:
    """V4: print the spelling the model actually accepts."""

    def test_an_alias_is_printed_where_the_name_is_rejected(
        self, tmp_path: Path
    ) -> None:
        """The worst kind of wrong: the call runs and drops the value."""
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, Field\n\n\n"
            "class LegacyGatewayStats(BaseModel):\n"
            "    deprecation_notice: str = Field('', alias='_deprecated')\n",
            "LegacyGatewayStats",
        )

        assert "_deprecated" in _parsed(signature)
        assert "deprecation_notice" not in _parsed(signature)

    def test_the_name_is_kept_where_the_model_accepts_it(self, tmp_path: Path) -> None:
        """`populate_by_name=True` means both spellings construct."""
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, ConfigDict, Field\n\n\n"
            "class Packet(BaseModel):\n"
            "    model_config = ConfigDict(populate_by_name=True)\n"
            "    application_name: str = Field('', alias='app_name')\n",
            "Packet",
        )

        assert "application_name" in _parsed(signature)

    def test_alias_choices_listing_the_name_keeps_the_name(
        self, tmp_path: Path
    ) -> None:
        """`AliasChoices('msg', 'message')` accepts `msg`."""
        signature = _signature(
            tmp_path,
            "from pydantic import BaseModel, Field, AliasChoices\n\n\n"
            "class ValidationErrorItem(BaseModel):\n"
            "    msg: str = Field('', validation_alias="
            "AliasChoices('msg', 'message'))\n",
            "ValidationErrorItem",
        )

        assert "msg" in _parsed(signature)


@pytest.mark.unit
class TestTheUnderscoreRuleIsAttrsAlone:
    """Each library names an underscored field its own way.

    attrs' rule (strip one leading underscore) was applied to every class,
    so a dataclass whose `__init__` takes `_spent` was published as taking
    `spent`, and a Pydantic private attribute was published as a parameter
    the model does not accept. Each case is checked against the live
    object, which is what a consumer's call has to satisfy.
    """

    SOURCE = (
        "import threading\n"
        "from dataclasses import dataclass, field\n"
        "from pydantic import BaseModel, PrivateAttr\n\n\n"
        "@dataclass\nclass Ledger:\n"
        "    key: bytes\n"
        "    _spent: set = field(default_factory=set)\n\n\n"
        "class Settings(BaseModel):\n"
        "    name: str\n"
        "    _cache: dict = PrivateAttr(default_factory=dict)\n"
    )

    def _live(self, tmp_path: Path, symbol: str) -> set[str]:
        """The parameter names the live class takes.

        Args:
            tmp_path: Where the module was written.
            symbol: The class.

        Returns:
            Its constructor's parameter names.
        """
        import importlib.util
        import inspect

        spec = importlib.util.spec_from_file_location(
            "underscore_models", tmp_path / "pkg" / "models.py"
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return set(inspect.signature(getattr(module, symbol)).parameters)

    def test_a_dataclass_keeps_the_underscore(self, tmp_path: Path) -> None:
        """`Ledger(key, _spent=...)` is the call the dataclass takes."""
        parsed = _parsed(_signature(tmp_path, self.SOURCE, "Ledger"))

        assert set(parsed) == self._live(tmp_path, "Ledger") == {"key", "_spent"}

    def test_a_pydantic_private_attribute_is_not_a_parameter(
        self, tmp_path: Path
    ) -> None:
        """`Settings(cache=...)` would be a key the model ignores or rejects."""
        parsed = _parsed(_signature(tmp_path, self.SOURCE, "Settings"))

        assert set(parsed) == {"name"}
        assert "cache" not in self._live(tmp_path, "Settings")
