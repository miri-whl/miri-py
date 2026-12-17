"""Unit tests for the rendered `api_index` signature.

`sdk-manifest-v1` declares `signature` optional and defines it as "the
component's call signature as it appears in source … an AST fact". The
standard's own sample SDK omits it and so did our generator, which is why
`MIRI-PY-043`'s signature clause has never been exercisable by anybody's
artifact — the committee named that as a defect of theirs landing in
0.8.0. Emitting it is our half.

"As it appears in source" is a strong claim, so these tests check it two
ways. The property tests parse the rendered string back with `ast` —
a signature that is not valid Python is not a signature, and that check
found a real bug the hand-written expectations missed: the `/` and `*`
markers were emitted once per remaining parameter rather than once at
each boundary, producing
`configure(source, /, label, /, *extra, /, strict, /, ...)`.

The declining tests cover the other half. The analysis keeps four shapes
of default and only two retain enough to reproduce — a sequence keeps its
length and not its contents, an opaque value keeps nothing — so a
signature is omitted rather than approximated. The field's optionality is
what makes that the honest answer: a consumer "MUST NOT assume its
presence", but anything present is read as fact.
"""

from __future__ import annotations

import ast
from typing import Final

import pytest

from miri_py.features.generate.engine.api_index import render_signature
from miri_py.features.generate.engine.parsers.analysis.nodes import (
    AnalyzedParameter,
    ConstantValue,
    NameValue,
    OpaqueValue,
    ParameterKind,
    SequenceValue,
)

#: The example `sdk-manifest-v1` gives for the field, which the renderer
#: has to reproduce exactly rather than approximately.
SCHEMA_EXAMPLE: Final[str] = "Greeter(language: str = 'en')"


def _parameter(
    name: str,
    annotation: str | None = None,
    default: object | None = None,
    kind: ParameterKind = ParameterKind.POSITIONAL,
) -> AnalyzedParameter:
    """One analyzed parameter.

    Args:
        name: Its name.
        annotation: Its type annotation, if any.
        default: Its analyzed default, if any.
        kind: Positional, keyword-only, var-positional and so on.

    Returns:
        The parameter.
    """
    return AnalyzedParameter(
        name=name, type_annotation=annotation, default=default, kind=kind
    )


@pytest.mark.unit
class TestItReproducesSource:
    """The rendered text must be what a caller would have written."""

    def test_the_schema_example_renders_exactly(self) -> None:
        """`Greeter(language: str = 'en')`, to the character.

        PEP 8 spaces an annotated default and closes up a bare one, and
        `repr` supplies the quoting — so matching this is what fixes the
        spacing and quoting conventions, rather than a choice made here.
        """
        rendered = render_signature(
            "Greeter",
            [_parameter("language", "str", ConstantValue(value="en"))],
        )

        assert rendered == SCHEMA_EXAMPLE

    @pytest.mark.parametrize(
        ("annotation", "default", "expected"),
        [
            (None, ConstantValue(value=1), "f(x=1)"),
            ("int", ConstantValue(value=1), "f(x: int = 1)"),
            ("int | None", ConstantValue(value=None), "f(x: int | None = None)"),
            ("str", ConstantValue(value=""), "f(x: str = '')"),
            ("float", ConstantValue(value=1.5), "f(x: float = 1.5)"),
            ("bool", ConstantValue(value=False), "f(x: bool = False)"),
            ("int", NameValue(name="DEFAULT_SIZE"), "f(x: int = DEFAULT_SIZE)"),
            ("list", SequenceValue(type="List", length=0), "f(x: list = [])"),
            ("dict", SequenceValue(type="Dict", length=0), "f(x: dict = {})"),
        ],
    )
    def test_each_renderable_default(
        self, annotation: str | None, default: object, expected: str
    ) -> None:
        """Every default shape the analysis can reproduce."""
        assert render_signature("f", [_parameter("x", annotation, default)]) == expected

    def test_an_unannotated_return_is_not_invented(self) -> None:
        """No `-> Any` where the source says nothing.

        The entry's `returns` field defaults to `Any` for an unannotated
        function, so the signature is built from the RAW annotation.
        Rendering the default would put a claim in a field the schema
        calls an AST fact.
        """
        assert render_signature("f", [], returns=None) == "f()"
        assert render_signature("f", [], returns="str") == "f() -> str"


