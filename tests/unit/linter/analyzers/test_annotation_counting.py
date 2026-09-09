"""Counting how much of a signature is annotated.

`_analyze_ast_annotations` reached nesting depth 6 and mutated five
counters in one body: it opened a file, parsed it, walked it, decided
whether each function's first parameter was a receiver, counted
parameters, and applied the annotated-enough rule — all inline. The
receiver names were bare strings and the rule's threshold a bare `0.5`
with the rule itself stated in a comment beside it.
"""

from __future__ import annotations

import ast

import pytest

from miri_py.linter.analyzers.type_analyzer import (
    ANNOTATED_FUNCTIONS,
    ANNOTATED_PARAMETER_SHARE,
    ANNOTATED_PARAMETERS,
    RECEIVER_PARAMETERS,
    TOTAL_FUNCTIONS,
    TOTAL_PARAMETERS,
    _annotation_counts,
    _declared_parameters,
    _function_annotations,
)


def _first_function(source: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    """The first function in a snippet.

    Args:
        source: Python source.

    Returns:
        Its first function or method definition.
    """
    return next(
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    )


class TestReceiverParameters:
    """The first parameter of a method is not part of its signature."""

    @pytest.mark.parametrize("receiver", sorted(RECEIVER_PARAMETERS))
    def test_receiver_is_excluded(self, receiver: str) -> None:
        """`self` and `cls` are not parameters a caller passes."""
        node = _first_function(f"def m({receiver}, a: int) -> None: ...")

        assert [arg.arg for arg in _declared_parameters(node)] == ["a"]

    def test_a_plain_function_keeps_every_parameter(self) -> None:
        """Only a leading receiver is dropped."""
        node = _first_function("def f(a, b) -> None: ...")

        assert len(_declared_parameters(node)) == 2

    def test_a_receiver_name_elsewhere_is_a_parameter(self) -> None:
        """Only the *first* parameter can be a receiver."""
        node = _first_function("def f(a, self) -> None: ...")

        assert len(_declared_parameters(node)) == 2

    def test_a_function_taking_only_self(self) -> None:
        """Dropping the receiver can leave nothing."""
        node = _first_function("def m(self): ...")

        assert _declared_parameters(node) == []


class TestAnnotatedEnough:
    """The rule that was stated in a comment."""

    def test_share_is_named(self) -> None:
        """It was a bare 0.5 in the condition."""
        assert ANNOTATED_PARAMETER_SHARE == 0.5

    def test_return_type_and_all_parameters(self) -> None:
        """The clear case."""
        assert _function_annotations(
            _first_function("def f(a: int, b: int) -> None: ...")
        ).is_annotated

    def test_exactly_at_the_share(self) -> None:
        """Half annotated is enough, since the test is `>=`."""
        assert _function_annotations(
            _first_function("def f(a: int, b) -> None: ...")
        ).is_annotated

    def test_below_the_share(self) -> None:
        """One in three is not."""
        assert not _function_annotations(
            _first_function("def f(a: int, b, c) -> None: ...")
        ).is_annotated

    def test_no_return_type_is_never_annotated(self) -> None:
        """The return type is required regardless of parameters."""
        assert not _function_annotations(
            _first_function("def f(a: int): ...")
        ).is_annotated

    def test_no_parameters_needs_only_a_return_type(self) -> None:
        """`total_params == 0 or ...` — an empty signature qualifies."""
        assert _function_annotations(
            _first_function("def f() -> None: ...")
        ).is_annotated

    def test_a_method_with_only_a_receiver(self) -> None:
        """The receiver does not count against it."""
        assert _function_annotations(
            _first_function("class C:\n    def m(self) -> None: ...")
        ).is_annotated


class TestModuleCounts:
    """The four tallies, over a whole module."""

    def test_a_mixed_module(self) -> None:
        """Functions, methods and their parameters."""
        counts = _annotation_counts(
            ast.parse(
                "class C:\n"
                "    def a(self): ...\n"
                "    def b(self, x: int) -> int: ...\n"
                "def top(y) -> str: ...\n"
            )
        )

        assert counts[TOTAL_FUNCTIONS] == 3
        assert counts[ANNOTATED_FUNCTIONS] == 1
        assert counts[TOTAL_PARAMETERS] == 2
        assert counts[ANNOTATED_PARAMETERS] == 1

    def test_async_functions_are_counted(self) -> None:
        """`AsyncFunctionDef` is a sibling of `FunctionDef`."""
        counts = _annotation_counts(ast.parse("async def f(a: int) -> None: ..."))

        assert counts[TOTAL_FUNCTIONS] == 1
        assert counts[ANNOTATED_FUNCTIONS] == 1

    def test_an_empty_module(self) -> None:
        """Nothing defined is nothing counted."""
        assert not _annotation_counts(ast.parse(""))
