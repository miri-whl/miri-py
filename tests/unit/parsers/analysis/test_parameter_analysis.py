"""A manifest's parameters must be the callable's actual parameters.

MIRI-PY-036 checks manifest entries against `inspect.signature`, so
anything the analysis drops becomes a mismatch the author never made.

`analyze_parameters` read `args.args` and nothing else while its
docstring called it comprehensive. For

    def f(a, /, b, *args, c=1, d=2, **kwargs)

it recorded one parameter of six. Keyword-only arguments are ordinary in
this codebase, so the manifests it produced disagreed with the signatures
they described.

The check below is the honest one: compare against `inspect.signature`
for the same source, rather than against a list someone typed out.
"""

from __future__ import annotations

import ast
import inspect
from collections.abc import Callable
from typing import Any

import pytest

from miri_py.features.generate.engine.parsers.analysis import (
    ParameterKind,
    analyze_parameters,
)


def _analyzed(source: str) -> list[Any]:
    """Parameters of the single function defined in `source`.

    Args:
        source: Source defining exactly one function.

    Returns:
        Its analyzed parameters.
    """
    node = ast.parse(source).body[0]
    assert isinstance(node, ast.FunctionDef)
    return analyze_parameters(node.args)


def _signature_of(source: str) -> list[str]:
    """Parameter names `inspect.signature` reports for `source`.

    Args:
        source: Source defining exactly one function.

    Returns:
        The parameter names, in signature order.
    """
    namespace: dict[str, Callable[..., Any]] = {}
    exec(compile(source, "<test>", "exec"), namespace)  # noqa: S102
    function = next(v for k, v in namespace.items() if k != "__builtins__")
    return list(inspect.signature(function).parameters)


SIGNATURES = [
    "def f(a, /, b, *args, c=1, d=2, **kwargs): ...",
    "def f(*, only_keyword): ...",
    "def f(*args): ...",
    "def f(**kwargs): ...",
    "def f(a, b=1, *rest, c, d=2, **extra): ...",
    "def f(): ...",
    "def f(a: int, b: str = 'x') -> None: ...",
]


@pytest.mark.unit
@pytest.mark.parametrize("source", SIGNATURES)
def test_the_analysis_agrees_with_inspect_signature(source: str) -> None:
    """Every parameter, in the order the signature reports them."""
    analyzed = [parameter.name for parameter in _analyzed(source)]
    assert analyzed == _signature_of(source), f"disagreement for: {source}"


@pytest.mark.unit
def test_each_parameter_is_labelled_with_its_own_kind() -> None:
    """Five signature positions, five labels."""
    kinds = {
        parameter.name: parameter.kind
        for parameter in _analyzed("def f(a, /, b, *args, c=1, **kwargs): ...")
    }
    assert kinds == {
        "a": ParameterKind.POSITIONAL_ONLY,
        "b": ParameterKind.POSITIONAL,
        "args": ParameterKind.VAR_POSITIONAL,
        "c": ParameterKind.KEYWORD_ONLY,
        "kwargs": ParameterKind.VAR_KEYWORD,
    }


@pytest.mark.unit
def test_only_the_variadic_kinds_carry_a_star_prefix() -> None:
    """A signature writes `*args` and `**kwargs`; every other kind is bare."""
    prefixes = {kind: kind.star_prefix for kind in ParameterKind}
    assert prefixes == {
        ParameterKind.POSITIONAL_ONLY: "",
        ParameterKind.POSITIONAL: "",
        ParameterKind.VAR_POSITIONAL: "*",
        ParameterKind.KEYWORD_ONLY: "",
        ParameterKind.VAR_KEYWORD: "**",
    }


@pytest.mark.unit
def test_positions_run_in_signature_order() -> None:
    """Position is the index in the whole signature, not within a kind."""
    positions = [p.position for p in _analyzed("def f(a, /, b, *c, d, **e): ...")]
    assert positions == [0, 1, 2, 3, 4]


@pytest.mark.unit
def test_defaults_align_with_the_parameters_that_carry_them() -> None:
    """Defaults are right-aligned against positionals; a shift misreports."""
    defaults = {p.name: p.default for p in _analyzed("def f(a, b=1, c=2): ...")}
    assert defaults["a"] is None
    assert defaults["b"] is not None
    assert defaults["b"].value == 1
    assert defaults["c"] is not None
    assert defaults["c"].value == 2


@pytest.mark.unit
def test_a_required_keyword_only_argument_has_no_default() -> None:
    """`kw_defaults` holds None per required keyword-only argument.

    Zipping it against the names without allowing for that would attach
    the wrong default to the wrong parameter.
    """
    defaults = {p.name: p.default for p in _analyzed("def f(*, a, b=2, c): ...")}
    assert defaults["a"] is None
    assert defaults["c"] is None
    assert defaults["b"] is not None
    assert defaults["b"].value == 2


@pytest.mark.unit
def test_annotations_are_recorded_where_present() -> None:
    """A parameter's annotation travels into the manifest."""
    annotated = {p.name: p.type_annotation for p in _analyzed("def f(a: int, b): ...")}
    assert annotated == {"a": "int", "b": None}