@pytest.mark.unit
class TestItIsValidPython:
    """A signature that will not parse is not a signature."""

    @pytest.mark.parametrize(
        "parameters",
        [
            pytest.param([], id="no-parameters"),
            pytest.param(
                [_parameter("a", None, None, ParameterKind.POSITIONAL_ONLY)],
                id="one-positional-only",
            ),
            pytest.param(
                [
                    _parameter("a", None, None, ParameterKind.POSITIONAL_ONLY),
                    _parameter("b", None, None, ParameterKind.POSITIONAL_ONLY),
                ],
                id="all-positional-only",
            ),
            pytest.param(
                [
                    _parameter("a", None, None, ParameterKind.POSITIONAL_ONLY),
                    _parameter("b"),
                ],
                id="positional-only-then-positional",
            ),
            pytest.param(
                [
                    _parameter("a"),
                    _parameter("b", None, None, ParameterKind.KEYWORD_ONLY),
                    _parameter("c", None, None, ParameterKind.KEYWORD_ONLY),
                ],
                id="two-keyword-only-no-varargs",
            ),
            pytest.param(
                [
                    _parameter("args", None, None, ParameterKind.VAR_POSITIONAL),
                    _parameter("b", None, None, ParameterKind.KEYWORD_ONLY),
                ],
                id="keyword-only-after-varargs",
            ),
            pytest.param(
                [
                    _parameter("p", None, None, ParameterKind.POSITIONAL_ONLY),
                    _parameter("q"),
                    _parameter("args", None, None, ParameterKind.VAR_POSITIONAL),
                    _parameter("k1", None, None, ParameterKind.KEYWORD_ONLY),
                    _parameter(
                        "k2", None, ConstantValue(value=3), ParameterKind.KEYWORD_ONLY
                    ),
                    _parameter("kw", None, None, ParameterKind.VAR_KEYWORD),
                ],
                id="every-kind-at-once",
            ),
        ],
    )
    def test_the_rendered_signature_parses(
        self, parameters: list[AnalyzedParameter]
    ) -> None:
        """Python itself is the oracle for "as it appears in source".

        Asserting against strings written by hand proves only that the
        renderer agrees with whoever wrote the expectation. `ast.parse`
        does not: it rejected the duplicated `/` markers that a set of
        hand-written expectations had passed.
        """
        rendered = render_signature("f", parameters)
        assert rendered is not None

        ast.parse(f"def {rendered}: ...")

    def test_a_marker_appears_once_at_its_boundary(self) -> None:
        """The specific regression: one `/` and one `*`, not one each.

        The first version keyed the markers on "any earlier parameter was
        positional-only", so every remaining parameter got another `/`.
        The generation corpus caught it, which is what the corpus is for.
        """
        rendered = render_signature(
            "configure",
            [
                _parameter("source", None, None, ParameterKind.POSITIONAL_ONLY),
                _parameter("label"),
                _parameter("extra", None, None, ParameterKind.VAR_POSITIONAL),
                _parameter("strict", None, None, ParameterKind.KEYWORD_ONLY),
                _parameter(
                    "retries", None, ConstantValue(value=3), ParameterKind.KEYWORD_ONLY
                ),
                _parameter("options", None, None, ParameterKind.VAR_KEYWORD),
            ],
        )

        assert rendered == (
            "configure(source, /, label, *extra, strict, retries=3, **options)"
        )
        assert rendered.count("/") == 1
        # A `*` appears only as the varargs prefix here, never as a bare
        # separator, because `*extra` already opens the keyword-only group.
        assert rendered.count(", *,") == 0


@pytest.mark.unit
class TestItDeclinesRatherThanGuesses:
    """An unreproducible default omits the signature entirely."""

    @pytest.mark.parametrize(
        ("default", "why"),
        [
            (
                SequenceValue(type="List", length=2),
                "the analysis keeps the length, not the contents",
            ),
            (
                SequenceValue(type="Dict", length=3),
                "same for a mapping",
            ),
            (
                OpaqueValue(type="Call"),
                "a call default keeps nothing at all",
            ),
            (
                OpaqueValue(type="Attribute"),
                "an enum-member default keeps no dotted path",
            ),
        ],
    )
    def test_an_unreproducible_default_omits_the_whole_signature(
        self, default: object, why: str
    ) -> None:
        """Omitting is what the field's optionality is for.

        The alternatives are both worse: dropping the default implies the
        parameter is required, and inventing one puts a guess in a field
        a consumer reads as fact and a delta check compares across
        releases.
        """
        assert render_signature("f", [_parameter("x", "list", default)]) is None, why

    def test_one_bad_default_declines_the_signature_not_the_parameter(self) -> None:
        """A partial signature would be a false statement about the rest."""
        rendered = render_signature(
            "f",
            [
                _parameter("good", "int", ConstantValue(value=1)),
                _parameter("bad", "list", OpaqueValue(type="Call")),
            ],
        )

        assert rendered is None

    def test_a_parameter_with_no_default_is_always_renderable(self) -> None:
        """Declining is about defaults, not about parameters."""
        assert render_signature("f", [_parameter("x", "int")]) == "f(x: int)"
