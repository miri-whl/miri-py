"""The shapes a generated SDK actually has, which we kept missing.

`openapi-python-client` writes `from attrs import define as _attrs_define`
on every model it emits. miri matched decorators by the spelling at the
use site, so none of them was a field-constructed class: 487 of one
SDK's 1,259 indexed classes, 305 of them with required arguments, were
published as `Name()` and reconstructed as nothing. Regenerating did
not help, because the producer shares the table (reported as W1).

The same report found three more shapes a static reader meets in a real
typed SDK and we did not handle: a constructor inherited from a base in
the same package (W2), two classes sharing a bare name (W3), and
qualified lookups that resolved to the right file with an empty
signature (W4).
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


def _written(root: Path, files: dict[str, str]) -> Path:
    """Write a package from a path-to-source mapping.

    Args:
        root: Where to put it.
        files: Package-relative path to module source.

    Returns:
        The package directory.
    """
    package = root / "pkg"
    for name, source in files.items():
        path = package / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return package


@pytest.mark.unit
class TestADecoratorIsResolvedNotSpelled:
    """W1: the alias the generator writes on every model."""

    ALIASED = (
        "from attrs import define as _attrs_define, field as _attrs_field\n"
        "from pydantic import BaseModel as _Base\n"
        "from dataclasses import dataclass as dc\n"
        "import attrs\n\n\n"
        "@_attrs_define\nclass Generated:\n"
        "    total: int\n"
        "    status: str = _attrs_field(default='')\n\n\n"
        "@attrs.define\nclass Dotted:\n    name: str\n\n\n"
        "@dc\nclass Renamed:\n    size: int\n\n\n"
        "class Modelled(_Base):\n    field_a: str\n"
    )

    @pytest.mark.parametrize(
        ("symbol", "expected"),
        [
            ("Generated", "Generated(total: int, status: str = '')"),
            ("Dotted", "Dotted(name: str)"),
            ("Renamed", "Renamed(size: int)"),
            ("Modelled", "Modelled(*, field_a: str)"),
        ],
    )
    def test_each_alias_form_is_recognised(
        self, tmp_path: Path, symbol: str, expected: str
    ) -> None:
        """Four spellings of the same two libraries.

        Args:
            tmp_path: Per-test directory.
            symbol: The class to resolve.
            expected: The call it should report.
        """
        package = _written(tmp_path, {"m.py": self.ALIASED})

        assert _scan_source(package).resolve(symbol).signature == expected


@pytest.mark.unit
class TestAnInheritedConstructorIsFollowed:
    """W2: an inherited field was followed and an inherited `__init__` was not."""

    HIERARCHY = {
        "m.py": (
            "class SDKError(Exception):\n"
            "    def __init__(self, message: str, status: int = 0) -> None:\n"
            "        pass\n\n\n"
            "class NotFoundError(SDKError):\n    pass\n\n\n"
            "class Deeper(NotFoundError):\n    pass\n\n\n"
            "class Explicit(SDKError):\n"
            "    def __init__(self, own: str) -> None:\n        pass\n"
        )
    }

    def test_a_subclass_reports_the_base_s_constructor(self, tmp_path: Path) -> None:
        """`NotFoundError` is the one a caller catches most."""
        package = _written(tmp_path, self.HIERARCHY)

        assert _scan_source(package).resolve("NotFoundError").signature == (
            "NotFoundError(message: str, status: int = 0)"
        )

    def test_it_reaches_through_more_than_one_level(self, tmp_path: Path) -> None:
        """Nearest ancestor that declares one, not nearest parent."""
        package = _written(tmp_path, self.HIERARCHY)

        assert (
            _scan_source(package)
            .resolve("Deeper")
            .signature.startswith("Deeper(message: str")
        )

    def test_a_declared_constructor_still_wins(self, tmp_path: Path) -> None:
        """The control. What the class writes beats what it inherits."""
        package = _written(tmp_path, self.HIERARCHY)

        assert _scan_source(package).resolve("Explicit").signature == (
            "Explicit(own: str)"
        )


@pytest.mark.unit
class TestTwoClassesMayShareAName:
    """W3: 17 names in one SDK are defined in more than one module."""

    DUPLICATES = {
        "models/error_response.py": (
            "from attrs import define as _attrs_define\n\n\n"
            "@_attrs_define\nclass ErrorResponse:\n    code: str\n    message: str\n"
        ),
        "utils/response_helpers.py": (
            "from pydantic import BaseModel\n\n\n"
            "class ErrorResponse(BaseModel):\n    detail: str = ''\n"
        ),
    }

    def test_a_namesake_does_not_lend_its_base(self, tmp_path: Path) -> None:
        """The attrs class is positional; the Pydantic one is not.

        Inheritance is looked up by bare name, so the attrs
        `ErrorResponse` picked up `BaseModel` from its namesake and was
        rendered keyword-only when its parameters are positional.
        """
        scan = _scan_source(_written(tmp_path, self.DUPLICATES))

        attrs_one = scan.resolve("models.error_response.ErrorResponse").signature
        assert attrs_one == "ErrorResponse(code: str, message: str)"
        assert "*" not in attrs_one

    def test_the_other_definition_is_reachable(self, tmp_path: Path) -> None:
        """The qualified form is the only way to the second of two."""
        scan = _scan_source(_written(tmp_path, self.DUPLICATES))

        assert scan.resolve("utils.response_helpers.ErrorResponse").signature == (
            "ErrorResponse(*, detail: str = '')"
        )


@pytest.mark.unit
class TestAQualifiedLookupCarriesTheSignature:
    """W4: it resolved to the right file with the signature missing.

    The constructor is attached by a pass that runs after the parse, and
    the qualified aliases were registered during it, so they pointed at
    the record from before that pass.
    """

    def test_every_form_reports_the_same_call(self, tmp_path: Path) -> None:
        """Bare, module-qualified and package-qualified."""
        package = _written(
            tmp_path,
            {
                "models/gateway.py": (
                    "from pydantic import BaseModel\n\n\n"
                    "class LegacyGatewayStats(BaseModel):\n"
                    "    name: str = ''\n"
                )
            },
        )
        scan = _scan_source(package)
        forms = (
            "LegacyGatewayStats",
            "models.gateway.LegacyGatewayStats",
            "pkg.models.gateway.LegacyGatewayStats",
        )

        reported = {scan.resolve(form).signature for form in forms}

        assert reported == {"LegacyGatewayStats(*, name: str = '')"}


@pytest.mark.unit
class TestVarargsKeepTheirAnnotations:
    """W5: five false disputes came from rendering `*args` bare."""

    def test_star_args_and_kwargs_are_annotated(self, tmp_path: Path) -> None:
        """A producer publishing `*args: object` was not disagreeing."""
        package = _written(
            tmp_path,
            {
                "m.py": (
                    "from typing import Any\n\n\n"
                    "def call_generated(*args: object, **kwargs: Any) -> Any:\n"
                    "    return None\n"
                )
            },
        )

        assert _scan_source(package).resolve("call_generated").signature == (
            "call_generated(*args: object, **kwargs: Any) -> Any"
        )

    def test_an_unannotated_vararg_stays_bare(self, tmp_path: Path) -> None:
        """The control: nothing is invented where nothing was written."""
        package = _written(
            tmp_path, {"m.py": "def plain(*args, **kwargs):\n    return None\n"}
        )

        assert _scan_source(package).resolve("plain").signature == (
            "plain(*args, **kwargs)"
        )


@pytest.mark.unit
class TestEverySignatureParses:
    """The property their sweep checks, asserted over all the shapes above."""

    def test_nothing_rendered_here_fails_to_parse(self, tmp_path: Path) -> None:
        """Six unparsable signatures in 0.9.0, zero in 0.10.0."""
        package = _written(
            tmp_path,
            {
                "m.py": TestADecoratorIsResolvedNotSpelled.ALIASED,
                **TestAnInheritedConstructorIsFollowed.HIERARCHY,
            },
        )
        scan = _scan_source(package)

        rendered = [
            site.signature
            for sites in scan.definitions.values()
            for site in sites
            if site.signature
        ]

        assert rendered
        for signature in rendered:
            ast.parse("def f" + signature[signature.index("(") :] + ": pass")


@pytest.mark.unit
class TestAnAmbiguousAncestorIsPlacedByItsImports:
    """W3's deeper half: the hop that is not the first one.

    Carrying the starting class's own bases fixed a class whose
    PARENT was ambiguous. A class whose grandparent is ambiguous was
    still walked by bare name, so it collected the fields of the wrong
    definition. Each definition's bases are now placed against the
    file that defines them: the importing file itself, the module its
    import names, or the only module defining that name.
    """

    AMBIGUOUS = {
        "models/base.py": (
            "from attrs import define as _attrs_define\n\n\n"
            "@_attrs_define\nclass Shared:\n    code: str\n"
        ),
        "utils/base.py": (
            "from pydantic import BaseModel\n\n\n"
            "class Shared(BaseModel):\n    detail: str = ''\n"
        ),
        "models/middle.py": "from .base import Shared\n\n\nclass Middle(Shared):\n    pass\n",
        "utils/middle.py": "from .base import Shared\n\n\nclass Other(Shared):\n    pass\n",
        "models/leaf.py": "from .middle import Middle\n\n\nclass Leaf(Middle):\n    pass\n",
    }

    def test_each_branch_inherits_from_its_own_namesake(self, tmp_path: Path) -> None:
        """Two `Shared` classes, one attrs and one Pydantic.

        Walked by name, `Other` took the attrs class's field and the
        Pydantic class's keyword-only calling convention, which is a
        constructor neither class has.
        """
        scan = _scan_source(_written(tmp_path, self.AMBIGUOUS))

        assert scan.resolve("models.middle.Middle").signature == "Middle(code: str)"
        assert scan.resolve("utils.middle.Other").signature == (
            "Other(*, detail: str = '')"
        )

    def test_it_holds_two_hops_up(self, tmp_path: Path) -> None:
        """`Leaf` reaches `Shared` through `Middle`."""
        scan = _scan_source(_written(tmp_path, self.AMBIGUOUS))

        assert scan.resolve("models.leaf.Leaf").signature == "Leaf(code: str)"


@pytest.mark.unit
class TestTheAnswerSaysWhatItDidNotSettle:
    """Two facts the resolve payload could not previously carry.

    Both are FIELDS, and neither touches `evidence`. §3.6.1 closes
    that vocabulary, and a consumer meeting an unknown value there
    must treat the response as unprocessable, so adding one would
    break every peer. An unknown field is ignorable.
    """

    def test_an_ambiguous_name_reports_how_many_it_found(self, tmp_path: Path) -> None:
        """W3: "an answer that silently picks one reads as complete"."""
        scan = _scan_source(_written(tmp_path, TestTwoClassesMayShareAName.DUPLICATES))

        assert scan.resolve("ErrorResponse").definitions == 2

    def test_one_definition_still_reports_one(self, tmp_path: Path) -> None:
        """Never omitted as a shorthand for one.

        It was, on the reasoning that saying "1" everywhere is noise.
        The standards maintainers pointed out that this reproduces the
        mistake §4.1 calls out for `truncated`: an absent count means
        either "exactly one" or "this surface does not count
        definitions", and those warrant different trust. That is the
        argument the field exists to make, so omitting it undoes the
        field.
        """
        package = _written(tmp_path, {"m.py": "class Only:\n    pass\n"})

        assert _scan_source(package).resolve("Only").definitions == 1

    def test_a_name_that_was_not_found_counts_nothing(self, tmp_path: Path) -> None:
        """The count is about what was resolved, not about absence.

        Reporting 0 for a name we did not find would be a claim about
        the package rather than about the answer, and this surface
        never establishes absence.
        """
        package = _written(tmp_path, {"m.py": "class Only:\n    pass\n"})

        assert _scan_source(package).resolve("NoSuchThing").definitions is None

    def test_a_member_of_an_outside_base_may_still_exist(self, tmp_path: Path) -> None:
        """C12: `model_dump` is defined by `pydantic.BaseModel`.

        No reading of this package's source will show it, and
        `not-in-source` is also what a name nobody defined anywhere
        gets.
        """
        package = _written(
            tmp_path,
            {
                "m.py": (
                    "from pydantic import BaseModel\n\n\n"
                    "class Cell(BaseModel):\n    name: str = ''\n"
                )
            },
        )

        assert _scan_source(package).resolve("Cell.model_dump").may_be_inherited

    def test_it_reaches_through_the_whole_ancestry(self, tmp_path: Path) -> None:
        """The package's own error base extends `Exception`.

        Stopping at the direct bases answered "no" for exactly the
        hierarchies this exists to describe.
        """
        package = _written(
            tmp_path,
            {
                "m.py": (
                    "class SDKError(Exception):\n    pass\n\n\n"
                    "class NotFoundError(SDKError):\n    pass\n"
                )
            },
        )

        assert (
            _scan_source(package)
            .resolve("NotFoundError.with_traceback")
            .may_be_inherited
        )

    def test_a_name_nobody_defines_claims_nothing(self, tmp_path: Path) -> None:
        """The control, and the distinction the field exists to make."""
        package = _written(tmp_path, {"m.py": "class Only:\n    pass\n"})
        scan = _scan_source(package)

        assert scan.resolve("NoSuchThing").may_be_inherited is None
        assert scan.resolve("NoSuchOwner.member").may_be_inherited is None
