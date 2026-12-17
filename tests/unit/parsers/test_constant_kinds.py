"""Every kind of literal `ast.Constant` can hold.

`ConstantValue.value` is `str | int | float | bool | None`, and
`describe_value` handed it `node.value` from any `ast.Constant`. But a
Constant also carries bytes, complex and Ellipsis, so:

- `...` raised ValidationError, and `...` is the body of every Protocol
  method, every stub and every overload. One such file failed the whole
  manifest, reported as "1 source file(s) did not parse" with advice to
  install a newer interpreter - while the file parsed fine under `ast`
  and the fault was ours. `requests` 2.34.2 was unanalysable for this
  reason alone.
- `1j` raised the same way.
- `b"x"` did not raise. It validated by coercion, so bytes and str both
  recorded the string "x" and the manifest could not tell them apart.

Found by scoring real wheels from PyPI rather than our own fixtures,
none of which contained a Protocol, a stub or a bytes literal
(miri-py #58).
"""

from __future__ import annotations

import ast

import pytest

from miri_py.features.generate.engine.parsers.analysis.nodes import (
    ConstantValue,
    OpaqueValue,
    describe_value,
)


def _described(source: str):
    """Describe a single literal expression.

    Args:
        source: A Python expression.

    Returns:
        The analysed value.
    """
    return describe_value(ast.parse(source, mode="eval").body)


@pytest.mark.unit
class TestEveryConstantKindIsHandled:
    """No kind of literal may raise, and none may be coerced."""

    @pytest.mark.parametrize(
        ("source", "type_name", "value"),
        [
            ('"x"', "str", "x"),
            ("7", "int", 7),
            ("1.5", "float", 1.5),
            ("True", "bool", True),
            ("None", "NoneType", None),
        ],
    )
    def test_a_representable_literal_keeps_its_value(
        self, source: str, type_name: str, value
    ):
        """These four plus None are what the document can carry."""
        described = _described(source)
        assert isinstance(described, ConstantValue)
        assert (described.type, described.value) == (type_name, value)

    @pytest.mark.parametrize(
        ("source", "type_name"),
        [("...", "ellipsis"), ("1j", "complex"), ('b"x"', "bytes")],
    )
    def test_an_unrepresentable_literal_is_reported_by_type(
        self, source: str, type_name: str
    ):
        """Reported, not coerced, and above all not raised."""
        described = _described(source)
        assert isinstance(described, OpaqueValue)
        assert described.type == type_name

    def test_bytes_and_str_are_distinguishable(self):
        """Coercion made `b"x"` and `"x"` the same entry."""
        assert _described('b"x"') != _described('"x"')

    def test_a_protocol_body_does_not_fail_analysis(self):
        """The construct that made a real package unanalysable."""
        module = ast.parse(
            "from typing import Protocol\n\n\n"
            "class SupportsRead(Protocol):\n"
            "    def read(self, length: int = ..., /) -> bytes: ...\n"
        )
        # Every Constant in the tree, which is what the walk reaches.
        for node in ast.walk(module):
            if isinstance(node, ast.Constant):
                describe_value(node)


@pytest.mark.unit
class TestASignatureSurvivesAnUnrepresentableDefault:
    """Routing a literal to `OpaqueValue` must not cost the signature.

    0.8.5 stopped `= ...` failing the whole manifest by describing it as
    opaque. But `_rendered_default` declines an opaque value, and
    `render_signature` omits the signature when any default cannot be
    reproduced, so every overload and most stubs silently lost theirs
    (reported against 0.8.5, where the previous behaviour was no
    manifest at all).

    All three kinds are reproducible exactly: `repr` is the source
    spelling for bytes and complex, and `...` is the spelling for
    Ellipsis, whose `repr` is the name `Ellipsis` instead.
    """

    def test_each_kind_carries_its_source_spelling(self):
        """The spelling is what lets the signature be rendered."""
        assert _described("...").spelling == "..."
        assert _described("1j").spelling == "1j"
        assert _described('b"x"').spelling == "b'x'"

    def test_a_real_expression_carries_none(self):
        """A `Call` has no spelling this analysis knows.

        Guessing one would put an invention in a document a consumer
        reads as fact, so these are still declined.
        """
        assert _described("make_default()").spelling == ""

    def test_the_signature_renders_for_all_three(self):
        """The reported case: a Protocol-style declaration."""
        import ast

        from miri_py.features.generate.engine.api_index import (
            ApiParameter,
            render_signature,
        )
        from miri_py.features.generate.engine.parsers.analysis.nodes import (
            ParameterKind,
        )

        source = "def read(self, n: int = ..., f: bytes = b'x', s: complex = 1j): ..."
        function = ast.parse(source).body[0]
        parameters = [
            ApiParameter(
                name=argument.arg,
                type_annotation=ast.unparse(argument.annotation),
                default=describe_value(default),
                kind=ParameterKind.POSITIONAL,
                position=index,
            )
            for index, (argument, default) in enumerate(
                zip(function.args.args[1:], function.args.defaults, strict=True)
            )
        ]
        assert render_signature("read", parameters, "bytes") == (
            "read(n: int = ..., f: bytes = b'x', s: complex = 1j) -> bytes"
        )
