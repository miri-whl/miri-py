"""The records behind an MCP answer answer questions about themselves.

A `_Definition` says which class it is and what a subclass inherits from
it, a `Binding` when it has run and what its source calls the name, a graph
edge whether it is whole, and a `Resolution` which signature it settles.
"""

from __future__ import annotations

import pytest

from miri_framework.mcp.construction import DefinitionKind, _Definition
from miri_framework.mcp.documents import _GraphEdge
from miri_framework.mcp.imports import Binding
from miri_framework.mcp.resolution import Resolution
from miri_framework.mcp.tables import DefinitionIndex

HERE = "client.py"
ELSEWHERE = "models.py"


def a_class(file: str = HERE, signature: str = "", **fields: bool) -> _Definition:
    """A class definition.

    Args:
        file: Where it is defined.
        signature: How it is constructed, when that is known.
        fields: `takes_nothing`, when it is set.

    Returns:
        The definition.
    """
    return _Definition(
        kind=DefinitionKind.CLASS, file=file, line=1, signature=signature, **fields
    )


@pytest.mark.unit
class TestDefinition:
    """Which class a definition is, and what it hands to a subclass."""

    def test_a_function_is_no_class_in_its_file(self) -> None:
        """Both the kind and the file have to match."""
        function = _Definition(kind=DefinitionKind.FUNCTION, file=HERE)

        assert a_class().is_class_in(HERE)
        assert not a_class().is_class_in(ELSEWHERE)
        assert not function.is_class_in(HERE)

    def test_a_subclass_inherits_the_parameters(self) -> None:
        """The text starts at the parenthesis, so the subclass's name fits."""
        assert a_class(signature="Base(url: str)").constructor_parameters() == (
            "(url: str)"
        )

    def test_a_base_with_no_constructor_hands_nothing_on(self) -> None:
        """An unsigned class, a plain one and a function all hand on nothing."""
        plain = a_class(signature="Plain()", takes_nothing=True)
        function = _Definition(kind=DefinitionKind.FUNCTION, signature="f(a)")

        assert a_class().constructor_parameters() == ""
        assert plain.constructor_parameters() == ""
        assert function.constructor_parameters() == ""

    def test_an_inherited_member_stays_where_it_is_written(self) -> None:
        """Only the kind changes."""
        method = _Definition(kind=DefinitionKind.METHOD, file=HERE, line=7)
        inherited = method.inherited()

        assert inherited.kind is DefinitionKind.METHOD.as_inherited()
        assert (inherited.file, inherited.line) == (HERE, 7)


@pytest.mark.unit
def test_signing_a_class_leaves_its_namesakes_alone() -> None:
    """Only the unsigned class in the named file gains the signature."""
    index = DefinitionIndex()
    for site in (a_class(), a_class(ELSEWHERE), a_class(HERE, "Error(code: int)")):
        index.add("Error", site)

    index.sign("Error", HERE, "Error(message: str)")

    assert [site.signature for site in index.of("Error")] == [
        "Error(message: str)",
        "",
        "Error(code: int)",
    ]


@pytest.mark.unit
class TestBinding:
    """When a binding has run, and what its source calls the name."""

    def test_a_line_reads_what_was_bound_above_it(self) -> None:
        """The binding's own line is too early, and zero is no limit."""
        bound = Binding(4, "pkg.base")

        assert [line for line in (0, 3, 4, 5) if bound.is_bound_before(line)] == [0, 5]

    def test_a_renamed_import_is_followed_by_its_first_name(self) -> None:
        """`from pkg import Base as Alt` is `Base` in `pkg`."""
        assert Binding(1, "pkg", "Base").name_at_source("Alt") == "Base"
        assert Binding(1, "pkg.base").name_at_source("base") == "base"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("edge", "expected"),
    [
        ({"from": "A", "to": "B"}, True),
        ({"from": "A"}, False),
        ({"to": "B"}, False),
        ({"from": "", "to": "B"}, False),
    ],
)
def test_an_edge_needs_both_ends(edge: dict[str, str], expected: bool) -> None:
    """A publisher's edge with an end missing connects nothing."""
    assert _GraphEdge.model_validate(edge).is_complete() is expected


@pytest.mark.unit
class TestResolution:
    """What a resolved symbol settles."""

    def test_only_a_found_symbol_settles_a_signature(self) -> None:
        """A signature on an answer that found nothing is not evidence."""
        assert Resolution(found=True, signature="f(a)").known_signature() == "f(a)"
        assert Resolution(found=True).known_signature() == ""
        assert Resolution(signature="f(a)").known_signature() == ""

    def test_the_precise_kind_wins(self) -> None:
        """`kind` is left out where the standard's vocabulary has no word."""
        assert Resolution(member_kind="attribute").precise_kind() == "attribute"
        assert Resolution(kind="class").precise_kind() == "class"
        assert Resolution().precise_kind() == ""
